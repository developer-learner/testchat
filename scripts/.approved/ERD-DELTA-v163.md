# ERD-DELTA v163 — Room for files

The size limits grow, plain text is recognised by its content, and iPhone photos are turned into JPEG. Every save writes all chats, so an original over 1 MiB is kept in `data/files/<id>` by `kept_files.py` and the chat holds only the id; older records keep their `data`. `file-room.js` estimates the tokens of the open chat's files and compares them with half of the picked model's memory, which `context-use.js` already knows. `paste.js` hands pasted files to `window.Attachments.add`. A model reads 80 pages in some seconds, slower ones in minutes, so the wait for a reply is up to 600 s.

## Changed acceptance criteria

- AC-369: WHEN a file is plain text, Testchat SHALL read it whatever its extension, or with none, and IF its content is not text or its format is one that is not text, Testchat SHALL refuse it with a readable reason.
- AC-370: WHEN a text file is in UTF-16 with its byte mark or in the older Windows encoding, Testchat SHALL read it with its accents and quotes intact.
- AC-371: WHEN an iPhone photo (.heic or .heif) is attached, Testchat SHALL keep it as an upright JPEG with the same name and the extension .jpg.
- AC-372: WHEN a message is sent, Testchat SHALL take up to 10 files of up to 25 MiB each and up to 1000000 bytes of text, and IF one is over a limit it SHALL refuse it with a readable reason.
- AC-373: WHEN an attached original is larger than 1 MiB, Testchat SHALL keep it in a file beside the chats and only its id in the chat, such that it is shown, sent to the model and reopened as before while saving a chat stays fast.
- AC-374: WHILE a kept original is older than a week and no chat or backup of the chats names it, Testchat SHALL remove it at the next one kept, such that every original in use stays.
- AC-375: WHEN some pages of a PDF have no text and no picture, Testchat SHALL read the others and mark those pages.
- AC-376: WHILE text files wait to be sent, Testchat SHALL show what share of the chat's room for files they take together with the files already in the chat, half of the picked model's memory being the whole, and WHEN another model is picked it SHALL show the share for that one.
- AC-377: IF the files need more than that room, Testchat SHALL say so and what to do, and refuse to send, such that the typed question and the files stay.
- AC-378: WHEN a copied picture or file is pasted into the message box, Testchat SHALL attach it, a screenshot named by the time, and IF text was copied with it, Testchat SHALL paste only the text.
- AC-379: WHEN a picture larger than 1 MiB is attached, Testchat SHALL show it, send it, and send it again with later questions, also after a reload.

## Superseded acceptance criteria

- AC-227: narrowed. An older text encoding is read, not refused (AC-370).
- AC-229: The limit is 25 MiB and plain text of any extension is supported (AC-369, AC-372).
- AC-233: The page refuses by the picked model's room (AC-377); the server refuses over 1000000 bytes of text.
- AC-249: narrowed. A long PDF in which at most half of the pages lack text is read as text.
- AC-250: narrowed. A PDF is refused as blank only when every page is; other blank pages are marked (AC-375).
- AC-259: The limit for a workbook's text is 1000000 bytes.
- AC-294: The limits are ten files and 25 MiB.

## Changed files

- `src/services/plain_text.py` — EDIT
- `src/services/xlsx.py` — EDIT
- `src/services/vision.py` — EDIT
- `src/services/kept_files.py` — NEW
- `src/services/llm.py` — EDIT
- `src/services/imaging.py` — EDIT
- `src/services/attachments.py` — EDIT
- `src/api/folders.py` — EDIT
- `src/api/threads.py` — EDIT
- `src/api/chat.py` — EDIT
- `src/static/context-use.js` — EDIT
- `src/static/file-room.css` — NEW
- `src/static/file-room.js` — NEW
- `src/static/paste.js` — NEW
- `src/static/index.html` — EDIT
- `src/static/app.js` — EDIT
- `src/static/attachments.js` — EDIT

## Test-to-file mapping

