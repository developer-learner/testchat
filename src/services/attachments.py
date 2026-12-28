"""Attachment validation and text extraction from file bytes.

Public API: Attachment (strict Pydantic model) and extract_file(name, raw).
All inputs are treated as data only — no disk writes or external fetches.
"""

from __future__ import annotations

import base64
import binascii
import io
import logging
import re
import unicodedata
import zipfile


from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from src.services import email_file, epub_file, mobi_file, plain_text, vision, xlsx

__all__: list[str] = ["Attachment", "extract_file"]

logger: logging.Logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_MAX_NAME_LENGTH: int = 180
_MIN_SIZE: int = 1
_MAX_SIZE: int = 25 << 20  # 25 MiB
_MAX_TEXT_BYTES: int = 1_000_000
TOO_MUCH_TEXT = (
    "The file holds more text than a message can carry. Connect its folder "
    "instead, and the model looks up what it needs."
)

_PDF_MAX_PAGES: int = 2000
_PDF_MAX_TOTAL_BYTES: int = 2_000_000

_DOCX_MAX_ENTRIES: int = 512
_DOCX_MAX_EXPANDED: int = 24 * 1024 * 1024  # 24 MiB

_RISKY_PATH_RE: re.Pattern[str] = re.compile(
    r"(^[/\\]|(^|/)\.\.(/|$)|\.\.)"
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _validate_basename(name: str) -> str:
    """Validate that name is a safe printable basename with no path components."""
    if not name:
        raise ValueError("Filename must not be empty")
    if len(name) > _MAX_NAME_LENGTH:
        raise ValueError(
            f"Filename too long ({len(name)} chars); maximum is {_MAX_NAME_LENGTH}"
        )
    if "/" in name or "\\" in name:
        raise ValueError(
            "Filename must not contain path separators (slash or backslash)"
        )
    for ch in name:
        cat: str = unicodedata.category(ch)
        if cat.startswith("C"):
            raise ValueError(
                f"Filename contains forbidden control character U+{ord(ch):04X}"
            )
        # Space separators (Zs) are visible: macOS screenshot names put
        # U+202F before AM/PM, and str.isprintable() rejects every Zs but " ".
        if not ch.isprintable() and cat != "Zs":
            raise ValueError(
                f"Filename contains non-printable character U+{ord(ch):04X}"
            )
    return name


def _decode_base64_strict(data: str) -> bytes:
    """Decode standard base64 strictly, rejecting any invalid characters."""
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"Invalid base64 encoding: {exc}") from exc


def _is_risky_path(path: str) -> bool:
    """Check whether a zip entry path is risky (absolute, traversal, etc.)."""
    if _RISKY_PATH_RE.search(path):
        return True
    parts: list[str] = path.replace("\\", "/").split("/")
    return ".." in parts


def _check_length(text: str) -> str:
    if len(text.encode("utf-8")) > _MAX_TEXT_BYTES:
        raise ValueError(TOO_MUCH_TEXT)
    return text


