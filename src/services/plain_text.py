"""Text of a plain-text file."""

import re

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
EXTENSIONS = frozenset(
    ".txt .md .csv .py .js .ts .c .h .cpp .java .swift .json .html .css .rs .go".split()
)


def decode(raw: bytes, ext: str) -> str:
    if ext not in EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The file is not UTF-8 text") from exc
    if _CONTROL.search(text):
        raise ValueError("This is not a text file")
    return text
