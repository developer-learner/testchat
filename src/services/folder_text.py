"""Text of one file in a connected folder."""

import threading
from collections import OrderedDict
from pathlib import Path

import pypdfium2 as pdfium  # type: ignore[import-untyped]

from src.services import attachments, email_file, epub_file, mobi_file, xlsx

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_TEXT_BYTES = 20 * 1024 * 1024
MAX_CACHED = 400

_lock = threading.Lock()  # guards the cache and PDFium, which is not thread-safe
_cache: OrderedDict[str, tuple[int, int, str]] = OrderedDict()


def _pdf_text(raw: bytes) -> str:
    """Page text in order; empty when every page is a scan."""
    pdf = pdfium.PdfDocument(raw)
    try:
        pages = [page.get_textpage().get_text_bounded().strip() for page in pdf]
    finally:
        pdf.close()
    if not any(pages):
        return ""
    return "\n\n".join(f"[Page {n}]\n{text}" for n, text in enumerate(pages, 1))


def _plain_text(raw: bytes) -> str:
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if b"\0" in raw[:8192]:
        raise ValueError("not a text file")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _document_text(path: Path) -> str:
    raw = path.read_bytes()
    ext = path.suffix.lower()
    try:
        if ext == ".pdf":
            return _pdf_text(raw)
        if ext == ".docx":
            return attachments._extract_docx(raw, MAX_TEXT_BYTES)
        if ext == ".eml":
            return email_file.extract_eml(raw, MAX_TEXT_BYTES)
        if ext == ".epub":
            return epub_file.extract_epub(raw, MAX_TEXT_BYTES)
        if ext == ".mobi":
            return mobi_file.extract_mobi(raw, MAX_TEXT_BYTES)
        return xlsx.extract_xlsx(raw, MAX_TEXT_BYTES)
    except Exception as exc:
        raise ValueError(f"could not be opened: {exc}") from exc


def read_text(path: Path) -> str:
    """All text in the file. Raises ValueError when it has none to give."""
    info = path.stat()
    if info.st_size > MAX_FILE_BYTES:
        raise ValueError("larger than 50 MB")
    if path.suffix.lower() not in (".pdf", ".docx", ".xlsx", ".eml", ".epub", ".mobi"):
        return _plain_text(path.read_bytes())
    key = str(path)
    with _lock:
        hit = _cache.get(key)
        if hit is None or hit[:2] != (info.st_mtime_ns, info.st_size):
            hit = (info.st_mtime_ns, info.st_size, _document_text(path))
            _cache[key] = hit
        _cache.move_to_end(key)
        while len(_cache) > MAX_CACHED:
            _cache.popitem(last=False)
        return hit[2]