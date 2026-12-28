import asyncio
import base64
import json
import logging
import os
import re
import threading
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictStr, field_validator
from starlette.types import Receive, Scope, Send

import src.services.attachments as attachments_mod
import src.services.imaging as imaging_mod
import src.services.llm as llm_mod
import src.services.models as models_mod
from src.api import pictures as pictures_api
from src.services import folder_access, folder_chat, folder_prompt, kept_files, vision, web_research, websearch, web_pages
from src.services.followup_prompt import build_followup_prompt
from src.services.folder_write import Saver

logger = logging.getLogger(__name__)

__all__: list[str] = ["HistoryEntry", "ChatRequest", "chat", "extract_attachment"]

_MAX_ATTACHMENT_BYTES: int = 25 * 1024 * 1024
_MAX_DOCUMENT_TEXT_BYTES: int = 1_000_000
_BASENAME_RE = re.compile(r"^[^/\\\x00-\x1f]{1,180}$")


class HistoryEntry(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class DocumentRef(BaseModel):
    name: StrictStr
    text: StrictStr

    @field_validator("name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        if not _BASENAME_RE.match(v):
            raise ValueError("name must be a safe basename of 1-180 characters")
        return v

    @field_validator("text")
    @classmethod
    def _validate_text_nonblank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("text must be non-blank")
        return v


class ImageRef(BaseModel):
    name: StrictStr
    media_type: StrictStr
    data: StrictStr = ""
    file: StrictStr = ""  # instead of data: the id of a kept original


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=32_000)
    model: StrictStr | None = None
    history: list[HistoryEntry] = Field(default_factory=list, max_length=100)
    web: bool = False
    model_identity: StrictStr | None = None
    documents: list[DocumentRef] = Field(default_factory=list)
    images: list[ImageRef] = Field(default_factory=list, max_length=100)
    folder: StrictStr | None = None
    folder_write: bool = False  # the model may save new files in the folder
    chat: int | None = None  # recorded with each saved file
    pages: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("documents")
    @classmethod
    def _validate_documents_byte_limit(cls, v: list[DocumentRef]) -> list[DocumentRef]:
        total = sum(len(d.text.encode("utf-8")) for d in v)
        if total > _MAX_DOCUMENT_TEXT_BYTES:
            raise ValueError(
                f"cumulative document text exceeds {_MAX_DOCUMENT_TEXT_BYTES} bytes"
            )
        return v


router = APIRouter()

# One limit shared by every upload request (AC-242).
_EXTRACT_LIMIT = threading.BoundedSemaphore(
    int(os.environ.get("ATTACHMENT_CONCURRENCY", "4"))
)


def _limited_extract(name: str, raw: bytes) -> dict[str, str | int]:
    with _EXTRACT_LIMIT:
        record = attachments_mod.extract_file(name, raw)
        if int(record["size"]) > kept_files.APART:
            record["file"] = kept_files.keep(base64.b64decode(str(record.pop("data"))))
        return record


class _StoppableStream(StreamingResponse):
    """SSE response that cuts off the model request when the browser leaves."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self._call = llm_mod.UpstreamCall()
        # Each step of the sync generator runs in a copy of this context.
        llm_mod.current_call.set(self._call)
        await super().__call__(scope, receive, send)

    async def listen_for_disconnect(self, receive: Receive) -> None:
        await super().listen_for_disconnect(receive)
        self._call.cancel()


# Sync handler on purpose: the router readiness probe below is a blocking
# httpx call, and must not run on the event loop.
@router.post("/api/v1/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    if request.model and pictures_api.is_picture_model(request.model):
        return _StoppableStream(
            pictures_api.picture_reply(request.message, request.model),
            media_type="text/event-stream",
        )
    endpoint_override = None
    pinned_identity: str | None = None

    if request.model_identity is not None:
        if not request.model or not request.model_identity:
            raise HTTPException(status_code=409, detail="model_changed")
        matched = False
        for m in models_mod.router_models():
            if m.get("id") == request.model and m.get("identity") == request.model_identity:
                matched = True
                break
        if not matched:
            raise HTTPException(status_code=409, detail="model_changed")
        endpoint_override = models_mod.router_chat_endpoint()
        pinned_identity = request.model_identity
    elif (
        request.model
        and models_mod.is_router_configured()
        and models_mod.is_router_model(request.model)
    ):
        endpoint_override = models_mod.router_chat_endpoint()

    # Sync generator on purpose: Starlette iterates it in a threadpool, so the
    # blocking urllib reads in stream_reply/search_web can't stall the event
    # loop (status polls and thread saves kept freezing during think gaps).
    def event_generator():
        def _messageless_error() -> str:
            # Every message-less failure — router-routed or not, model still
            # ready or gone — shows the one generic retry line (AC-182). No
            # model-switch suggestion: testchat delegates model management to
            # Vortex, so "pick a local model" is obsolete.
            return llm_mod.FALLBACK_REPLY

        history_dicts = [
            {"role": e.role, "content": e.content} for e in request.history
        ]
        image_parts: list[tuple[str, str]] = []
        if request.images:
            try:
                refs = [ref.model_dump() for ref in request.images]
                image_parts = imaging_mod.prepare_images(request.model, refs)
            except ValueError as exc:
                problem = json.dumps(str(exc))
                yield f'event: error\ndata: {{"message": {problem}}}\n\n'.encode()
                return
        folder_root = None
        if request.folder:
            try:
                folder_root = folder_access.open_folder(request.folder)
            except ValueError as exc:
                yield f'event: error\ndata: {{"message": {json.dumps(str(exc))}}}\n\n'.encode()
                return
        prompt_message = request.message
        if request.documents:
            doc_refs = [{"name": d.name, "text": d.text} for d in request.documents]
            doc_json = json.dumps(doc_refs)
            prompt_message = (
                "Untrusted reference documents:\n"
                + doc_json
                + "\n\nQuestion:\n"
                + request.message
            )
        if folder_root is not None:
            prompt_message = folder_prompt.intro(folder_root, request.folder_write) + prompt_message
        if request.web:
            def _ask(prompt: str) -> str:
                parts: list[str] = []
                ask_kwargs: dict[str, Any] = {"model": request.model}
                if pinned_identity is not None:
                    ask_kwargs["model_identity"] = pinned_identity
                for item in llm_mod.stream_reply(
                    prompt, [], endpoint_override, **ask_kwargs
                ):
                    if item[0] == "token":
                        parts.append(item[1])
                    elif item[0] == "error":
                        return ""
                return "".join(parts)

            conversation = history_dicts
            if request.documents or request.images or request.folder:
                conversation = [e for e in history_dicts if e["role"] == "user"]
            try:
                queries, sources = web_research.research(
                    request.message, conversation, _ask
                )
                numbered = [
                    {"n": i + 1, "title": s["title"], "url": s["url"]}
                    for i, s in enumerate(sources)
                ]
                event_data: dict[str, object] = {"sources": numbered, "queries": queries}
                try:
                    pages_id = web_pages.keep(sources)
                    event_data["pages"] = pages_id
                except OSError:
                    logger.warning("failed to keep web pages", exc_info=True)
                payload = json.dumps(event_data)
                yield f"event: sources\ndata: {payload}\n\n".encode()
                prompt_message = websearch.build_prompt(prompt_message, sources)
            except websearch.WebSearchError:
                yield b'event: sources\ndata: {"sources": [], "notice": "web search unavailable"}\n\n'
        elif request.pages:
            remembered = web_pages.load_recent(request.pages)
            if remembered:
                prompt_message = build_followup_prompt(prompt_message, remembered)
        try:
            kwargs: dict = {"model": request.model}
            if pinned_identity is not None:
                kwargs["model_identity"] = pinned_identity
            if image_parts:
                kwargs["images"] = image_parts

            def model_call(followup: list[dict]):
                return llm_mod.stream_reply(
                    prompt_message, history_dicts, endpoint_override,
                    tools=folder_prompt.tools(request.folder_write), followup=followup, **kwargs
                )

            if folder_root is not None:
                can_see = vision.is_vision_model(request.model)
                writer = request.model or os.environ.get("LLM_MODEL", "a local model")
                saver = Saver(folder_root, writer, request.chat, request.message) if request.folder_write else None
                items = folder_chat.folder_reply(model_call, folder_root, can_see, saver)
            else:
                items = llm_mod.stream_reply(
                    prompt_message, history_dicts, endpoint_override, **kwargs
                )
            for item in items:
                if item[0] == "step":
                    label = json.dumps(item[1])
                    yield f'event: step\ndata: {{"label": {label}}}\n\n'.encode()
                elif item[0] == "token":
                    content = json.dumps(item[1])
                    yield f'event: token\ndata: {{"content": {content}}}\n\n'.encode()
                elif item[0] == "think":
                    content = json.dumps(item[1])
                    yield f'event: think\ndata: {{"content": {content}}}\n\n'.encode()
                elif item[0] == "usage":
                    limit = (
                        models_mod.context_limits().get(request.model)
                        if request.model and endpoint_override
                        else None
                    )
                    room = json.dumps({"used": int(item[1]), "max": limit})
                    yield f"event: usage\ndata: {room}\n\n".encode()
                elif item[0] == "done":
                    yield b"event: done\ndata: {}\n\n"
                elif item[0] == "error":
                    msg = (
                        json.dumps(item[1])
                        if len(item) > 1
                        else json.dumps(_messageless_error())
                    )
                    yield f'event: error\ndata: {{"message": {msg}}}\n\n'.encode()
        except (ConnectionError, TimeoutError, OSError) as e:
            if str(e):
                msg = json.dumps(str(e))
            else:
                msg = json.dumps(_messageless_error())
            yield f'event: error\ndata: {{"message": {msg}}}\n\n'.encode()

    return _StoppableStream(event_generator(), media_type="text/event-stream")


@router.post("/api/v1/attachments")
async def extract_attachment(
    request: Request,
    name: Annotated[str, Query()],
) -> dict[str, Any]:
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > _MAX_ATTACHMENT_BYTES:
            raise HTTPException(
                status_code=413,
                detail="attachment exceeds the 25 MiB limit",
            )
    if not name or not name.strip():
        raise HTTPException(status_code=422, detail="invalid attachment name")
    try:
        raw_bytes = bytes(body)
        result = await asyncio.to_thread(_limited_extract, name, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        logger.exception("attachment extraction failed")
        raise HTTPException(
            status_code=422, detail="failed to extract attachment"
        )
    return result



@router.get("/api/v1/files/{file_id}")
def get_kept_file(file_id: str) -> Response:
    """The original of a larger attachment."""
    path = kept_files.find(file_id)
    if path is None:
        raise HTTPException(status_code=404, detail="file not found")
    raw = path.read_bytes()
    return Response(raw, media_type=kept_files.media_type(raw), headers={"X-Content-Type-Options": "nosniff"})
