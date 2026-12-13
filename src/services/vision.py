"""Attachment image checks (M2)."""

import io
import os

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image

IMAGE_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".png": ("PNG", "image/png"),
    ".jpg": ("JPEG", "image/jpeg"),
    ".jpeg": ("JPEG", "image/jpeg"),
    ".webp": ("WEBP", "image/webp"),
}
NO_VISION_MESSAGE = (
    "The selected model can't read images. Choose a model that supports "
    "images, or start a new conversation without them."
)


def image_media_type(raw: bytes, ext: str) -> str:
    fmt, media_type = IMAGE_EXTENSIONS[ext]
    try:
        with Image.open(io.BytesIO(raw)) as image:
            actual = image.format
            image.verify()
    except Exception as exc:
        raise ValueError("File is not a readable image") from exc
    if actual != fmt:
        raise ValueError(f"File content is {actual}, which does not match its {ext} extension")
    return media_type


def is_scanned_pdf(raw: bytes) -> bool:
    try:
        pdf = pdfium.PdfDocument(raw)
    except pdfium.PdfiumError as exc:
        raise ValueError("PDF is encrypted or damaged") from exc
    pages = [pdf[i] for i in range(len(pdf))]
    textless = [p for p in pages if p.get_textpage().count_chars() == 0]
    if not textless:
        return False
    if len(pages) > 20:
        raise ValueError(f"Scanned PDF has {len(pages)} pages; maximum is 20")
    for i, page in enumerate(pages):
        if page in textless and not list(page.get_objects(filter=(pdfium.raw.FPDF_PAGEOBJ_IMAGE,))):
            raise ValueError(f"Page {i + 1} is blank")
    return True


def check_record(kind: str | None, media_type: str | None, text: str) -> None:
    if kind is None and (not text.strip() or media_type is not None):
        raise ValueError("Bad document record")
    if kind == "image" and media_type not in ("image/png", "image/jpeg", "image/webp"):
        raise ValueError("Bad image media type")
    if kind == "scan" and media_type != "application/pdf":
        raise ValueError("Bad scan media type")
    if kind is not None and text:
        raise ValueError("Image records carry no text")


def is_vision_model(model: str | None) -> bool:
    name = model or os.environ.get("LLM_MODEL", "")
    allowed = [m.strip() for m in os.environ.get("VISION_MODELS", "").split(",")]
    return bool(name) and name in allowed