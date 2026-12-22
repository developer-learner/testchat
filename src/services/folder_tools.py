"""The three read-only lookups a model can make in a connected folder."""

from pathlib import Path

from src.services import folder_files, folder_search
from src.services.folder_read import Lookup, read_file

MAX_NAMES = 400


def _list(root: Path, path: str) -> Lookup:
    names, cut = folder_files.list_files(root)
    inside = path.strip().strip("./")
    if inside:
        names = [n for n in names if n.startswith(inside + "/")]
    lines = [f"{n} ({(root / n).stat().st_size} bytes)" for n in names[:MAX_NAMES]]
    text = "\n".join(lines) or "No readable files there. To open a file, use read_file."
    if cut or len(names) > MAX_NAMES:
        text += f"\n({len(names)}{'+' if cut else ''} files; list a subfolder or search instead)"
    return Lookup(text, f"Listed {inside or 'the folder'}")


def run(root: Path, name: str, args: dict, can_see: bool) -> Lookup:
    """Run one lookup. Problems come back as text the model can act on."""
    path = str(args.get("path") or "")
    try:
        if name == "list_files":
            return _list(root, path)
        if name == "search":
            query = str(args.get("text") or "")
            return Lookup(folder_search.search(root, query), f"Searched for “{query}”")
        if name == "read_file":
            return read_file(root, path, max(0, int(args.get("start") or 0)), can_see)
        return Lookup(f"There is no tool named {name}.", "Tried an unknown lookup")
    except (ValueError, TypeError, OSError) as exc:
        return Lookup(f"Could not do that: {exc}", f"Could not read {path or 'the folder'}")