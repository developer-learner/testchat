import json
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StrictStr

import src.services.llm as llm_mod
import src.services.models as models_mod
from src.services import websearch


class HistoryEntry(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=32_000)
    model: StrictStr | None = None
    history: list[HistoryEntry] = Field(default_factory=list, max_length=100)
    web: bool = False
    model_identity: StrictStr | None = None


router = APIRouter()


# Sync handler on purpose: the router readiness probe below is a blocking
# httpx call, and must not run on the event loop.
@router.post("/api/v1/chat")
def chat(request: ChatRequest) -> StreamingResponse:
    endpoint_override = None
    pinned_identity: str | None = None
    pinned_error: str | None = None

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
        if pinned_error is not None:
            msg = json.dumps(pinned_error)
            yield f'event: error\ndata: {{"message": {msg}}}\n\n'.encode()
            return
        def _messageless_error() -> str:
            # Every message-less failure — router-routed or not, model still
            # ready or gone — shows the one generic retry line (AC-182). No
            # model-switch suggestion: testchat delegates model management to
            # Vortex, so "pick a local model" is obsolete.
            return llm_mod.FALLBACK_REPLY

        history_dicts = [
            {"role": e.role, "content": e.content} for e in request.history
        ]
        prompt_message = request.message
        if request.web:
            try:
                sources = websearch.search_web(request.message)
                numbered = [
                    {"n": i + 1, "title": s["title"], "url": s["url"]}
                    for i, s in enumerate(sources)
                ]
                payload = json.dumps({"sources": numbered})
                yield f"event: sources\ndata: {payload}\n\n".encode()
                prompt_message = websearch.build_prompt(request.message, sources)
            except websearch.WebSearchError:
                yield b'event: sources\ndata: {"sources": [], "notice": "web search unavailable"}\n\n'
        try:
            kwargs: dict = {"model": request.model}
            if pinned_identity is not None:
                kwargs["model_identity"] = pinned_identity
            for item in llm_mod.stream_reply(
                prompt_message, history_dicts, endpoint_override, **kwargs
            ):
                if item[0] == "token":
                    content = json.dumps(item[1])
                    yield f'event: token\ndata: {{"content": {content}}}\n\n'.encode()
                elif item[0] == "think":
                    content = json.dumps(item[1])
                    yield f'event: think\ndata: {{"content": {content}}}\n\n'.encode()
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

    return StreamingResponse(event_generator(), media_type="text/event-stream")
