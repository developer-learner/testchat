# ERD-DELTA v146 — Conversation attachments M3 (.xlsx) and pre-hydration model-picker lock

Excel workbooks (`.xlsx` only; legacy `.xls` refused) become document attachments. `src/services/xlsx.py` validates the ZIP archive (rejecting OLE2/encrypted containers, encrypted zip members, path traversal, >512 entries, or >24 MiB expanded size) and extracts each non-empty worksheet as `Sheet: <title>` followed by tab-separated cell rows (using cached cell values or formula strings) up to 24000 UTF-8 bytes. `src/services/attachments.py` dispatches `.xlsx` to `xlsx.extract_xlsx`. Also fixes the backlog P3 race where picking a model before `GET /api/v1/threads` hydrates silently loses the pick: `model-select` starts `disabled` in `index.html`, stays disabled across hydration retries (`history unavailable — retrying`), and enables only once the open thread is restored or created. New dependencies: `et-xmlfile==2.0.0`, `openpyxl==3.1.5`, `types-openpyxl==3.1.5.20261204`.

## Changed acceptance criteria

- AC-258: WHEN an unencrypted `.xlsx` workbook is supplied, Testchat SHALL extract each non-empty worksheet's name and cell text in sheet and row order (using cached values or formula text) while keeping the filename, byte length and original bytes as a document record.
- AC-259: IF an `.xlsx` workbook is blank, malformed, encrypted, suspicious in archive path or expanded size, or produces more than 24000 UTF-8 bytes of text, or if a legacy `.xls` file is supplied, Testchat SHALL refuse it with a readable explanation and leave the draft usable.
- AC-260: WHEN choosing files, the picker SHALL offer `.xlsx` alongside existing documents and images, and pending `.xlsx` files SHALL appear as document chips without image thumbnails.
- AC-261: WHEN a user sends a question with an `.xlsx` attachment, Testchat SHALL save the workbook with that user message and send its extracted worksheet text as a document on the initial turn, across follow-ups and reloads, and together with web search when armed.
- AC-262: WHILE initial conversation history (`GET /api/v1/threads`) has not yet loaded, including while `history unavailable — retrying` is shown, Testchat SHALL keep `model-select` disabled, and WHEN initial history loads it SHALL enable `model-select` after restoring or creating the open conversation.

## Superseded acceptance criteria

- AC-133: superseded by AC-262 for the pre-hydration startup window only. Before initial `GET /api/v1/threads` completes (or while it retries on failure), `model-select` is disabled so a choice cannot be made with no active conversation; once initial hydration completes, `model-select` remains enabled across all conversations and UI states (`tests/test_ui.py::test_selector_stays_enabled_across_all_ui_states` stays unchanged).

## Changed files

- `src/services/xlsx.py` — NEW
- `src/services/attachments.py` — EDIT
- `src/static/index.html` — EDIT
- `src/static/app.js` — EDIT

## Test-to-file mapping

* `tests/test_attachment_xlsx.py::test_xlsx_sheets_and_cells` -> `src/services/attachments.py`
* `tests/test_attachment_xlsx.py::test_xlsx_upload_and_rejections` -> `src/services/attachments.py`
* `tests/test_attachment_xlsx.py::test_xlsx_chat_with_web_search` -> `src/services/attachments.py`
* `tests/test_ui_attachment_xlsx.py::test_xlsx_picker_preview_send_and_followup` -> `src/static/app.js`
* `tests/test_ui_attachment_xlsx.py::test_model_picker_disabled_until_history_loads` -> `src/static/app.js`

## Task DAG

Task order: T4 (src/services/xlsx.py) -> T5 (src/services/attachments.py) -> T6 (src/static/index.html) -> T2 (src/static/app.js)

`src/services/attachments.py` depends on `src/services/xlsx.py`
`src/static/index.html` depends on `src/services/attachments.py`
`src/static/app.js` depends on `src/static/index.html`

## Coder briefs (verbatim)

### T4 — src/services/xlsx.py (new)

Create src/services/xlsx.py with exactly this content. Write nothing else.

