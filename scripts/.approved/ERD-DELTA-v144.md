# ERD-DELTA v144 — Conversation attachments M2: images and scanned PDFs

Images (PNG, JPEG, WebP) and scanned PDFs become attachments. They are kept as records with no text and sent to vision-capable models as labelled images after the question; scanned PDFs are rendered page by page. A model is vision-capable only when listed in the `VISION_MODELS` environment variable (comma-separated model ids), because Vortex does not advertise the capability. `vision.py` holds the checks, `imaging.py` the rendering. New dependencies: `pypdfium2==5.15.2` and `pillow==13.0.0`. Also re-cuts the flaky delete-then-reload browser test (backlog P2) to wait for the server-side delete before reloading.

## Changed acceptance criteria

- AC-248: WHEN a PNG, JPEG or WebP image is supplied, Testchat SHALL keep its name, byte length and original bytes as an image record with its media type and no text.
- AC-249: WHEN a PDF has any page without extractable text, Testchat SHALL keep it as a scanned-PDF record with no text instead of refusing it.
- AC-250: IF input is blank, binary, unreadable, encrypted, oversized or unsupported, an image whose content does not match its extension, or a PDF with a blank page or more than 20 scanned pages, Testchat SHALL refuse it with a readable explanation and leave the draft usable.
- AC-251: WHEN a user sends a question with images or scanned PDFs, Testchat SHALL save them with that user message beside any documents, and SHALL reject a record whose kind, media type and text disagree such that saved history remains unchanged.
- AC-252: WHEN a question includes images and the selected model is listed in VISION_MODELS, Testchat SHALL send them in the current user turn after the question, each labelled with its file name, together with documents, history and web-search sources. Only the question may feed web search.
- AC-253: WHEN a scanned PDF is sent, Testchat SHALL send each page as its own labelled image in page order, and SHALL resize every image so its longest edge is at most 1600 pixels.
- AC-254: IF the selected model is not listed in VISION_MODELS, the conversation's images and scanned pages exceed 20, or image data is unreadable, Testchat SHALL refuse with a readable message before web search or inference, such that no model request is made. It SHALL never silently drop an image.
- AC-255: WHEN choosing files, the picker SHALL offer PNG, JPEG and WebP alongside documents, and each pending image SHALL show a thumbnail beside its name and size.
- AC-256: WHEN asking a follow-up in a conversation with images, including after a reload, Testchat SHALL send the saved images again without re-attaching them.
- AC-257: WHEN preparing a request, Testchat SHALL send documents as text and images and scanned PDFs as images, never one as the other.

## Superseded acceptance criteria

- AC-227: superseded by AC-250. Image-only PDFs are no longer refused (AC-249); `tests/test_attachment_files.py::test_unreadable_files` now cites AC-250 with unchanged cases (its blank PDF is still refused as a blank page).

## Changed files

- `src/services/vision.py` — NEW
- `src/services/imaging.py` — NEW
- `src/services/attachments.py` — EDIT
- `src/services/llm.py` — EDIT
- `src/api/chat.py` — EDIT
- `src/static/attachments.js` — EDIT
- `src/static/index.html` — EDIT
- `src/static/app.js` — EDIT

Acceptance-only carry (no_edit_files): `src/api/threads.py`, `src/static/threads.js`. `tests/conftest.py` adds `VISION_MODELS` for the app under test.

## Test-to-file mapping

* `tests/test_attachment_images.py::test_image_record` -> `src/services/attachments.py`
* `tests/test_attachment_images.py::test_scanned_pdf_record` -> `src/services/attachments.py`
* `tests/test_attachment_images.py::test_unusable_images_refused` -> `src/services/attachments.py`
* `tests/test_attachment_images.py::test_saved_image_record` -> `src/services/attachments.py`
* `tests/test_attachment_files.py::test_unreadable_files` -> `src/services/attachments.py`
* `tests/test_attachment_images.py::test_images_reach_vision_model` -> `src/api/chat.py`
* `tests/test_attachment_images.py::test_scan_pages_and_resizing` -> `src/api/chat.py`
* `tests/test_attachment_images.py::test_refusals_before_inference` -> `src/api/chat.py`
* `tests/test_ui_attachment_images.py::test_images_and_documents_split` -> `src/static/attachments.js`
* `tests/test_ui_attachment_images.py::test_image_preview_and_send` -> `src/static/app.js`
* `tests/test_ui_attachment_images.py::test_image_kept_for_follow_ups` -> `src/static/app.js`
* `tests/test_ui.py::test_reload_after_current_deleted_opens_newest_remaining` -> `src/static/threads.js`

