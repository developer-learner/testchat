"""Saves new files from a model in a connected folder. Never changes one."""

import json
from dataclasses import dataclass
from pathlib import Path

from src.services import new_file, written_log
from src.services.folder_read import Lookup

MAX_BYTES = 1_000_000
MAX_FILES = 20  # for one question


@dataclass
class Saver:
    """Saves the files written for one question."""

    root: Path
    model: str
    chat: int | None
    question: str
    saved: int = 0

    def save(self, name: str, text: object) -> Lookup:
        if not isinstance(text, str):
            text = json.dumps(text, indent=2, ensure_ascii=False) if text else ""
        if not text.strip():
            raise ValueError("the file would be empty")
        if self.saved == MAX_FILES:
            raise ValueError(f"{MAX_FILES} files is the most for one question")
        path = new_file.place(self.root, name)
        data = new_file.signed(text, path.suffix.lower(), self.model).encode()
        if len(data) > MAX_BYTES:
            raise ValueError("the file is over 1 MB")
        spot = self._create(path, data)
        self.saved += 1
        shown = spot.relative_to(self.root).as_posix()
        note = "" if spot == path else f" because {path.name} was already there"
        return Lookup(f"Saved as {shown}{note}.", f"Saved to {self.root.name}/{shown}")

    def _create(self, path: Path, data: bytes) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        spot, n = path, 1
        while True:
            try:
                file = open(spot, "xb")  # x: refuses a name that is taken
                break
            except FileExistsError:
                n += 1
                spot = path.with_stem(f"{path.stem}-{n}")
        try:
            with file:
                file.write(data)
            written_log.add(spot, self.model, self.chat, self.question)
        except OSError:
            spot.unlink()  # no half-written or unrecorded file stays
            raise
        return spot