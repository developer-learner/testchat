"""Text of any plain-text file, whatever its extension or encoding."""

import re

# Not plain text, or text only to a program. Named so the refusal is clear.
NOT_TEXT = frozenset(
    ".7z .app .avi .bin .bmp .dll .dmg .doc .epub .exe .gif .gz .iso .key .mobi .mov .mp3 .mp4 "
    ".numbers .odt .pages .pkg .ppt .pptx .rar .rtf .svgz .tar .tif .tiff .wav .xls .xlsb .zip".split()
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def decode(raw: bytes, ext: str) -> str:
    """UTF-8, UTF-16 with its mark, or the older Windows encoding."""
    if ext in NOT_TEXT:
        raise ValueError(
            f"Unsupported file type '{ext}'. Use PDF, Word (.docx), Excel (.xlsx), "
            "pictures or any plain-text file."
        )
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            text = raw.decode("utf-16")
        except UnicodeDecodeError as exc:
            raise ValueError("The file is damaged: it is not readable text") from exc
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = _older(raw)
    if _CONTROL.search(text):
        raise ValueError("This is not a text file")
    return text


def _older(raw: bytes) -> str:
    """Exports of older Excel and Windows programs: mostly plain letters."""
    if sum(b > 127 for b in raw) > 0.3 * len(raw):
        raise ValueError("The file is not text in an encoding Testchat knows")
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")
