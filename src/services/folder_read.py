"""Show the model one file from a connected folder."""

from pathlib import Path
from typing import NamedTuple

from src.services import folder_files, folder_text, imaging, vision

SECTION = 12_000


class Lookup(NamedTuple):
    text: str
    step: str
    images: list[tuple[str, str]] = []


def read_file(root: Path, name: str, start: int, can_see: bool) -> Lookup:
    path = folder_files.find_file(root, name)
    shown = path.relative_to(root).as_posix()
    step = f"Read {shown}"
    kind = path.suffix.lower()
    media = vision.IMAGE_EXTENSIONS.get(kind, ("", "application/pdf"))[1]
    text = "" if kind in vision.IMAGE_EXTENSIONS else folder_text.read_text(path)
    if text or kind not in (".pdf", *vision.IMAGE_EXTENSIONS):
        end = start + SECTION
        head = f"{shown}, characters {start}-{min(end, len(text))} of {len(text)}."
        if end < len(text):
            head += f" For more, call read_file with start={end}."
        return Lookup(f"{head}\n\n{text[start:end]}", step)
    if not can_see:
        return Lookup(f"{shown} is a picture or scan. The selected model cannot see images.", step)
    images = imaging._parts(shown, media, path.read_bytes())
    if len(images) > imaging.MAX_IMAGE_PARTS:
        return Lookup(f"{shown} is a scan with too many pages to view.", step)
    return Lookup(f"{shown} is shown in the next message.", step, images)