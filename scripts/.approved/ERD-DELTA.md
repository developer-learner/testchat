# ERD-DELTA v141 — Conversation attachments: integration and polish fixes (v140 restated; acceptance signals for the two carried files)

Corrective milestone after independent review of v139. Documents were dropped from the prompt when web search succeeded; the extraction concurrency limit was per request; live and saved labels differed, ran together, and a stale attachment error survived a send. Adds the D-247 host check `browser`.

## Changed acceptance criteria

- AC-241: WHEN a question includes documents and web search succeeds, Testchat SHALL send the web results, the document names and texts once, and the question together in the current user turn, such that the inference request contains each document text exactly once and the search query is the question alone.
- AC-242: WHILE attachment uploads are processed, Testchat SHALL run at most four extractions at once across all requests, such that a burst of uploads never exceeds four concurrent extractions.
- AC-243: WHEN a question with files is sent, Testchat SHALL show each file's label on the new user message in the same text as after reopening the conversation.
- AC-244: WHEN a user message shows several attachment labels, Testchat SHALL render them visually separate such that adjacent labels never touch.
- AC-245: WHEN a message is sent, Testchat SHALL clear any earlier attachment error such that the alert is empty after the send.

## Superseded acceptance criteria

None.

## Changed files

- `src/api/chat.py` — EDIT
- `src/static/app.js` — EDIT
- `src/static/attachments.js` — EDIT

Acceptance-only carry (no_edit_files, unchanged, still gated by their tests and D-238 module contracts): `src/api/threads.py`, `src/services/attachments.py`.

## Test-to-file mapping

* `tests/test_attachment_integration.py::test_documents_survive_web_search` -> `src/api/chat.py`
* `tests/test_attachment_integration.py::test_extraction_runs_at_most_four_at_once` -> `src/api/chat.py`
* `tests/test_ui_attachment_polish.py::test_label_same_before_and_after_reload` -> `src/static/app.js`
* `tests/test_ui_attachment_polish.py::test_labels_are_visually_separate` -> `src/static/attachments.js`
* `tests/test_ui_attachment_polish.py::test_send_clears_attachment_error` -> `src/static/attachments.js`

## Task DAG

Task order: T1 (src/api/chat.py) -> T2 (src/static/app.js) -> T3 (src/static/attachments.js) -> T4 (src/api/threads.py) -> T5 (src/services/attachments.py)

`src/static/app.js` depends on `src/api/chat.py`
`src/static/attachments.js` depends on `src/static/app.js`
`src/api/threads.py` depends on `src/static/attachments.js`
`src/services/attachments.py` depends on `src/api/threads.py`

## Host checks

- `browser` — on the host, run Testchat against a running local model. Attach TXT, CSV, PDF and DOCX files (picker and drag-and-drop) and ask a question needing a fact from each: the reply uses them. With web search on, ask about an attached file: the reply still uses the file. Reload: labels persist, identical to before reload and visibly separated; a follow-up is answered without re-attaching. A new conversation inherits no files. An unsupported and an over-5 MiB file each show a readable error, the draft survives, and the next send clears the error. Themes including Matrix render; Vortex model selection works.

## Coder briefs (verbatim)

### T1 — src/api/chat.py (edit)

Make exactly these four edits to src/api/chat.py, each as its own SEARCH/REPLACE block using the SEARCH text quoted exactly. The blocks must not overlap. Change nothing else.

1. Replace the single line (sixteen leading spaces)
                prompt_message = websearch.build_prompt(request.message, sources)
with
                prompt_message = websearch.build_prompt(prompt_message, sources)
This keeps the documents block, which was built earlier from request.message, inside the web prompt. The search query stays request.message.

2. Replace these ten lines (blank line included; eight leading spaces on the first line)
        concurrency = int(os.environ.get("ATTACHMENT_CONCURRENCY", "4"))
        semaphore = asyncio.Semaphore(concurrency)

        async def _bounded_extract() -> dict[str, Any]:
            async with semaphore:
                return await asyncio.to_thread(
                    attachments_mod.extract_file, name, raw_bytes
                )

        result = await _bounded_extract()
with the single line
        result = await asyncio.to_thread(_limited_extract, name, raw_bytes)

3. Replace the single line
router = APIRouter()
with
router = APIRouter()

# One limit shared by every upload request (AC-242).
_EXTRACT_LIMIT = threading.BoundedSemaphore(
    int(os.environ.get("ATTACHMENT_CONCURRENCY", "4"))
)


def _limited_extract(name: str, raw: bytes) -> dict[str, str | int]:
    with _EXTRACT_LIMIT:
        return attachments_mod.extract_file(name, raw)

4. Replace the single line
import re
with
import re
import threading

### T2 — src/static/app.js (edit)

Make exactly these two edits to src/static/app.js, each as its own SEARCH/REPLACE block using the SEARCH text quoted exactly. The blocks must not overlap. Change nothing else.

1. Inside addAttachmentLabels, replace these five lines (ten leading spaces each)
          const span = document.createElement('span');
          span.className = 'attachment-label';
          span.setAttribute('data-testid', 'attachment-saved');
          span.textContent = '📎 ' + pending[i].name;
          bubble.appendChild(span);
with the single line
          bubble.appendChild(window.Attachments.label(pending[i]));

2. Replace the single line (eight leading spaces)
        if (hasAttachments && window.Attachments && typeof window.Attachments.reset === 'function') {
with
        if (window.Attachments && typeof window.Attachments.reset === 'function') {
so every accepted send resets the composer's attachment state.

### T3 — src/static/attachments.js (edit)

Make exactly these two edits to src/static/attachments.js, each as its own SEARCH/REPLACE block using the SEARCH text quoted exactly. The blocks must not overlap. Change nothing else.

1. Inside label, replace the single line (four leading spaces)
    span.dataset.testid = 'attachment-saved';
with
    span.dataset.testid = 'attachment-saved';
    span.style.display = 'inline-block';
    span.style.marginRight = '0.75em';

2. Inside reset, replace the single line (four leading spaces)
    records = [];
with
    records = [];
    error('');

### T4 — src/api/threads.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and its smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T5 — src/services/attachments.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and its smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.
