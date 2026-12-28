"""Attachment image checks (M2)."""

import io
import os

import pillow_heif  # type: ignore[import-untyped]
import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageOps

IMAGE_EXTENSIONS: dict[str, tuple[str, str]] = {
    ".png": ("PNG", "image/png"),
    ".jpg": ("JPEG", "image/jpeg"),
    ".jpeg": ("JPEG", "image/jpeg"),
    ".webp": ("WEBP", "image/webp"),
}
HEIC_EXTENSIONS = (".heic", ".heif")  # iPhone photos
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


def heic_to_jpeg(raw: bytes) -> bytes:
    """Browsers and models cannot open HEIC."""
    try:
        photo = pillow_heif.open_heif(io.BytesIO(raw)).to_pillow()
        out = io.BytesIO()
        ImageOps.exif_transpose(photo).convert("RGB").save(out, "JPEG", quality=90)
    except Exception as exc:
        raise ValueError("File is not a readable HEIC photo") from exc
    return out.getvalue()


def is_scanned_pdf(raw: bytes) -> bool:
    """True when the model must look at the pages; False when their text will do."""
    try:
        pdf = pdfium.PdfDocument(raw)
    except pdfium.PdfiumError as exc:
        raise ValueError("PDF is encrypted or damaged") from exc
    pages = [pdf[i] for i in range(len(pdf))]
    textless = [p for p in pages if p.get_textpage().count_chars() == 0]
    if not textless:
        return False
    pictured = [p for p in textless if list(p.get_objects(filter=(pdfium.raw.FPDF_PAGEOBJ_IMAGE,)))]
    if not pictured:
        if len(textless) == len(pages):
            raise ValueError("The PDF is blank")
        return False
    if len(pages) <= 20:
        return True
    if len(textless) * 2 <= len(pages):
        return False  # a long document with some picture pages
    raise ValueError(f"Scanned PDF has {len(pages)} pages; maximum is 20")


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