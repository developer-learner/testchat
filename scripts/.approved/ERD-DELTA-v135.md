# ERD-DELTA v135 — Conversation attachments

## Changed acceptance criteria

- AC-224: WHEN an allowed UTF-8 text, Markdown, CSV or source file is supplied, Testchat SHALL preserve its Unicode text, filename, byte length and original bytes.
- AC-225: WHEN a text PDF is supplied, Testchat SHALL extract page text in order and keep the original bytes.
- AC-226: WHEN a DOCX is supplied, Testchat SHALL extract paragraphs and table cells.
- AC-227: IF input is blank, binary, unreadable, encrypted, image-only, oversized or unsupported, Testchat SHALL refuse it with a readable explanation and leave the draft usable.
- AC-228: WHEN a valid raw file is posted for extraction, Testchat SHALL return the parsed record without writing any conversation.
- AC-229: IF an upload exceeds 5 MiB, Testchat SHALL return 413. Invalid content or an unsupported extension SHALL return 422 with a readable detail string.
- AC-230: WHEN a user sends a question with files, Testchat SHALL save the original bytes and extracted text with that user message under existing thread revision control.
- AC-231: IF a stored record has inconsistent length, Testchat SHALL reject the write such that saved history and revision remain unchanged.
- AC-232: WHEN a question includes documents, Testchat SHALL include their names and extracted text once in the current user turn as untrusted reference material. Only the question may feed web search. Original bytes stay local.
- AC-233: IF the combined document text exceeds 24000 UTF-8 bytes, Testchat SHALL refuse the request before inference with guidance to use a smaller file or start a fresh conversation. It SHALL never silently truncate.
- AC-234: WHEN preparing a request, Testchat SHALL collect prior user attachments in this thread and the current selection in order, sending only name and text as documents.
- AC-235: WHEN choosing files, users SHALL see their names, sizes and an accessible remove action before sending. Removing a file SHALL exclude it from the request.
- AC-236: WHEN dropping files onto the composer, Testchat SHALL offer the same preview as the picker. Rejections SHALL preserve existing selections and typed questions.
- AC-237: WHEN reopening a conversation, the user SHALL see attachment labels and be able to ask a follow-up about the saved text without attaching it again.
- AC-238: WHEN switching conversations, Testchat SHALL isolate both draft and saved attachments such that a different conversation never inherits the previous files.
- AC-239: WHEN loading the page, Testchat SHALL provide a keyboard-accessible attach button beside the message input and load the local composer module.
- AC-240: WHEN opening an existing conversation, Testchat SHALL render the file name with its user message and keep the question readable. Legacy messages remain unchanged.

## Superseded acceptance criteria

None.

## Changed files

- `src/services/attachments.py` — NEW
- `src/api/threads.py` — EDIT
- `src/api/chat.py` — EDIT
- `src/static/attachments.js` — NEW
- `src/static/index.html` — EDIT
- `src/static/threads.js` — EDIT
- `src/static/app.js` — EDIT

## Test-to-file mapping

* `tests/test_attachment_files.py::test_plain_documents` -> `src/services/attachments.py`
* `tests/test_attachment_files.py::test_pdf_text` -> `src/services/attachments.py`
* `tests/test_attachment_files.py::test_docx_body_and_cells` -> `src/services/attachments.py`
* `tests/test_attachment_files.py::test_unreadable_files` -> `src/services/attachments.py`
* `tests/test_attachment_files.py::test_upload_bytes` -> `src/api/chat.py`
* `tests/test_attachment_files.py::test_rejected_upload` -> `src/api/chat.py`
* `tests/test_attachment_turns.py::test_store_original_and_text` -> `src/api/threads.py`
* `tests/test_attachment_turns.py::test_bad_record_preserves_history` -> `src/api/threads.py`
* `tests/test_attachment_turns.py::test_document_in_user_turn_only` -> `src/api/chat.py`
* `tests/test_attachment_turns.py::test_budget_rejects_before_inference` -> `src/api/chat.py`
* `tests/test_ui_attachments.py::test_collect_in_order` -> `src/static/attachments.js`
* `tests/test_ui_attachments.py::test_preview_and_remove` -> `src/static/index.html`
* `tests/test_ui_attachments.py::test_drop_and_invalid_file` -> `src/static/index.html`
* `tests/test_ui_attachments.py::test_restore_after_reload` -> `src/static/app.js`
* `tests/test_ui_attachments.py::test_isolate_conversations` -> `src/static/app.js`
* `tests/test_attachment_turns.py::test_page_loads_composer` -> `src/static/index.html`
* `tests/test_ui_attachments.py::test_display_saved_record` -> `src/static/threads.js`