```python
"""Attachment XLSX workbook extraction (M3)."""

import io
import re
import zipfile

from openpyxl import load_workbook

MAX_TEXT_BYTES = 24_000
MAX_ENTRIES = 512
MAX_EXPANDED = 24 * 1024 * 1024
OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_RISKY = re.compile(r"(^[/\\]|(^|/)\.\.(/|$)|\.\.)")


def _check_zip(raw: bytes) -> None:
    if raw[:8] == OLE2_MAGIC:
        raise ValueError("Encrypted or binary Excel files are not supported")
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw), "r")
    except Exception as exc:
        raise ValueError(f"Malformed XLSX: {exc}") from exc
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ValueError("XLSX has too many entries")
        if sum(i.file_size for i in infos) > MAX_EXPANDED:
            raise ValueError("XLSX expanded size exceeds 24 MiB")
        for i in infos:
            if i.flag_bits & 0x1:
                raise ValueError("Encrypted XLSX is not supported")
            if _RISKY.search(i.filename) or ".." in i.filename.replace("\\", "/").split("/"):
                raise ValueError(f"Suspicious path: '{i.filename}'")


def extract_xlsx(raw: bytes) -> str:
    _check_zip(raw)
    try:
        wb_v = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        wb_f = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
    except Exception as exc:
        raise ValueError(f"Malformed XLSX file: {exc}") from exc
    blocks: list[str] = []
    used = 0
    try:
        for name in wb_v.sheetnames:
            rows: list[str] = []
            for rv, rf in zip(wb_v[name].iter_rows(values_only=True), wb_f[name].iter_rows(values_only=True)):
                vals = ["" if (v if v is not None else f) is None else str(v if v is not None else f) for v, f in zip(rv, rf)]
                while vals and vals[-1] == "":
                    vals.pop()
                if vals:
                    rows.append("\t".join(vals))
            if rows:
                chunk = "\n".join([f"Sheet: {name}", *rows])
                used += len(chunk.encode()) + (1 if blocks else 0)
                if used > MAX_TEXT_BYTES:
                    raise ValueError(f"Extracted XLSX text exceeds {MAX_TEXT_BYTES} bytes")
                blocks.append(chunk)
    finally:
        wb_v.close()
        wb_f.close()
    return "\n".join(blocks)
```

### T5 — src/services/attachments.py (edit)

Reply with exactly these 3 SEARCH/REPLACE blocks for src/services/attachments.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from src.services import vision
=======
from src.services import vision, xlsx
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
    elif ext == ".docx":
        text_content = _extract_docx(raw)
    elif ext in vision.IMAGE_EXTENSIONS:
=======
    elif ext == ".docx":
        text_content = _extract_docx(raw)
    elif ext == ".xlsx":
        text_content = xlsx.extract_xlsx(raw)
    elif ext in vision.IMAGE_EXTENSIONS:
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
            f"Supported extensions: {', '.join(sorted(_TEXT_EXTENSIONS | {'.pdf', '.docx'} | set(vision.IMAGE_EXTENSIONS)))}"
=======
            f"Supported extensions: {', '.join(sorted(_TEXT_EXTENSIONS | {'.pdf', '.docx', '.xlsx'} | set(vision.IMAGE_EXTENSIONS)))}"
>>>>>>> REPLACE
```

### T6 — src/static/index.html (edit)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/static/index.html, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
          <select id="model-select" data-testid="model-select"><option value="">Loading models...</option></select>
=======
          <select id="model-select" data-testid="model-select" disabled><option value="">Loading models...</option></select>
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        <input type="file" id="attachment-input" data-testid="attachment-input" multiple accept=".txt,.md,.csv,.pdf,.docx,.py,.js,.ts,.c,.h,.cpp,.java,.swift,.json,.html,.css,.rs,.go,.png,.jpg,.jpeg,.webp" hidden>
=======
        <input type="file" id="attachment-input" data-testid="attachment-input" multiple accept=".txt,.md,.csv,.pdf,.docx,.xlsx,.py,.js,.ts,.c,.h,.cpp,.java,.swift,.json,.html,.css,.rs,.go,.png,.jpg,.jpeg,.webp" hidden>
>>>>>>> REPLACE
```

### T2 — src/static/app.js (replaces)

Reply with exactly these 3 SEARCH/REPLACE blocks for src/static/app.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
        if (!TC.streaming) {
          sendBtn.disabled = !currentLoaded;
        }
=======
        if (!TC.streaming) {
          sendBtn.disabled = modelSelect.disabled || !currentLoaded;
        }
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        var historyStatus = document.querySelector('[data-testid="history-status"]');
        if (historyStatus) historyStatus.textContent = 'history unavailable — retrying';

        fetch('/api/v1/threads')
=======
        var historyStatus = document.querySelector('[data-testid="history-status"]');
        if (historyStatus) historyStatus.textContent = 'history unavailable — retrying';
        modelSelect.disabled = true;

        fetch('/api/v1/threads')
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
              Threads.renderThreadMessages(newest);
              Threads.restoreThreadModelState(newest);
              Threads.renderSidebar();
=======
              Threads.renderThreadMessages(newest);
              Threads.restoreThreadModelState(newest);
              modelSelect.disabled = false;
              Threads.renderSidebar();
>>>>>>> REPLACE
```
