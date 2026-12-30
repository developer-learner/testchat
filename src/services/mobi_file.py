"""MOBI file extraction service."""

from __future__ import annotations

import logging
import os
import shutil
import struct
import tempfile
from pathlib import Path
from typing import Tuple, cast

import mobi  # type: ignore[import-untyped]

from src.services.epub_file import extract_epub
from src.services.html_text import html_to_text

logger = logging.getLogger(__name__)

MAX_TEXT_BYTES: int = 1_000_000
MAX_EXPANDED: int = 24 * 1024 * 1024


def _validate_palmdb(data: bytes) -> None:
    """Validate PalmDB and PalmDOC headers before unpacking."""
    if len(data) < 86:
        raise ValueError("Not a valid MOBI book")

    signature = data[60:68]
    if signature not in (b"BOOKMOBI", b"TEXtREAd"):
        raise ValueError("Not a valid MOBI book")

    num_records = struct.unpack_from(">H", data, 76)[0]
    if num_records < 1:
        raise ValueError("Not a valid MOBI book")

    record_table_end = 78 + num_records * 8
    if len(data) < record_table_end:
        raise ValueError("Not a valid MOBI book")

    record0_offset = struct.unpack_from(">I", data, 78)[0]
    if record0_offset + 16 > len(data):
        raise ValueError("Not a valid MOBI book")

    (
        compression,
        _unused,
        text_length,
        _record_count,
        _record_size,
        encryption_type,
        _reserved,
    ) = struct.unpack_from(">HHIHHHH", data, record0_offset)

    if text_length > MAX_EXPANDED:
        raise ValueError(
            f"Uncompressed text length {text_length} exceeds maximum "
            f"expanded size of {MAX_EXPANDED} bytes"
        )

    if encryption_type != 0:
        raise ValueError("The MOBI book is copy-protected/DRM")


def _process_extracted_file(file_path: str, limit: int) -> str:
    """Process the extracted MOBI file based on its extension."""
    suffix = Path(file_path).suffix.lower()

    if suffix == ".epub":
        epub_bytes = Path(file_path).read_bytes()
        return extract_epub(epub_bytes, limit=limit)

    if suffix in (".html", ".htm"):
        html_bytes = Path(file_path).read_bytes()

        if len(html_bytes) > MAX_EXPANDED:
            raise ValueError(
                f"Extracted HTML file exceeds maximum expanded size "
                f"of {MAX_EXPANDED} bytes"
            )

        try:
            logger.debug("Decoding HTML as UTF-8")
            html_content = html_bytes.decode("utf-8")
        except UnicodeDecodeError:
            try:
                logger.debug("Falling back to cp1252 decoding")
                html_content = html_bytes.decode("cp1252")
            except UnicodeDecodeError:
                logger.debug("Falling back to latin-1 decoding")
                html_content = html_bytes.decode("latin-1")

        text = html_to_text(html_content)

        if not text.strip():
            raise ValueError("Extracted text is blank")

        if len(text.encode("utf-8")) > limit:
            raise ValueError(
                "The book holds more text than a message can carry. "
                "Connect its folder instead."
            )

        return text

    raise ValueError(f"Unsupported extracted file extension: {suffix}")


def extract_mobi(data: bytes, limit: int = MAX_TEXT_BYTES) -> str:
    """Extract plain text from MOBI book bytes.

    Args:
        data: Raw MOBI file bytes.
        limit: Maximum number of bytes of text to return.

    Returns:
        Extracted plain text.

    Raises:
        ValueError: If the data is not a valid MOBI book, is DRM-protected,
            or contains an unsupported file type.
    """
    _validate_palmdb(data)

    tmp_dir = tempfile.mkdtemp()
    output_dir: str | None = None
    try:
        book_path = os.path.join(tmp_dir, "book.mobi")
        with open(book_path, "wb") as f:
            f.write(data)

        try:
            result = mobi.extract(book_path)
            output_dir, extracted_file = cast(Tuple[str, str], result)
            return _process_extracted_file(extracted_file, limit)
        except ValueError:
            raise
        except Exception as exc:
            error_msg = str(exc).lower()
            if "encrypt" in error_msg or "drm" in error_msg:
                logger.warning("MOBI extraction failed due to DRM/encryption")
                raise ValueError("The MOBI book is copy-protected/DRM") from exc
            logger.warning("MOBI extraction failed: %s", exc)
            raise ValueError("Malformed MOBI file") from exc
    finally:
        if output_dir is not None:
            shutil.rmtree(output_dir, ignore_errors=True)
        shutil.rmtree(tmp_dir, ignore_errors=True)