## Task DAG

Task order: T7 (src/services/vision.py) -> T8 (src/services/imaging.py) -> T6 (src/services/attachments.py) -> T9 (src/services/llm.py) -> T2 (src/api/chat.py) -> T1 (src/static/attachments.js) -> T10 (src/static/index.html) -> T3 (src/static/app.js) -> T5 (src/api/threads.py) -> T4 (src/static/threads.js)

`src/services/imaging.py` depends on `src/services/vision.py`
`src/services/attachments.py` depends on `src/services/imaging.py`
`src/services/llm.py` depends on `src/services/attachments.py`
`src/api/chat.py` depends on `src/services/llm.py`
`src/static/attachments.js` depends on `src/api/chat.py`
`src/static/index.html` depends on `src/static/attachments.js`
`src/static/app.js` depends on `src/static/index.html`
`src/api/threads.py` depends on `src/static/app.js`
`src/static/threads.js` depends on `src/api/threads.py`

## Coder briefs (verbatim)

### T7 — src/services/vision.py (new)

Create src/services/vision.py with exactly this content. Write nothing else.

```python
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
```

### T8 — src/services/imaging.py (new)

Create src/services/imaging.py with exactly this content. Write nothing else.

```python
"""Prepare attached images and scanned PDFs for a vision model (M2)."""

import base64
import io

import pypdfium2 as pdfium  # type: ignore[import-untyped]
from PIL import Image, ImageOps

from src.services import vision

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


def prepare_images(model: str | None, refs: list[dict[str, str]]) -> list[tuple[str, str]]:
    if not vision.is_vision_model(model):
        raise ValueError(vision.NO_VISION_MESSAGE)
    parts: list[tuple[str, str]] = []
    for ref in refs:
        try:
            raw = base64.b64decode(ref["data"], validate=True)
            parts.extend(_parts(ref["name"], ref["media_type"], raw))
        except Exception as exc:
            raise ValueError(f"{ref['name']} could not be read as an image") from exc
        if len(parts) > MAX_IMAGE_PARTS:
            raise ValueError(
                f"This conversation has more than {MAX_IMAGE_PARTS} images or scanned "
                f"pages; the limit is {MAX_IMAGE_PARTS}. Start a new conversation."
            )
    return parts
```

### T6 — src/services/attachments.py (edit)

Reply with exactly these 10 SEARCH/REPLACE blocks for src/services/attachments.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator
=======
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator, model_validator

from src.services import vision
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    text: str
=======
    text: str
    kind: Literal["image", "scan"] | None = None
    media_type: str | None = None

    @model_validator(mode="after")
    def _check_kind(self) -> "Attachment":
        vision.check_record(self.kind, self.media_type, self.text)
        return self
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        if not v or not v.strip():
            raise ValueError("Text must be non-blank")
=======
        # Non-blank text is checked per kind in _check_kind (M2).
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    if ext in _TEXT_EXTENSIONS:
=======
    kind: Literal["image", "scan"] | None = None
    media_type: str | None = None
    if ext in _TEXT_EXTENSIONS:
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        text_content = _extract_pdf(raw)
=======
        if vision.is_scanned_pdf(raw):
            kind, media_type, text_content = "scan", "application/pdf", ""
        else:
            text_content = _extract_pdf(raw)
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        text_content = _extract_docx(raw)
=======
        text_content = _extract_docx(raw)
    elif ext in vision.IMAGE_EXTENSIONS:
        kind, media_type, text_content = "image", vision.image_media_type(raw, ext), ""
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
{'.pdf', '.docx'}))}"
=======
{'.pdf', '.docx'} | set(vision.IMAGE_EXTENSIONS)))}"
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    if not text_content or not text_content.strip():
=======
    if kind is None and not text_content.strip():
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        text=text_content,
=======
        text=text_content,
        kind=kind,
        media_type=media_type,
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    return attachment.model_dump()
=======
    return attachment.model_dump(exclude_none=True)
>>>>>>> REPLACE
```

### T9 — src/services/llm.py (edit)

Reply with exactly these 3 SEARCH/REPLACE blocks for src/services/llm.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
    model_identity: str | None = None,
) -> Iterator[StreamChunk]:
=======
    model_identity: str | None = None,
    images: Sequence[tuple[str, str]] = (),
) -> Iterator[StreamChunk]:
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    messages: list[dict[str, str]] = []
=======
    messages: list[dict[str, object]] = []
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    messages.append({"role": "user", "content": message})
=======
    if images:
        # M2: the question, then each labelled image, as content parts.
        parts: list[dict[str, object]] = [{"type": "text", "text": message}]
        for label, url in images:
            parts.append({"type": "text", "text": f"[Image: {label}]"})
            parts.append({"type": "image_url", "image_url": {"url": url}})
        messages.append({"role": "user", "content": parts})
    else:
        messages.append({"role": "user", "content": message})
>>>>>>> REPLACE
```

