"""Where a file from a model may go, and the line that names its writer."""

from datetime import datetime
from pathlib import Path

from src.services.folder_access import blocked

TYPES = (
    ".md .txt .html .css .csv .tsv .json .yaml .yml .toml .xml .svg .sql "
    ".py .js .ts .c .h .cpp .java .swift .rs .go .sh"
).split()


def signed(text: str, kind: str, model: str) -> str:
    """Notes and web pages name their writer. A line would break the rest."""
    line = f"Written by {model} in Testchat, {datetime.now():%d %B %Y}"
    if kind in (".md", ".txt"):
        return f"{text.rstrip()}\n\n---\n{line}\n"
    if kind == ".html":
        return f"{text.rstrip()}\n<!-- {line.replace('--', '-')} -->\n"
    return text


def place(root: Path, name: str) -> Path:
    path = (root / name.strip()).resolve()
    if not path.is_relative_to(root):
        raise ValueError("files can only be saved inside the connected folder")
    if any(blocked(p) or not p.isprintable() for p in path.relative_to(root).parts):
        raise ValueError("that name is hidden or reserved for passwords and keys")
    if path.suffix.lower() not in TYPES:
        raise ValueError(f"the name must end in one of {' '.join(TYPES)}")
    return path