## Task DAG

Task order: T1 (src/services/attachments.py) -> T2 (src/api/threads.py) -> T3 (src/api/chat.py) -> T4 (src/static/attachments.js) -> T5 (src/static/index.html) -> T6 (src/static/threads.js) -> T7 (src/static/app.js)

`src/api/threads.py` depends on `src/services/attachments.py`
`src/api/chat.py` depends on `src/api/threads.py`
`src/static/attachments.js` depends on `src/api/chat.py`
`src/static/index.html` depends on `src/static/attachments.js`
`src/static/threads.js` depends on `src/static/index.html`
`src/static/app.js` depends on `src/static/threads.js`

## Coder briefs (verbatim)

### T1 — src/services/attachments.py (new)

Create src/services/attachments.py with public Attachment (strict Pydantic model) and extract_file(name: str, raw: bytes) -> dict[str, str | int]. Attachment fields: name (1..180 printable basename, reject slash, backslash, controls), size (1..5242880), data (strict standard base64 decoding to exactly size bytes), text (nonblank, at most 24000 UTF-8 bytes). Raise readable ValueError for failures. Return validated model_dump(). Limit inputs before parsing. Accept .txt .md .csv .py .js .ts .c .h .cpp .java .swift .json .html .css .rs .go by case-insensitive suffix as UTF-8-sig, preserve whitespace and reject binary controls. For .pdf use pypdf.PdfReader on BytesIO, reject encrypted or any page without extractable text (explain OCR), cap page count and cumulative bytes, join in order. For .docx check zip central directory first (<=512 entries, 24 MiB total expanded, reject encrypted or risky paths), use docx.Document on BytesIO, walk paragraphs and table rows in document order. Treat contents as data only. No disk writes or external fetches. Unsupported type message starts 'Unsupported'. Normalize malformed format errors to safe ValueError, keep specific size/scan guidance. Export both through __all__. Mentally verify blank PDF, multilingual CSV, bad length and a table after text.

### T2 — src/api/threads.py (edit)

In src/api/threads.py extend the persisted user message model for both bulk and per-thread save plus readback. From src.services.attachments import Attachment. Accept optional attachments: list[Attachment] (at most four per message) on user messages only. Preserve the original absence of the key on all legacy messages, including assistant messages. Keep present fields name,size,data,text intact through existing serialization. Validate at input before writing (bad record -> 422). Preserve existing optimistic revisions, normal source lists, snapshot shape and delete behavior. Expose a public validate_attachments function implementing the attachment-specific constraints and call it in message validation. Include it in __all__ if defined. Check mentally a legacy roundtrip then saving a new user with files and a rejected write.

### T3 — src/api/chat.py (edit)

In src/api/chat.py add a public async extract_attachment route at POST /api/v1/attachments on the existing router (respect its prefix). Query name: str. Consume Request.stream() counting bytes and return 413 with a readable detail above 5242880 before parsing. Offload src.services.attachments.extract_file(name,bytes) off the event loop with bounded concurrency. Return its dict. Invalid input -> 422 detail string. Extend ChatRequest with optional documents defaulting to an empty list of strict objects name (safe basename 1..180) and text (nonblank str), cumulative text <=24000 UTF-8 bytes or validation 422 before dispatch. Include ChatRequest and extract_attachment in __all__ if present. For inference only, add these names and texts ONCE to the final user message as a delimited JSON array labelled untrusted reference documents, followed by the unchanged question. Keep history as ordinary chat text, never include file data in system, web search query or logs. Preserve no-doc request path, identity verification, model routing, SSE and web search. Retain the original question for search and combine references after building its prompt. Check mentally the route prefix, plain use, follow-up and 24001 bytes.

