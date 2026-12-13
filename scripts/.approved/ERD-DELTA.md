# ERD-DELTA v139 — Conversation attachments (keep attachment bytes for saving; follow-ups reuse saved documents; T1–T3/T5/T6 confirmations)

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

### T1 — src/services/attachments.py (replaces)

This task is already complete in src/services/attachments.py: the def line of _extract_text_bytes reads raw: bytes, extract_file calls _extract_text_bytes(raw, ext), and there is no typing import. Verify these facts in the file content you are given. If they hold, reply with exactly the single line === NO CHANGES === and nothing else.

### T2 — src/api/threads.py (edit)

This task is already complete in src/api/threads.py: it imports Attachment from src.services.attachments, defines a module-level validate_attachments(role, attachments), and class HistoryEntry has an attachments field plus a model_validator named _check_attachments that calls validate_attachments. Verify these facts in the file content you are given. If they hold, reply with exactly the single line === NO CHANGES === and nothing else.

### T3 — src/api/chat.py (edit)

This task is already complete in src/api/chat.py: the extract_attachment route has an except ValueError as exc: clause that raises HTTPException(status_code=422, detail=str(exc)) from exc, before its except Exception fallback. Verify these facts in the file content you are given. If they hold, reply with exactly the single line === NO CHANGES === and nothing else.

### T4 — src/static/attachments.js (replaces)

The upload handler keeps only name, size and text from the server's response and drops data (the original bytes as base64). Saved user messages then fail server validation with 422 because every saved attachment requires data. Make exactly one edit, as one SEARCH/REPLACE block whose SEARCH text is the single line quoted. Change nothing else.

Replace the line (four leading spaces)
    return { name: data.name, size: data.size, text: data.text };
with
    return { name: data.name, size: data.size, text: data.text, data: data.data };

If that return already includes data: data.data, reply with exactly === NO CHANGES === instead. Leave the remove button's data-testid attachment-remove line as it is.

### T5 — src/static/index.html (edit)

This task is already complete in src/static/index.html: it has the type=button attach-btn with aria-label Attach files, the hidden multiple attachment-input with the allowed extensions, #attachment-list with aria-live=polite, the attachment-error alert, and loads /static/attachments.js as a module. Verify these facts in the file content you are given. If they hold, reply with exactly the single line === NO CHANGES === and nothing else.

### T6 — src/static/threads.js (edit)

This task is already complete in src/static/threads.js: renderThreadMessages appends window.Attachments.label(file) spans for each attachment on user messages, and thread switch, creation and active deletion call window.Attachments.reset(). Verify these facts in the file content you are given. If they hold, reply with exactly the single line === NO CHANGES === and nothing else.

### T7 — src/static/app.js (edit)

collectAttachmentDocs passes documentsFor an array of attachment arrays instead of the thread's messages, so documentsFor sees no user messages and every follow-up question loses the earlier documents. documentsFor(messages, pending) already filters user messages with attachments itself. Make exactly one edit, as one SEARCH/REPLACE block whose SEARCH text is the single line quoted. Change nothing else; the now-unused local variable past may stay.

Replace the line (eight leading spaces)
        return window.Attachments.documentsFor(past, pending || []);
with
        return window.Attachments.documentsFor(thread.messages, pending || []);

If the file already passes thread.messages there, reply with exactly === NO CHANGES === instead.