def _extract_pdf(raw: bytes) -> str:
    """Extract text from a PDF file using pypdf.PdfReader."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ValueError(
            "PDF support requires the 'pypdf' package; install it to process PDF files"
        ) from exc

    try:
        reader = PdfReader(io.BufferedReader(io.BytesIO(raw)))
    except Exception as exc:
        raise ValueError(f"Malformed PDF file: {exc}") from exc

    if reader.is_encrypted:
        raise ValueError(
            "Encrypted PDFs are not supported; remove password protection first"
        )

    page_count: int = len(reader.pages)
    if page_count == 0:
        raise ValueError(
            "PDF contains no pages; cannot extract text"
        )
    if page_count > _PDF_MAX_PAGES:
        raise ValueError(
            f"PDF has too many pages ({page_count}); "
            f"maximum is {_PDF_MAX_PAGES}"
        )

    parts: list[str] = []
    total_bytes: int = 0

    for i, page in enumerate(reader.pages):
        try:
            page_text: str | None = page.extract_text()
        except Exception as exc:
            raise ValueError(
                f"Failed to extract text from page {i + 1}: {exc}"
            ) from exc

        if not page_text or not page_text.strip():
            page_text = f"[Page {i + 1} has no readable text]"

        encoded_page: bytes = page_text.encode("utf-8")
        total_bytes += len(encoded_page)
        if total_bytes > _PDF_MAX_TOTAL_BYTES:
            raise ValueError(TOO_MUCH_TEXT)
        parts.append(page_text)

    return _check_length("\n".join(parts))


def _extract_docx(raw: bytes, limit: int = _MAX_TEXT_BYTES) -> str:
    """Extract text from a DOCX file by walking paragraphs and table rows."""
    try:
        from docx import Document
    except ImportError as exc:
        raise ValueError(
            "DOCX support requires the 'python-docx' package; "
            "install it to process DOCX files"
        ) from exc

    # --- Phase 1: inspect zip central directory before full parse ---------
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Malformed DOCX file (not a valid ZIP archive): {exc}") from exc
    except Exception as exc:
        raise ValueError(f"Cannot open DOCX archive: {exc}") from exc

    with zf:
        infos = zf.infolist()

        if len(infos) > _DOCX_MAX_ENTRIES:
            raise ValueError(
                f"DOCX archive has too many entries ({len(infos)}); "
                f"maximum is {_DOCX_MAX_ENTRIES}"
            )

        total_expanded: int = sum(info.file_size for info in infos)
        if total_expanded > _DOCX_MAX_EXPANDED:
            raise ValueError(
                f"DOCX expanded size ({total_expanded} bytes) exceeds "
                f"{_DOCX_MAX_EXPANDED} byte limit"
            )

        for info in infos:
            if info.flag_bits & 0x1:
                raise ValueError(
                    "Encrypted DOCX archives are not supported"
                )
            if _is_risky_path(info.filename):
                raise ValueError(
                    f"Suspicious path in DOCX archive: '{info.filename}'"
                )

    # --- Phase 2: parse document structure --------------------------------
    try:
        doc = Document(io.BufferedReader(io.BytesIO(raw)))
    except Exception as exc:
        error_msg: str = str(exc).lower()
        if "encrypted" in error_msg or "password" in error_msg:
            raise ValueError(
                "Encrypted DOCX files are not supported"
            ) from exc
        raise ValueError(f"Malformed DOCX file: {exc}") from exc

    # --- Phase 3: walk body elements in document order --------------------
    parts = []
    body = doc.element.body

    for child in body:
        tag: str = child.tag.split("}")[-1] if "}" in child.tag else child.tag

        if tag == "p":
            from docx.text.paragraph import Paragraph
            para = Paragraph(child, doc)
            parts.append(para.text)

        elif tag == "tbl":
            from docx.table import Table
            table = Table(child, doc)
            for row in table.rows:
                cells: list[str] = [cell.text for cell in row.cells]
                parts.append("\t".join(cells))

    result: str = "\n".join(parts)
    if len(result.encode("utf-8")) > limit:
        raise ValueError(TOO_MUCH_TEXT)
    return result


# ---------------------------------------------------------------------------
# Public Pydantic model
# ---------------------------------------------------------------------------


class Attachment(BaseModel):
    """Strict attachment payload validated on construction.

    Fields
    ------
    name : str
        Printable basename, 1..180 characters. Slashes, backslashes, and
        all control characters are rejected.
    size : int
        Byte count of the original, at most _MAX_SIZE.
    data : str
        Standard base64-encoded content. Must decode to exactly *size* bytes.
    file : str
        Instead of *data*: the id of an original kept beside the chats.
    text : str
        Extracted text, at most _MAX_TEXT_BYTES as UTF-8.
    """

    model_config = ConfigDict(strict=True)

    name: str
    size: int
    data: str | None = None
    file: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    text: str
    kind: Literal["image", "scan"] | None = None
    media_type: str | None = None

    @model_validator(mode="after")
    def _check_kind(self) -> "Attachment":
        vision.check_record(self.kind, self.media_type, self.text)
        if (self.data is None) == (self.file is None):
            raise ValueError("An attachment has either its data or a kept file")
        return self

    @field_validator("name")
    @classmethod
    def _check_name(cls, v: str) -> str:
        return _validate_basename(v)

    @field_validator("size")
    @classmethod
    def _check_size(cls, v: int) -> int:
        if v < _MIN_SIZE:
            raise ValueError(
                f"Size must be at least {_MIN_SIZE} byte"
            )
        if v > _MAX_SIZE:
            raise ValueError(
                f"Size must not exceed {_MAX_SIZE >> 20} MiB"
            )
        return v

    @field_validator("data")
    @classmethod
    def _check_data(cls, v: str | None, info: ValidationInfo) -> str | None:
        if v is None:
            return v
        decoded: bytes = _decode_base64_strict(v)
        expected: int | None = info.data.get("size")
        if expected is not None and len(decoded) != expected:
            raise ValueError(
                f"Decoded data length ({len(decoded)}) does not match "
                f"declared size ({expected})"
            )
        return v

    @field_validator("text")
    @classmethod
    def _check_text(cls, v: str) -> str:
        # Non-blank text is checked per kind in _check_kind (M2).
        return _check_length(v)


# ---------------------------------------------------------------------------
# Public extraction function
# ---------------------------------------------------------------------------


def extract_file(name: str, raw: bytes) -> dict[str, str | int]:
    """Validate and extract text content from a named file's raw bytes.

    Parameters
    ----------
    name : str
        Filename with extension used to determine extraction strategy.
    raw : bytes
        Raw file content.

    Returns
    -------
    dict[str, str | int]
        Validated ``model_dump()`` of an :class:`Attachment` instance with
        keys ``name``, ``size``, ``data``, and ``text``.

    Raises
    ------
    ValueError
        On invalid filename, unsupported type, malformed content, or any
        constraint violation. Messages are human-readable.
    """
    # -- Limit / validate inputs before parsing ----------------------------
    if not isinstance(name, str):
        raise ValueError("Filename must be a string")
    if not isinstance(raw, bytes):
        raise ValueError("Raw content must be bytes")

    if not raw:
        raise ValueError("File content is empty")

    if len(raw) > _MAX_SIZE:
        raise ValueError(
            f"File size ({len(raw)} bytes) exceeds the {_MAX_SIZE >> 20} MiB limit"
        )

    _validate_basename(name)

    dot_pos: int = name.rfind(".")
    ext: str = name[dot_pos:].lower() if dot_pos >= 0 else ""

    # -- Dispatch by extension ---------------------------------------------
    kind: Literal["image", "scan"] | None = None
    media_type: str | None = None
    if ext in vision.HEIC_EXTENSIONS:
        name, raw, ext = name[:dot_pos] + ".jpg", vision.heic_to_jpeg(raw), ".jpg"
    text_content: str
    if ext == ".pdf":
        if vision.is_scanned_pdf(raw):
            kind, media_type, text_content = "scan", "application/pdf", ""
        else:
            text_content = _extract_pdf(raw)
    elif ext == ".docx":
        text_content = _extract_docx(raw)
    elif ext == ".xlsx":
        text_content = xlsx.extract_xlsx(raw)
    elif ext == ".eml":
        text_content = email_file.extract_eml(raw)
    elif ext == ".epub":
        text_content = epub_file.extract_epub(raw)
    elif ext == ".mobi":
        text_content = mobi_file.extract_mobi(raw)
    elif ext in vision.IMAGE_EXTENSIONS:
        kind, media_type, text_content = "image", vision.image_media_type(raw, ext), ""
    else:
        text_content = _check_length(plain_text.decode(raw, ext))

    if kind is None and not text_content.strip():
        raise ValueError("No extractable text found in file")

    # -- Build and validate the strict model -------------------------------
    b64_data: str = base64.b64encode(raw).decode("ascii")

    attachment = Attachment(
        name=name,
        size=len(raw),
        data=b64_data,
        text=text_content,
        kind=kind,
        media_type=media_type,
    )

    logger.debug(
        "Extracted %d bytes of text from '%s' (%d raw bytes)",
        len(text_content),
        name,
        len(raw),
    )

    return attachment.model_dump(exclude_none=True)