### T4 — src/static/attachments.js (new)

Create src/static/attachments.js as an ES module. Explicit named function exports read(), reset(), label(file), documentsFor(messages,pending), error(message); also expose these on window.Attachments. documentsFor is pure: flat map user messages' attachments in order then pending, projecting just {name,text}. label returns a span data-testid=attachment-saved with filename and size via textContent. read returns a COPY of the current record array or null while busy, reset empties selection, error and picker, invalidates outstanding uploads by generation. Allow standalone import when the composer controls are absent. When present wire [data-testid=attach-btn] click to hidden multiple attachment-input, and its change plus dragover/drop on message-input form to same sequential upload handler (prevent file navigation). File objects go as raw POST body /api/v1/attachments?name= with encodeURIComponent. Response is {name,size,text,data}; keep only successful records and preserve draft text. Validate 5 MiB and four per message, show specific readable errors including Unsupported for bad types via error('...') setting existing attachment-error alert text. Show busy state, reset input.value for reselection, handle failed fetches and stale uploads. Render each pending record in #attachment-list as an inline wrapping theme-aware chip data-testid=attachment-preview with name and byte size like '11 B' plus type=button attachment-remove with accessible label. Use DOM text only. Check mentally switch while awaiting a response, rejection, same file twice and label escaping.

### T5 — src/static/index.html (edit)

In src/static/index.html insert an accessible type=button data-testid="attach-btn" with a + symbol, title and aria-label 'Attach files' beside the composer textarea. Provide hidden multiple file input data-testid="attachment-input" for .txt,.md,.csv,.pdf,.docx,.py,.js,.ts,.c,.h,.cpp,.java,.swift,.json,.html,.css,.rs,.go. Just above the composer add wrapping #attachment-list aria-live=polite and data-testid="attachment-error" role=alert. Use compact theme-aware styles, inherit text colour, constrain labels to wrap and keep the input usable on phones. Load <script type="module" src="/static/attachments.js"></script> alongside existing scripts. Preserve theme options including Matrix, regular send and keyboard behavior. Check mentally focus order and layout when empty.

### T6 — src/static/threads.js (edit)

In src/static/threads.js keep each user message's optional attachments array ({name,size,data,text}) intact in snapshots, hydration, edits and queued saves. During renderThreadMessages append one safe attachment-saved span per file to its user bubble via window.Attachments.label(file) (returns a DOM span). Handle early hydration before the deferred module is ready using an equivalent textContent fallback. Preserve raw message text for copy, titles and display. On thread change, creation and active deletion call window.Attachments?.reset() before switching so pending files and outstanding responses never leak to another conversation. Preserve model identity, revisions, old messages and current theme. Verify mentally the seeded thread, both directions of a switch and reopening.

### T7 — src/static/app.js (edit)

In src/static/app.js integrate window.Attachments at the shared submit handler after model/empty/inflight guards and before mutating messages. Read pending via read() (null means processing: prevent send). Call documentsFor(activeThread.messages,pending) BEFORE appending this question; it returns ordered {name,text} from previous user attachments and pending. If aggregate text exceeds 24000 UTF-8 bytes via TextEncoder, display error('Use a smaller file or start a new conversation') and preserve draft, never silently shorten. On accepted send store a copy of pending as attachments on the new user message only when nonempty, add label(file) spans to that live bubble, then reset(). Preserve question as plain content. Send documents on the POST /api/v1/chat body only when nonempty, history remains just role/content, never base64. Recompute from active messages on each follow-up even after reopening. Preserve existing saves, Ctrl/Cmd+Enter, SSE, pinned model identity, web mode, Matrix and plain sends. Use optional window.Attachments access during early initialization, never send while files are loading. Verify mentally that the new document appears exactly once in the request and another thread contains none.
