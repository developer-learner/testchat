import logging
from typing import Any, Literal
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from src.services.storage import (
    SnapshotConflict,
    SnapshotUnavailableError,
    delete_thread_snapshot,
    load_versioned_snapshot,
    quarantine_files,
    save_thread_snapshot,
    save_versioned_snapshot,
)
from src.services.attachments import Attachment as _Attachment

__all__ = [
    "Attachment",
    "SourceLink",
    "HistoryEntry",
    "ThreadSnapshot",
    "ThreadsListResponse",
    "ThreadsPayload",
    "ThreadsRevisionPrecondition",
    "ThreadSavePayload",
    "validate_attachments",
]

router = APIRouter()


class InvalidAttachmentError(Exception):
    """Raised when an attachment record violates constraints."""


def validate_attachments(
    attachments: list[dict[str, Any]], role: str
) -> None:
    """Validate attachment-specific constraints for a message.

    Raises InvalidAttachmentError on any violation.
    """
    if role != "user":
        if attachments:
            raise InvalidAttachmentError(
                "attachments are only allowed on user messages"
            )
        return
    if len(attachments) > 4:
        raise InvalidAttachmentError("at most four attachments per message")
    for i, att in enumerate(attachments):
        if not isinstance(att, dict):
            raise InvalidAttachmentError(f"attachment at index {i} must be a mapping")
        name = att.get("name")
        size = att.get("size")
        data = att.get("data")
        text = att.get("text")
        if not isinstance(name, str) or not name:
            raise InvalidAttachmentError("attachment name must be a non-empty string")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise InvalidAttachmentError("attachment size must be a non-negative integer")
        if not isinstance(data, str):
            raise InvalidAttachmentError("attachment data must be a string")
        if text is not None and not isinstance(text, str):
            raise InvalidAttachmentError("attachment text must be a string or null")


class SourceLink(BaseModel):
    title: str
    url: str


