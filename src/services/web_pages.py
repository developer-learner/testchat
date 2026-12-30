"""Store web pages found by a search beside the chats, and load them for follow-up questions."""

import json
import logging
import os
import re
import secrets
import tempfile
import time
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)

UNUSED_DAYS: int = 7
MAX_REMEMBERED_PAGES: int = 12

_HEX_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def _chats_file() -> Path:
    """Return the path to the chats file, read from TESTCHAT_DATA on every call."""
    return Path(os.environ.get("TESTCHAT_DATA", "data/threads.json"))


def folder() -> Path:
    """Return the web-pages folder next to the chats file."""
    return _chats_file().parent / "web-pages"


def keep(pages: List[Dict[str, str]]) -> str:
    """Save *pages* as one JSON file in the web-pages folder; return its 32-hex id.

    An empty list saves nothing and returns an empty string.
    Disk errors propagate to the caller.
    """
    if not pages:
        return ""

    page_id = secrets.token_hex(16)
    target_dir = folder()
    target_dir.mkdir(parents=True, exist_ok=True)
    final_path = target_dir / f"{page_id}.json"

    fd: int = -1
    tmp_path: str = ""
    try:
        fd, tmp_path = tempfile.mkstemp(dir=str(target_dir), suffix=".tmp")
        with os.fdopen(fd, "w") as fh:
            fd = -1  # ownership transferred to the context manager
            json.dump(pages, fh)
        os.replace(tmp_path, str(final_path))
    except BaseException:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError as exc:
                logger.warning("Error closing temporary file descriptor: %s", exc)
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError as exc:
                logger.warning("Error removing temporary file: %s", exc)
        raise

    forget_unused()
    return page_id


def forget_unused() -> None:
    """Remove page files older than UNUSED_DAYS that no chat references.

    Chat texts are everything beside the chats file whose name starts with the
    chats file's stem (backups included).  If any of those cannot be read the
    function removes nothing at all.
    """
    cutoff = time.time() - UNUSED_DAYS * 86400

    pages_dir = folder()
    try:
        entries = list(pages_dir.iterdir())
    except FileNotFoundError:
        return
    except Exception as exc:
        logger.warning("Cannot list pages directory %s: %s", pages_dir, exc)
        return

    expired: List[Path] = []
    for entry in entries:
        if not entry.name.endswith(".json"):
            continue
        try:
            if entry.stat().st_mtime >= cutoff:
                continue
            if not entry.is_file():
                continue
        except OSError as exc:
            logger.warning("Cannot stat %s: %s", entry, exc)
            continue
        expired.append(entry)

    if not expired:
        return

    chats_path = _chats_file()
    chats_dir = chats_path.parent
    prefix = chats_path.stem

    chat_texts: List[str] = []
    try:
        for entry in sorted(chats_dir.iterdir()):
            if entry.name.startswith(prefix):
                try:
                    chat_texts.append(entry.read_text())
                except Exception as exc:
                    logger.warning("Cannot read chat file %s: %s", entry, exc)
                    return
    except FileNotFoundError:
        return
    except Exception as exc:
        logger.warning("Cannot list directory %s: %s", chats_dir, exc)
        return

    for entry in expired:
        file_id = entry.stem
        if any(file_id in text for text in chat_texts):
            continue

        try:
            entry.unlink()
        except OSError as exc:
            logger.warning("Cannot remove unused page file %s: %s", entry, exc)


def load_recent(
    page_ids: List[str],
    limit: int = MAX_REMEMBERED_PAGES,
) -> List[Dict[str, str]]:
    """Load up to *limit* pages from the most recent searches first.

    Each returned dict carries three extra string keys beyond title/url/content:
    ``search`` – 1-based position of the id in *page_ids*, and
    ``page``   – 1-based position within the saved list for that id.

    Ids that are not 32 lowercase hex characters, point to a missing file, or
    do not contain a JSON list are silently skipped.
    """
    result: List[Dict[str, str]] = []
    seen_urls: set = set()
    pages_dir = folder()

    for idx in range(len(page_ids) - 1, -1, -1):
        if len(result) >= limit:
            break

        pid = page_ids[idx]
        if not _HEX_ID_RE.match(pid):
            continue

        file_path = pages_dir / f"{pid}.json"
        try:
            raw = file_path.read_text()
        except (FileNotFoundError, PermissionError, IsADirectoryError) as exc:
            logger.debug("Skipping page file %s: %s", file_path, exc)
            continue
        except OSError as exc:
            logger.warning("Cannot read page file %s: %s", file_path, exc)
            continue

        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError) as exc:
            logger.debug("Invalid JSON in page file %s: %s", file_path, exc)
            continue

        if not isinstance(data, list):
            continue

        search_pos = str(idx + 1)
        for page_idx, page in enumerate(data):
            if len(result) >= limit:
                break
            if not isinstance(page, dict):
                continue
            url = page.get("url", "")
            if url in seen_urls:
                continue
            seen_urls.add(url)
            enriched: Dict[str, str] = {
                "title": str(page.get("title", "")),
                "url": str(url),
                "content": str(page.get("content", "")),
                "search": search_pos,
                "page": str(page_idx + 1),
            }
            result.append(enriched)

    return result