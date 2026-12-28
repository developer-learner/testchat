"""Prepare attached images and scanned PDFs for a vision model (M2)."""

import base64
import io

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageOps

from src.services import kept_files, vision

MAX_IMAGE_PARTS = 20
MAX_EDGE = 1600


def _data_url(image: Image.Image) -> str:
    image = ImageOps.exif_transpose(image)
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", rgba.size, "white")
    flat.paste(rgba, mask=rgba.getchannel("A"))
    flat.thumbnail((MAX_EDGE, MAX_EDGE))
    out = io.BytesIO()
    flat.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def _parts(name: str, media_type: str, raw: bytes) -> list[tuple[str, str]]:
    if media_type not in ("application/pdf", "image/png", "image/jpeg", "image/webp"):
        raise ValueError(f"Unsupported image type {media_type}")
    if media_type == "application/pdf":
        pdf = pdfium.PdfDocument(raw)
        result = []
        for i in range(len(pdf)):
            page = pdf[i]
            scale = min(MAX_EDGE / max(page.get_size()), 2.0)
            result.append((f"{name} page {i + 1}", _data_url(page.render(scale=scale).to_pil())))
        return result
    with Image.open(io.BytesIO(raw)) as image:
        return [(name, _data_url(image))]


def _original(ref: dict[str, str]) -> bytes:
    if not ref.get("file"):
        return base64.b64decode(ref["data"], validate=True)
    path = kept_files.find(ref["file"])
    if path is None:
        raise ValueError("the kept file is gone")
    return path.read_bytes()


def prepare_images(model: str | None, refs: list[dict[str, str]]) -> list[tuple[str, str]]:
    if not vision.is_vision_model(model):
        raise ValueError(vision.NO_VISION_MESSAGE)
    parts: list[tuple[str, str]] = []
    for ref in refs:
        try:
            raw = _original(ref)
            parts.extend(_parts(ref["name"], ref["media_type"], raw))
        except Exception as exc:
            raise ValueError(f"{ref['name']} could not be read as an image") from exc
        if len(parts) > MAX_IMAGE_PARTS:
            raise ValueError(
                f"This conversation has more than {MAX_IMAGE_PARTS} images or scanned "
                f"pages; the limit is {MAX_IMAGE_PARTS}. Start a new conversation."
            )
    return parts