### T2 — src/api/chat.py (edit)

Reply with exactly these 5 SEARCH/REPLACE blocks for src/api/chat.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
import src.services.attachments as attachments_mod
=======
import src.services.attachments as attachments_mod
import src.services.imaging as imaging_mod
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
class ChatRequest(BaseModel):
=======
class ImageRef(BaseModel):
    name: StrictStr
    media_type: StrictStr
    data: StrictStr


class ChatRequest(BaseModel):
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    documents: list[DocumentRef] = Field(default_factory=list)
=======
    documents: list[DocumentRef] = Field(default_factory=list)
    images: list[ImageRef] = Field(default_factory=list, max_length=100)
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        prompt_message = request.message
=======
        image_parts: list[tuple[str, str]] = []
        if request.images:
            try:
                refs = [ref.model_dump() for ref in request.images]
                image_parts = imaging_mod.prepare_images(request.model, refs)
            except ValueError as exc:
                problem = json.dumps(str(exc))
                yield f'event: error\ndata: {{"message": {problem}}}\n\n'.encode()
                return
        prompt_message = request.message
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
                kwargs["model_identity"] = pinned_identity
=======
                kwargs["model_identity"] = pinned_identity
            if image_parts:
                kwargs["images"] = image_parts
>>>>>>> REPLACE
```

### T1 — src/static/attachments.js (edit)

Reply with exactly these 7 SEARCH/REPLACE blocks for src/static/attachments.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
                result.push({ name: att.name, text: att.text });
=======
                if (att.kind) continue;
                result.push({ name: att.name, text: att.text });
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        result.push({ name: rec.name, text: rec.text });
=======
        if (rec.kind) continue;
        result.push({ name: rec.name, text: rec.text });
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
function formatSize(bytes) {
=======
function imagesFor(messages, pending) {
    const all = [];
    for (const msg of messages) {
        if (msg.role === 'user' && Array.isArray(msg.attachments)) all.push(...msg.attachments);
    }
    all.push(...pending);
    return all.filter((a) => a.kind).map((a) => ({ name: a.name, media_type: a.media_type, data: a.data }));
}

function formatSize(bytes) {
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        const nameSpan = document.createElement('span');
=======
        if (rec.kind === 'image') {
            const thumb = document.createElement('img');
            thumb.setAttribute('data-testid', 'attachment-thumb');
            thumb.alt = '';
            thumb.src = `data:${rec.media_type};base64,${rec.data}`;
            thumb.style.height = '1.5em';
            chip.appendChild(thumb);
        }
        const nameSpan = document.createElement('span');
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    return { name: data.name, size: data.size, text: data.text, data: data.data };
=======
    const record = { name: data.name, size: data.size, text: data.text, data: data.data };
    if (data.kind) Object.assign(record, { kind: data.kind, media_type: data.media_type });
    return record;
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
window.Attachments = { read, reset, label, documentsFor, error };
=======
window.Attachments = { read, reset, label, documentsFor, imagesFor, error };
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
export { read, reset, label, documentsFor, error };
=======
export { read, reset, label, documentsFor, imagesFor, error };
>>>>>>> REPLACE
```

### T10 — src/static/index.html (edit)

Reply with exactly these 1 SEARCH/REPLACE blocks for src/static/index.html, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
.rs,.go" hidden>
=======
.rs,.go,.png,.jpg,.jpeg,.webp" hidden>
>>>>>>> REPLACE
```

### T3 — src/static/app.js (edit)

Reply with exactly these 1 SEARCH/REPLACE blocks for src/static/app.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
        if (modelSelect.value) {
          bodyObj.model = modelSelect.value;
=======
        var attachmentImages = window.Attachments && window.Attachments.imagesFor
          ? window.Attachments.imagesFor(currentThread.messages, pending) : [];
        if (attachmentImages.length > 0) bodyObj.images = attachmentImages;
        if (modelSelect.value) {
          bodyObj.model = modelSelect.value;
>>>>>>> REPLACE
```

### T5 — src/api/threads.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===

### T4 — src/static/threads.js (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===
