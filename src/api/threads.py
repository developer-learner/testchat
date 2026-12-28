from typing import Annotated, Literal
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from src.services.attachments import Attachment
from src.services.storage import (
    SnapshotConflict,
    SnapshotUnavailableError,
    delete_thread_snapshot,
    load_versioned_snapshot,
    quarantine_files,
    save_thread_snapshot,
    save_versioned_snapshot,
)

router = APIRouter()


def validate_attachments(
    role: str, attachments: list[Attachment] | None
) -> list[Attachment] | None:
    """Allow at most ten attachments, and only on user messages."""
    if attachments is None:
        return None
    if role != "user":
        raise ValueError("Attachments are only allowed on user messages")
    if len(attachments) > 10:
        raise ValueError("At most ten attachments per message")
    return attachments


class SourceLink(BaseModel):
    title: str
    url: str


class ContextUse(BaseModel):
    used: int = Field(ge=0)
    max: int | None = Field(default=None, gt=0)


# The name of a picture in the pictures folder.
PictureId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]

# The id of the kept web pages for a reply.
PagesId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class Answer(BaseModel):
    """Another answer to the same question, kept beside the one on show."""

    content: str
    ts: float = 0
    model: str = ""
    sources: list[SourceLink] | None = None
    steps: list[str] | None = None
    context: ContextUse | None = None
    seconds: float | None = Field(default=None, ge=0)
    picture: PictureId | None = None
    pages: PagesId | None = None


class CopiedFrom(BaseModel):
    """The chat this one was copied from, on the last message copied."""

    id: int
    title: str


class HistoryEntry(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    ts: float = 0
    model: str = ""
    sources: list[SourceLink] | None = None
    attachments: list[Attachment] | None = None
    steps: list[str] | None = None
    context: ContextUse | None = None
    seconds: float | None = Field(default=None, ge=0)
    picture: PictureId | None = None
    pages: PagesId | None = None
    # The answers not on show, oldest first, and where the shown one sits
    # among them.
    others: list[Answer] | None = None
    pick: int | None = Field(default=None, ge=0)
    copied_from: CopiedFrom | None = None

    @model_validator(mode="after")
    def _check_attachments(self) -> "HistoryEntry":
        validate_attachments(self.role, self.attachments)
        return self


class ThreadSnapshot(BaseModel):
    id: int
    title: str
    messages: list[HistoryEntry]
    model: str = ""
    locked: bool = False
    folder: str | None = None
    folder_write: bool | None = None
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


def _validate_snapshot_document(document) -> bool:
    if isinstance(document, dict):
        threads = document.get("threads")
        if not isinstance(threads, list):
            raise ValueError("threads not a list")
    elif isinstance(document, list):
        threads = document
    else:
        raise ValueError("invalid document shape")
    for item in threads:
        ThreadSnapshot.model_validate(item)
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
def put_threads(payload: ThreadsPayload):
    for t in payload.threads:
        for msg in t.messages:
            if msg.role not in ("user", "assistant"):
                return JSONResponse(content={"detail": "Invalid role"}, status_code=422)
    serialized = [t.model_dump(exclude_none=True) for t in payload.threads]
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
def put_thread(thread_id: int, payload: ThreadSavePayload):
    if payload.thread.id != thread_id:
        return JSONResponse(
            status_code=422, content={"detail": "thread id mismatch"}
        )
    thread = payload.thread.model_dump(exclude_none=True)
    thread.pop("revision", None)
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