* `tests/test_room_files.py::test_any_plain_text_is_read` -> `src/services/plain_text.py`
* `tests/test_room_files.py::test_older_text_encodings_are_read` -> `src/services/plain_text.py`
* `tests/test_room_files.py::test_files_that_are_not_text_are_refused` -> `src/services/plain_text.py`
* `tests/test_room_files.py::test_iphone_photo_becomes_a_jpeg` -> `src/services/attachments.py`
* `tests/test_room_files.py::test_pdf_with_some_pages_without_text_is_read` -> `src/services/attachments.py`
* `tests/test_room_files.py::test_ten_files_per_message` -> `src/api/threads.py`
* `tests/test_room_files.py::test_long_text_and_big_files_are_taken` -> `src/api/chat.py`
* `tests/test_room_files.py::test_big_original_is_kept_beside_the_chats` -> `src/api/chat.py`
* `tests/test_room_files.py::test_a_kept_file_that_is_missing_or_unnamed_is_refused` -> `src/api/chat.py`
* `tests/test_room_files.py::test_kept_files_no_chat_names_are_removed_after_a_week` -> `src/api/chat.py`
* `tests/test_attachment_files.py::test_unreadable_files` -> `src/services/attachments.py`
* `tests/test_attachment_files.py::test_rejected_upload` -> `src/api/chat.py`
* `tests/test_attachment_xlsx.py::test_xlsx_upload_and_rejections` -> `src/services/attachments.py`
* `tests/test_attachment_turns.py::test_budget_rejects_before_inference` -> `src/api/chat.py`
* `tests/test_folder_pick.py::test_choices_that_cannot_be_used_say_why` -> `src/api/folders.py`
* `tests/test_ui_room.py::test_meter_shows_the_share_and_follows_the_model` -> `src/static/attachments.js`
* `tests/test_ui_room.py::test_too_much_text_is_stopped_before_sending` -> `src/static/attachments.js`
* `tests/test_ui_room.py::test_pasted_screenshot_is_attached` -> `src/static/attachments.js`
* `tests/test_ui_room.py::test_copied_text_with_a_picture_of_it_stays_text` -> `src/static/attachments.js`
* `tests/test_ui_room.py::test_big_picture_is_sent_shown_and_kept` -> `src/static/attachments.js`

## Task DAG

Task order: T3 (src/services/plain_text.py) -> T4 (src/services/xlsx.py) -> T5 (src/services/vision.py) -> T6 (src/services/kept_files.py) -> T7 (src/services/llm.py) -> T8 (src/services/imaging.py) -> T9 (src/services/attachments.py) -> T10 (src/api/folders.py) -> T11 (src/api/threads.py) -> T12 (src/api/chat.py) -> T13 (src/static/context-use.js) -> T14 (src/static/file-room.css) -> T15 (src/static/file-room.js) -> T16 (src/static/paste.js) -> T17 (src/static/index.html) -> T1 (src/static/app.js) -> T18 (src/static/attachments.js)

`src/services/xlsx.py` depends on `src/services/plain_text.py`
`src/services/vision.py` depends on `src/services/xlsx.py`
`src/services/kept_files.py` depends on `src/services/vision.py`
`src/services/llm.py` depends on `src/services/kept_files.py`
`src/services/imaging.py` depends on `src/services/llm.py`
`src/services/attachments.py` depends on `src/services/imaging.py`
`src/api/folders.py` depends on `src/services/attachments.py`
`src/api/threads.py` depends on `src/api/folders.py`
`src/api/chat.py` depends on `src/api/threads.py`
`src/static/context-use.js` depends on `src/api/chat.py`
`src/static/file-room.css` depends on `src/static/context-use.js`
`src/static/file-room.js` depends on `src/static/file-room.css`
`src/static/paste.js` depends on `src/static/file-room.js`
`src/static/index.html` depends on `src/static/paste.js`
`src/static/app.js` depends on `src/static/index.html`
`src/static/attachments.js` depends on `src/static/app.js`

## Coder briefs (verbatim)

### T3 — src/services/plain_text.py (replaces)

Reply with exactly these 4 SEARCH/REPLACE blocks for src/services/plain_text.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
"""Text of a plain-text file."""
=======
"""Text of any plain-text file, whatever its extension or encoding."""
>>>>>>> REPLACE
<<<<<<< SEARCH
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
EXTENSIONS = frozenset(
    ".txt .md .csv .py .js .ts .c .h .cpp .java .swift .json .html .css .rs .go".split()
)
=======
# Not plain text, or text only to a program. Named so the refusal is clear.
NOT_TEXT = frozenset(
    ".7z .app .avi .bin .bmp .dll .dmg .doc .epub .exe .gif .gz .iso .key .mobi .mov .mp3 .mp4 "
    ".numbers .odt .pages .pkg .ppt .pptx .rar .rtf .svgz .tar .tif .tiff .wav .xls .xlsb .zip".split()
)
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
>>>>>>> REPLACE
<<<<<<< SEARCH
    if ext not in EXTENSIONS:
        raise ValueError(f"Unsupported file type '{ext}'")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The file is not UTF-8 text") from exc
