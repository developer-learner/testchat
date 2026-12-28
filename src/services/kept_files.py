"""Originals of larger attached files, kept beside the chats and not inside
them: every save writes all chats, so a big file in one would slow each save."""

import os
import re
import time
import uuid
from pathlib import Path

APART = 1024 * 1024  # larger files are kept here, smaller ones in the chat
UNUSED_DAYS = 7


def _chats() -> Path:
    return Path(os.environ.get("TESTCHAT_DATA", "data/threads.json"))


def folder() -> Path:
    return _chats().parent / "files"


def find(file_id: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{32}", file_id):
        return None
    path = folder() / file_id
    return path if path.is_file() else None


def keep(raw: bytes) -> str:
    """Store a file and return its id."""
    folder().mkdir(parents=True, exist_ok=True)
    forget_unused()
    file_id = uuid.uuid4().hex
    path = folder() / file_id
    part = path.with_suffix(".part")
    part.write_bytes(raw)
    os.replace(part, path)
    return file_id


def forget_unused() -> None:
    """Remove files that no chat names any more, nor any backup of the chats."""
    old = time.time() - UNUSED_DAYS * 86400
    unsure = [p for p in folder().iterdir() if p.stat().st_mtime < old]
    if not unsure:
        return
    chats = _chats()
    named = "".join(p.read_text("utf-8", "replace") for p in chats.parent.glob(chats.name + "*"))
    for path in unsure:
        if path.stem not in named:
            path.unlink()


def media_type(raw: bytes) -> str:
    """What a browser may show; anything else is only handed over."""
    if raw[:5] == b"%PDF-":
        return "application/pdf"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"