class HistoryEntry(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    ts: float = 0
    model: str = ""
    sources: list[SourceLink] | None = None
    attachments: list[Attachment] | None = Field(
        default=None, exclude=True
    )


class ThreadSnapshot(BaseModel):
    id: int
    title: str
    messages: list[HistoryEntry]
    model: str = ""
    locked: bool = False
    revision: int | None = Field(default=None, ge=0)


class ThreadsListResponse(BaseModel):
    threads: list[ThreadSnapshot]
    revision: int
    quarantined: bool


class ThreadsPayload(BaseModel):
    revision: int = Field(ge=0)
    threads: list[ThreadSnapshot]


class ThreadsRevisionPrecondition(BaseModel):
    revision: int = Field(ge=0)


class ThreadSavePayload(BaseModel):
    revision: int = Field(ge=0)
    thread: ThreadSnapshot


def _validate_snapshot_document(document: Any) -> bool:
    if isinstance(document, dict):
        threads = document.get("threads")
        if not isinstance(threads, list):
            raise ValueError("threads not a list")
    elif isinstance(document, list):
        threads = document
    else:
        raise ValueError("invalid document shape")
    for item in threads:
        snapshot = ThreadSnapshot.model_validate(item)
        for msg_data in snapshot.messages:
            raw_atts = msg_data.attachments or []
            dicts: list[dict[str, object]] = []
            for a in raw_atts:
                dicts.append(a if isinstance(a, dict) else a.model_dump())
            try:
                validate_attachments(dicts, msg_data.role)
            except InvalidAttachmentError as exc:
                raise ValueError(str(exc)) from exc
    return True


@router.get("/api/v1/threads")
def get_threads():
    try:
        threads, revision = load_versioned_snapshot(
            validator=_validate_snapshot_document
        )
    except SnapshotUnavailableError:
        return JSONResponse({"detail": "snapshot unavailable"}, status_code=503)
    quarantined = bool(quarantine_files())
    return ThreadsListResponse(
        threads=threads, revision=revision, quarantined=quarantined
    ).model_dump(exclude_none=True)


@router.put("/api/v1/threads")
def put_threads(payload: ThreadsPayload) -> dict[str, Any]:
    for t in payload.threads:
        for msg in t.messages:
            if msg.role not in ("user", "assistant"):
                return JSONResponse(content={"detail": "Invalid role"}, status_code=422)
            raw_atts = msg.attachments or []
            dicts: list[dict[str, object]] = []
            for a in raw_atts:
                dicts.append(a if isinstance(a, dict) else a.model_dump())
            try:
                validate_attachments(dicts, msg.role)
            except InvalidAttachmentError as exc:
                return JSONResponse(
                    status_code=422, content={"detail": str(exc)}
                )
    serialized = [t.model_dump(exclude_none=True) for t in payload.threads]
    for i, t in enumerate(payload.threads):
        for j, msg in enumerate(t.messages):
            if msg.attachments is not None:
                serialized[i]["messages"][j]["attachments"] = [
                    a if isinstance(a, dict) else a.model_dump()
                    for a in msg.attachments
                ]
    for item in serialized:
        try:
            ThreadSnapshot(**item)
        except Exception:
            return JSONResponse(
                content={"detail": "Malformed payload"}, status_code=422
            )
    try:
        new_revision = save_versioned_snapshot(serialized, payload.revision)
    except SnapshotConflict as exc:
        return JSONResponse(
            status_code=409,
            content={
                "error": "revision_conflict",
                "current_revision": exc.current_revision,
            },
        )
    return {"status": "ok", "revision": new_revision}


@router.delete("/api/v1/threads")
def delete_threads(body: ThreadsRevisionPrecondition | None = None):
    if body is None or not isinstance(body, ThreadsRevisionPrecondition):
        return JSONResponse(
            status_code=422,
            content={"detail": "Missing required field: revision"},
        )
    try:
        new_revision = save_versioned_snapshot([], body.revision)
    except SnapshotConflict as exc:
        return JSONResponse(
            status_code=409,
            content={
                "error": "revision_conflict",
                "current_revision": exc.current_revision,
            },
        )
    return {"status": "ok", "revision": new_revision}


@router.put("/api/v1/threads/{thread_id}")
def put_thread(thread_id: int, payload: ThreadSavePayload) -> dict[str, Any]:
    if payload.thread.id != thread_id:
        return JSONResponse(
            status_code=422, content={"detail": "thread id mismatch"}
        )
    for msg in payload.thread.messages:
        try:
            validate_attachments(msg.attachments or [], msg.role)
        except InvalidAttachmentError as exc:
            return JSONResponse(
                status_code=422, content={"detail": str(exc)}
            )
    thread = payload.thread.model_dump(exclude_none=True)
    thread.pop("revision", None)
    for i, msg in enumerate(payload.thread.messages):
        if msg.attachments is not None:
            thread["messages"][i]["attachments"] = [
                a if isinstance(a, dict) else a.model_dump()
                for a in msg.attachments
            ]
    logger.debug("saving thread %d at revision %d", thread_id, payload.revision)
    try:
        new_revision = save_thread_snapshot(thread, payload.revision)
    except SnapshotConflict as exc:
        return JSONResponse(
            status_code=409,
            content={
                "error": "revision_conflict",
                "current_revision": exc.current_revision,
            },
        )
    except SnapshotUnavailableError:
        return JSONResponse({"detail": "snapshot unavailable"}, status_code=503)
    return {"status": "ok", "revision": new_revision}


@router.delete("/api/v1/threads/{thread_id}")
def delete_thread(thread_id: int, body: ThreadsRevisionPrecondition | None = None):
    if body is None:
        return JSONResponse(
            status_code=422, content={"detail": "Missing required field: revision"}
        )
    logger.debug("deleting thread %d at revision %d", thread_id, body.revision)
    try:
        delete_thread_snapshot(thread_id, body.revision)
    except SnapshotConflict as exc:
        return JSONResponse(
            status_code=409,
            content={
                "error": "revision_conflict",
                "current_revision": exc.current_revision,
            },
        )
    except SnapshotUnavailableError:
        return JSONResponse({"detail": "snapshot unavailable"}, status_code=503)
    return {"status": "ok"}
