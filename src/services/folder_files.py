"""The readable files in a connected folder. Nothing here writes."""

import os
from pathlib import Path

from src.services.folder_access import blocked

MAX_FILES = 5000


def list_files(root: Path) -> tuple[list[str], bool]:
    """Relative paths of readable files, and whether the list was cut short."""
    found: list[str] = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not blocked(d))
        for name in sorted(names):
            path = Path(folder, name)
            if blocked(name) or path.is_symlink() or not path.is_file():
                continue
            if len(found) == MAX_FILES:
                return found, True
            found.append(path.relative_to(root).as_posix())
    return found, False


def find_file(root: Path, name: str) -> Path:
    """Resolve a path the model asked for, never leaving the folder."""
    path = (root / name.strip()).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"No file named {name} in this folder")
    if any(blocked(part) for part in path.relative_to(root).parts):
        raise ValueError(f"{name} is blocked because it may hold passwords or keys")
    return path