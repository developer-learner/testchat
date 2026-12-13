# ERD-DELTA v138 — Conversation attachments (readable upload errors, remove-button test id; T1/T2/T5 confirmations)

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

The repair this task needs is already present in src/services/attachments.py: the def line of _extract_text_bytes reads raw: bytes, extract_file calls _extract_text_bytes(raw, ext), and there is no typing import. Verify those three facts in the file content you are given. If all three hold, reply with exactly the single line === NO CHANGES === and nothing else. Only if one does not hold, emit the one single-line SEARCH/REPLACE block that makes it hold.

### T2 — src/api/threads.py (edit)

The edits this task needs are already present in src/api/threads.py: it imports Attachment from src.services.attachments, defines a module-level validate_attachments(role, attachments), and class HistoryEntry has an attachments field plus a model_validator named _check_attachments that calls validate_attachments. Verify those facts in the file content you are given. If they hold, reply with exactly the single line === NO CHANGES === and nothing else.

### T3 — src/api/chat.py (edit)

The extract_attachment route currently turns every extraction failure into the generic detail "failed to extract attachment", which hides the readable reason (for example the message starting "Unsupported") that extract_file raises as ValueError. Make exactly one edit, as one SEARCH/REPLACE block whose SEARCH text is the single line quoted. Change nothing else.

Replace the line (eight leading spaces)
        result = await _bounded_extract()
with these three lines
        result = await _bounded_extract()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

The new except ValueError clause sits at four-space indentation, directly before the existing except Exception clause, which stays as the fallback. If the file already contains except ValueError as exc: followed by that raise inside extract_attachment, reply with exactly === NO CHANGES === instead.

### T4 — src/static/attachments.js (replaces)

The preview chip's remove button lacks its test id. Make exactly one edit, as one SEARCH/REPLACE block whose SEARCH text is the single line quoted. Change nothing else.

Replace the line (eight leading spaces)
        removeBtn.className = 'attachment-remove';
with these two lines
        removeBtn.className = 'attachment-remove';
        removeBtn.setAttribute('data-testid', 'attachment-remove');

If the file already contains removeBtn.setAttribute('data-testid', 'attachment-remove');, reply with exactly === NO CHANGES === instead.

### T5 — src/static/index.html (edit)

src/static/index.html already satisfies this task: it has the type=button attach-btn with aria-label Attach files, the hidden multiple attachment-input with the allowed extensions, #attachment-list with aria-live=polite, the attachment-error alert, and loads /static/attachments.js as a module. The earlier failures of this task's tests came from src/api/chat.py and src/static/attachments.js, which tasks T3 and T4 now fix. Verify those elements in the file content you are given. If they are present, reply with exactly the single line === NO CHANGES === and nothing else.