=======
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
>>>>>>> REPLACE
<<<<<<< SEARCH
    return text
=======
    return text


def _older(raw: bytes) -> str:
    """Exports of older Excel and Windows programs: mostly plain letters."""
    if sum(b > 127 for b in raw) > 0.3 * len(raw):
        raise ValueError("The file is not text in an encoding Testchat knows")
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")
>>>>>>> REPLACE
```

### T4 — src/services/xlsx.py (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/services/xlsx.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
MAX_TEXT_BYTES = 24_000
=======
MAX_TEXT_BYTES = 1_000_000
>>>>>>> REPLACE
<<<<<<< SEARCH
                    raise ValueError(f"Extracted XLSX text exceeds {limit} bytes")
=======
                    raise ValueError(
                        "The workbook holds more text than a message can carry. Connect its "
                        "folder instead, and the model looks up what it needs."
                    )
>>>>>>> REPLACE
```

### T5 — src/services/vision.py (replaces)

Reply with exactly these 5 SEARCH/REPLACE blocks for src/services/vision.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
import pypdfium2 as pdfium  # type: ignore[import-untyped]
=======
import pillow_heif  # type: ignore[import-untyped]
import pypdfium2 as pdfium  # type: ignore[import-untyped]
>>>>>>> REPLACE
<<<<<<< SEARCH
from PIL import Image
=======
from PIL import Image, ImageOps
>>>>>>> REPLACE
<<<<<<< SEARCH
NO_VISION_MESSAGE = (
=======
HEIC_EXTENSIONS = (".heic", ".heif")  # iPhone photos
NO_VISION_MESSAGE = (
>>>>>>> REPLACE
<<<<<<< SEARCH
def is_scanned_pdf(raw: bytes) -> bool:
=======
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
>>>>>>> REPLACE
<<<<<<< SEARCH
    if len(pages) > 20:
        raise ValueError(f"Scanned PDF has {len(pages)} pages; maximum is 20")
    for i, page in enumerate(pages):
        if page in textless and not list(page.get_objects(filter=(pdfium.raw.FPDF_PAGEOBJ_IMAGE,))):
            raise ValueError(f"Page {i + 1} is blank")
    return True
=======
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
>>>>>>> REPLACE
```

### T6 — src/services/kept_files.py (new)

Create src/services/kept_files.py with exactly this content. Write nothing else.

```python
"""Originals of larger attached files, kept beside the chats and not inside
them: every save writes all chats, so a big file in one would slow each save."""

import os
import re
import time
import uuid
from pathlib import Path

APART = 1024 * 1024  # larger files are kept here, smaller ones in the chat
UNUSED_DAYS = 7


def _chats() -> Path:
    return Path(os.environ.get("TESTCHAT_DATA", "data/threads.json"))


def folder() -> Path:
    return _chats().parent / "files"


def find(file_id: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{32}", file_id):
        return None
    path = folder() / file_id
    return path if path.is_file() else None


def keep(raw: bytes) -> str:
    """Store a file and return its id."""
    folder().mkdir(parents=True, exist_ok=True)
    forget_unused()
    file_id = uuid.uuid4().hex
    path = folder() / file_id
    part = path.with_suffix(".part")
    part.write_bytes(raw)
    os.replace(part, path)
    return file_id


def forget_unused() -> None:
    """Remove files that no chat names any more, nor any backup of the chats."""
    old = time.time() - UNUSED_DAYS * 86400
    unsure = [p for p in folder().iterdir() if p.stat().st_mtime < old]
    if not unsure:
        return
    chats = _chats()
    named = "".join(p.read_text("utf-8", "replace") for p in chats.parent.glob(chats.name + "*"))
    for path in unsure:
        if path.stem not in named:
            path.unlink()


def media_type(raw: bytes) -> str:
    """What a browser may show; anything else is only handed over."""
    if raw[:5] == b"%PDF-":
        return "application/pdf"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"
```

### T7 — src/services/llm.py (replaces)

Reply with exactly these 1 SEARCH/REPLACE blocks for src/services/llm.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
    LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "120"))
=======
    LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "600"))
>>>>>>> REPLACE
```

### T8 — src/services/imaging.py (replaces)

Reply with exactly these 3 SEARCH/REPLACE blocks for src/services/imaging.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from src.services import vision
=======
from src.services import kept_files, vision
>>>>>>> REPLACE
<<<<<<< SEARCH
def prepare_images(model: str | None, refs: list[dict[str, str]]) -> list[tuple[str, str]]:
=======
def _original(ref: dict[str, str]) -> bytes:
    if not ref.get("file"):
        return base64.b64decode(ref["data"], validate=True)
    path = kept_files.find(ref["file"])
    if path is None:
        raise ValueError("the kept file is gone")
    return path.read_bytes()


def prepare_images(model: str | None, refs: list[dict[str, str]]) -> list[tuple[str, str]]:
>>>>>>> REPLACE
<<<<<<< SEARCH
            raw = base64.b64decode(ref["data"], validate=True)
=======
            raw = _original(ref)
>>>>>>> REPLACE
```

### T9 — src/services/attachments.py (replaces)

Reply with exactly these 9 SEARCH/REPLACE blocks for src/services/attachments.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from pydantic import BaseModel, ConfigDict, ValidationInfo, field_validator, model_validator
=======
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator
>>>>>>> REPLACE
<<<<<<< SEARCH
_MAX_SIZE: int = 5_242_880  # 5 MiB
_MAX_TEXT_BYTES: int = 24_000
=======
_MAX_SIZE: int = 25 << 20  # 25 MiB
_MAX_TEXT_BYTES: int = 1_000_000
>>>>>>> REPLACE
<<<<<<< SEARCH
_PDF_MAX_PAGES: int = 200
=======
_PDF_MAX_PAGES: int = 2000
>>>>>>> REPLACE
<<<<<<< SEARCH
            raise ValueError(f"Page {i + 1} has no readable text")
=======
            page_text = f"[Page {i + 1} has no readable text]"
>>>>>>> REPLACE
<<<<<<< SEARCH
    text : str
=======
    file : str
        Instead of *data*: the id of an original kept beside the chats.
    text : str
>>>>>>> REPLACE
<<<<<<< SEARCH
    data: str
=======
    data: str | None = None
    file: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
>>>>>>> REPLACE
<<<<<<< SEARCH
        return self
=======
        if (self.data is None) == (self.file is None):
            raise ValueError("An attachment has either its data or a kept file")
        return self
>>>>>>> REPLACE
<<<<<<< SEARCH
    def _check_data(cls, v: str, info: ValidationInfo) -> str:
=======
    def _check_data(cls, v: str | None, info: ValidationInfo) -> str | None:
        if v is None:
            return v
>>>>>>> REPLACE
<<<<<<< SEARCH
    text_content: str
=======
    if ext in vision.HEIC_EXTENSIONS:
        name, raw, ext = name[:dot_pos] + ".jpg", vision.heic_to_jpeg(raw), ".jpg"
    text_content: str
>>>>>>> REPLACE
```

### T10 — src/api/folders.py (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/api/folders.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
MAX_FILES = 4
MAX_FILE_BYTES = 5 * 1024 * 1024
=======
MAX_FILES = 10
MAX_FILE_BYTES = 25 * 1024 * 1024
>>>>>>> REPLACE
<<<<<<< SEARCH
                raise HTTPException(status_code=422, detail=f"{p.name} exceeds the 5 MiB limit")
=======
                raise HTTPException(status_code=422, detail=f"{p.name} exceeds the 25 MiB limit")
>>>>>>> REPLACE
```

### T11 — src/api/threads.py (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/api/threads.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
    """Allow at most four attachments, and only on user messages."""
=======
    """Allow at most ten attachments, and only on user messages."""
>>>>>>> REPLACE
<<<<<<< SEARCH
    if len(attachments) > 4:
        raise ValueError("At most four attachments per message")
=======
    if len(attachments) > 10:
        raise ValueError("At most ten attachments per message")
>>>>>>> REPLACE
```

### T12 — src/api/chat.py (replaces)

Reply with exactly these 8 SEARCH/REPLACE blocks for src/api/chat.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
import json
=======
import base64
import json
>>>>>>> REPLACE
<<<<<<< SEARCH
from fastapi import APIRouter, HTTPException, Query, Request
=======
from fastapi import APIRouter, HTTPException, Query, Request, Response
>>>>>>> REPLACE
<<<<<<< SEARCH
from src.services import folder_access, folder_chat, folder_prompt, vision, websearch
=======
from src.services import folder_access, folder_chat, folder_prompt, kept_files, vision, websearch
>>>>>>> REPLACE
<<<<<<< SEARCH
_MAX_ATTACHMENT_BYTES: int = 5_242_880
_MAX_DOCUMENT_TEXT_BYTES: int = 24_000
=======
_MAX_ATTACHMENT_BYTES: int = 25 * 1024 * 1024
_MAX_DOCUMENT_TEXT_BYTES: int = 1_000_000
>>>>>>> REPLACE
<<<<<<< SEARCH
    data: StrictStr
=======
    data: StrictStr = ""
    file: StrictStr = ""  # instead of data: the id of a kept original
>>>>>>> REPLACE
<<<<<<< SEARCH
        return attachments_mod.extract_file(name, raw)
=======
        record = attachments_mod.extract_file(name, raw)
        if int(record["size"]) > kept_files.APART:
            record["file"] = kept_files.keep(base64.b64decode(str(record.pop("data"))))
        return record
>>>>>>> REPLACE
<<<<<<< SEARCH
                detail=f"attachment exceeds maximum size of {_MAX_ATTACHMENT_BYTES} bytes",
=======
                detail="attachment exceeds the 25 MiB limit",
>>>>>>> REPLACE
<<<<<<< SEARCH
    return result
=======
    return result



@router.get("/api/v1/files/{file_id}")
def get_kept_file(file_id: str) -> Response:
    """The original of a larger attachment."""
    path = kept_files.find(file_id)
    if path is None:
        raise HTTPException(status_code=404, detail="file not found")
    raw = path.read_bytes()
    return Response(raw, media_type=kept_files.media_type(raw), headers={"X-Content-Type-Options": "nosniff"})
>>>>>>> REPLACE
```

### T13 — src/static/context-use.js (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/static/context-use.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
  function refresh() {
=======
  function refresh() {
    if (window.FileRoom) window.FileRoom.show();   // the room depends on the model
>>>>>>> REPLACE
<<<<<<< SEARCH
  return { refresh: refresh, loadSizes: loadSizes };
=======
  function sizeOf(id) { return sizes[id]; }

  return { refresh: refresh, loadSizes: loadSizes, sizeOf: sizeOf };
>>>>>>> REPLACE
```

### T14 — src/static/file-room.css (new)

Create src/static/file-room.css with exactly this content. Write nothing else.

```css
/* How much room the waiting files take, in the column of the message box. */
.file-room { display: flex; align-items: center; gap: 0.6em; box-sizing: border-box; max-width: calc(100% - 3rem); margin: 0.3rem max(1.5rem, calc((100% - 52rem) / 2)); color: var(--muted-text); font-size: 0.8em; }
.file-room[hidden] { display: none; }
.file-room-track { flex: none; width: 6rem; height: 0.4em; overflow: hidden; border: 1px solid var(--input-border); border-radius: 1em; background: var(--panel); }
.file-room-track > span { display: block; height: 100%; background: var(--accent); }
.file-room.full { color: var(--text); font-weight: 600; }
.file-room.full .file-room-track { border-color: var(--danger, #d33); }
.file-room.full .file-room-track > span { background: var(--danger, #d33); }
```

### T15 — src/static/file-room.js (new)

Create src/static/file-room.js with exactly this content. Write nothing else.

```javascript
// How much of the model's memory the open chat's files take: at most half.
// Tokens are estimated: figures cost one each.
window.FileRoom = (function () {
  const TC = window.TC;
  const UNKNOWN = 32768;      // for a model that does not say
  const MOST_BYTES = 1000000; // the most text the server takes
  const line = document.getElementById('file-room');
  const bar = document.getElementById('file-room-bar');
  const words = document.getElementById('file-room-text');
  const modelSelect = document.getElementById('model-select');
  let pending = [];           // text files waiting to be sent
  const counted = new Map();  // text -> { tokens, bytes }

  function count(text) {
    let c = counted.get(text);
    if (!c) {
      const spaces = (text.match(/ /g) || []).length;
      const letters = (text.match(/\p{Script=Latin}/gu) || []).length;
      c = { tokens: letters / 4 + (text.length - letters - spaces), bytes: new TextEncoder().encode(text).length };
      counted.set(text, c);
    }
    return c;
  }

  // 1 means full. docs: [{ name, text }]
  function share(docs) {
    let tokens = 0;
    let bytes = 0;
    docs.forEach(function (d) { const c = count(d.text); tokens += c.tokens; bytes += c.bytes; });
    const memory = window.ContextUse.sizeOf(modelSelect.value) || UNKNOWN;
    return Math.max(tokens / (memory / 2), bytes / MOST_BYTES);
  }

  function percent(s) {
    return s > 0 && s < 0.01 ? 'under 1%' : (s > 1 ? Math.ceil(s * 100) : Math.floor(s * 100)) + '%';
  }

  function tooMuch(s) {
    return 'The files need ' + percent(s) + ' of this chat\u2019s room for files. Remove one, start a new chat, or connect their folder instead.';
  }

  // Shown while text files wait. Without a list: the same, for the model now picked.
  function show(waiting) {
    if (waiting) pending = waiting.filter(function (f) { return !f.kind; });
    line.hidden = !pending.length;
    if (line.hidden) return;
    const t = TC.threads.find(function (x) { return x.id === TC.activeThreadId; });
    const s = share(window.Attachments.documentsFor(t ? t.messages : [], pending));
    line.classList.toggle('full', s > 1);
    bar.style.width = Math.min(100, s * 100) + '%';
    words.textContent = s > 1 ? tooMuch(s) : 'Files use ' + percent(s) + ' of this chat\u2019s room for files';
  }

  return { share: share, tooMuch: tooMuch, show: show };
})();
```

### T16 — src/static/paste.js (new)

Create src/static/paste.js with exactly this content. Write nothing else.

```javascript
// Pasting into the message box: copied pictures and files are attached. Copied
// text stays text, also when the program it came from (Word, Excel) put a
// picture of it on the clipboard as well.
document.getElementById('chat-form').addEventListener('paste', function (event) {
  const files = Array.from(event.clipboardData.files);
  const text = event.clipboardData.getData('text/plain').trim();
  if (!files.length || (text && !files.some(function (f) { return text.includes(f.name); }))) return;
  event.preventDefault();
  window.Attachments.add(files.map(function (f) {
    if (!/^image\.\w+$/.test(f.name)) return f;   // a screenshot has no name of its own
    const time = new Date().toTimeString().slice(0, 8).replace(/:/g, '.');
    return new File([f], 'Pasted ' + time + f.name.slice(5), { type: f.type });
  }));
});
```

### T17 — src/static/index.html (replaces)

Reply with exactly these 4 SEARCH/REPLACE blocks for src/static/index.html, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
  <link rel="stylesheet" href="/static/folder.css">
=======
  <link rel="stylesheet" href="/static/folder.css">
  <link rel="stylesheet" href="/static/file-room.css">
>>>>>>> REPLACE
<<<<<<< SEARCH
      <div id="attachment-error" role="alert" data-testid="attachment-error"></div>
=======
      <div class="file-room" id="file-room" data-testid="file-room" hidden><span class="file-room-track" aria-hidden="true"><span id="file-room-bar"></span></span><span id="file-room-text"></span></div>
      <div id="attachment-error" role="alert" data-testid="attachment-error"></div>
>>>>>>> REPLACE
<<<<<<< SEARCH
        <input type="file" id="attachment-input" data-testid="attachment-input" multiple accept=".txt,.md,.csv,.pdf,.docx,.xlsx,.py,.js,.ts,.c,.h,.cpp,.java,.swift,.json,.html,.css,.rs,.go,.png,.jpg,.jpeg,.webp" hidden>
=======
        <input type="file" id="attachment-input" data-testid="attachment-input" multiple accept=".txt,.md,.csv,.pdf,.docx,.xlsx,.py,.js,.ts,.c,.h,.cpp,.java,.swift,.json,.html,.css,.rs,.go,.png,.jpg,.jpeg,.webp,.heic,.heif,.log,.xml,.yaml,.yml,.toml,.ini,.tsv,.jsonl,.sql,.sh,.jsx,.tsx,.php,.rb,.kt,.srt,.tex,text/*" hidden>
>>>>>>> REPLACE
<<<<<<< SEARCH
  <script src="/static/chrome.js"></script>
=======
  <script src="/static/file-room.js"></script>
  <script src="/static/paste.js"></script>
  <script src="/static/chrome.js"></script>
>>>>>>> REPLACE
```

### T1 — src/static/app.js (replaces)

Reply with exactly these 4 SEARCH/REPLACE blocks for src/static/app.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
      const MAX_DOC_BYTES = 24000;
      const MAX_MESSAGE_CHARS = 32000;   // the most the server takes (D-166)
=======
      const MAX_MESSAGE_CHARS = 32000;   // the most the server takes (D-166)
>>>>>>> REPLACE
<<<<<<< SEARCH
      const MAX_ATTACHMENTS = 4;
=======
      const MAX_ATTACHMENTS = 10;
>>>>>>> REPLACE
<<<<<<< SEARCH
      }

      function aggregateDocBytes(docs) {
        const enc = new TextEncoder();
        let total = 0;
        for (let i = 0; i < docs.length; i++) total += enc.encode(docs[i].text).length;
        return total;
      }
=======
      }
>>>>>>> REPLACE
<<<<<<< SEARCH
        if (aggregateDocBytes(attachmentDocs) > MAX_DOC_BYTES) {
          if (isEdit || again) composerError('Use a smaller file or start a new conversation');
          else appendBubble('Use a smaller file or start a new conversation', 'error');
=======
        const room = window.FileRoom.share(attachmentDocs);
        if (room > 1) {
          composerError(window.FileRoom.tooMuch(room));
>>>>>>> REPLACE
```

### T18 — src/static/attachments.js (replaces)

Reply with exactly these 9 SEARCH/REPLACE blocks for src/static/attachments.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
const MAX_SIZE = 5 * 1024 * 1024;
const MAX_PER_MESSAGE = 4;
=======
const MAX_SIZE = 25 * 1024 * 1024;
const MAX_PER_MESSAGE = 10;
>>>>>>> REPLACE
<<<<<<< SEARCH
    if (!file.data) {
=======
    if (!file.data && !file.file) {
>>>>>>> REPLACE
<<<<<<< SEARCH
const INLINE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'application/pdf']);
const VIEWABLE_TEXT = /\.(txt|md|csv|py|js|ts|c|h|cpp|java|swift|json|html|css|rs|go)$/i;
=======
const INLINE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'application/pdf']);
>>>>>>> REPLACE
<<<<<<< SEARCH
function pictureUrl(file) {
=======
// Larger originals are kept by the server and named by id.
function pictureUrl(file) {
    if (file.file) return `/api/v1/files/${file.file}`;
>>>>>>> REPLACE
<<<<<<< SEARCH
    if (VIEWABLE_TEXT.test(file.name)) return 'text/plain;charset=utf-8';
    return 'application/octet-stream';
=======
    return /\.(docx|xlsx)$/i.test(file.name) ? 'application/octet-stream' : 'text/plain;charset=utf-8';
>>>>>>> REPLACE
<<<<<<< SEARCH
async function bytesOf(file) {
=======
async function bytesOf(file) {
    if (file.file) return (await fetch(pictureUrl(file))).arrayBuffer();
>>>>>>> REPLACE
<<<<<<< SEARCH
    return all.filter((a) => a.kind).map((a) => ({ name: a.name, media_type: a.media_type, data: a.data }));
=======
    return all.filter((a) => a.kind).map((a) => ({
        name: a.name, media_type: a.media_type, ...(a.file ? { file: a.file } : { data: a.data }),
    }));
>>>>>>> REPLACE
<<<<<<< SEARCH
    if (!list) return;
=======
    if (!list) return;
    window.FileRoom.show(tray.records);
>>>>>>> REPLACE
<<<<<<< SEARCH
window.Attachments = { read, reset, restore, label, documentsFor, imagesFor, error, errorBusy, sync, drop, move, waiting };
=======
window.Attachments = { add: handleFiles, read, reset, restore, label, documentsFor, imagesFor, error, errorBusy, sync, drop, move, waiting };
>>>>>>> REPLACE
```
