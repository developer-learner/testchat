"""Search the text of every readable file in a connected folder."""

import time
from pathlib import Path

from src.services import folder_files, folder_text

MAX_HITS = 40
SEARCH_SECONDS = 20.0


def search(root: Path, query: str) -> str:
    """Lines holding every word, plus files whose name does."""
    words = query.lower().split()
    names, cut = folder_files.list_files(root)
    hits: list[str] = []
    unread = 0
    stop = time.monotonic() + SEARCH_SECONDS
    for name in names:
        if len(hits) >= MAX_HITS or time.monotonic() > stop:
            cut = True
            break
        if words and all(w in name.lower() for w in words):
            hits.append(f"{name}: (file name matches)")
        try:
            text = folder_text.read_text(root / name)
        except (ValueError, OSError):
            text = ""
        unread += not text
        lines = (ln.strip() for ln in text.splitlines())
        found = [x for x in lines if words and all(w in x.lower() for w in words)]
        hits += [f"{name}: {ln[:300]}" for ln in found[:5]]
    notes = ["No match. Try one shorter word."] if not hits else []
    if unread:
        notes.append(f"({unread} files have no searchable text, such as photos)")
    if cut:
        notes.append("(Search stopped early; there may be more matches)")
    return "\n".join(hits[:MAX_HITS] + notes)