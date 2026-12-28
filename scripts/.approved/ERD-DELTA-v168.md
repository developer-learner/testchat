# ERD-DELTA v168 — Email files (.eml)

`src/services/html_text.py` provides a small stdlib `html_to_text(html: str) -> str` helper (stripping scripts, styles, iframes, and remote image URLs cleanly). `src/services/email_file.py` adds the shared stdlib `.eml` reader (`extract_eml(raw: bytes, limit: int = MAX_TEXT_BYTES) -> str`) using `html_text` for HTML-only emails, preferring `text/plain` once over `text/html` in `multipart/alternative`, decoding headers and legacy encodings, listing enclosed attachment filenames without opening payloads, and rejecting empty, damaged, misnamed, MIME-bomb, or oversized inputs. Both `src/services/attachments.py` and `src/services/folder_text.py` dispatch `.eml` to `email_file.extract_eml`, and `src/static/index.html` adds `.eml` to the file picker.

## Changed acceptance criteria

- AC-406: WHEN an `.eml` email is extracted, Testchat SHALL return its present `From`, `To`, `Cc`, `Date`, and `Subject` headers followed by its body text, decoding RFC 2047 headers and preserving accents, Indian scripts, and right-to-left text, such that the reader sees who sent the email, when, to whom, and what it says.
- AC-407: WHEN an `.eml` email carries both plain-text and HTML alternatives, Testchat SHALL extract the plain-text body once without duplicating the HTML; WHEN an `.eml` email is HTML-only, Testchat SHALL extract plain text while removing `<script>`, `<style>`, `<noscript>`, `<head>`, `<template>`, and `<iframe>` content and never fetching remote images or links; and Testchat SHALL decode legacy encodings and keep long quoted reply threads intact.
- AC-408: WHEN an `.eml` email carries enclosed attachments, Testchat SHALL list their filenames on an `Attachments:` line without opening or including their payloads, such that attachment names are visible while binary or large payloads stay out of the extracted text.
- AC-409: IF an `.eml` file is empty, damaged, contains null bytes, lacks standard email headers, has neither readable body text nor attachments, exceeds 512 MIME parts, or produces more UTF-8 text than the active limit (1 MB attached, 20 MB in a connected folder), Testchat SHALL reject it with a readable error message and never crash, such that the caller receives an error explaining the refusal.
- AC-410: WHEN an `.eml` file is attached through `/api/v1/attachments` or stored in a connected folder, Testchat SHALL extract it through the shared `src.services.email_file` reader so that attachment uploads, chat prompts (including with web search and remembered web pages), and connected-folder `list_files`, `search`, and `read_file` lookups all see the extracted headers and text, while existing file types and saved chats behave unchanged.
- AC-411: WHEN the user opens the attachment picker in Testchat, the file input SHALL include `.eml` in its `accept` list, attach and preview a valid `.eml` file, display an error message for a damaged `.eml` file, send the extracted email text in the chat, and keep the saved attachment label after reload.

## Superseded acceptance criteria

- None.

## Changed files

- `src/services/html_text.py` — NEW
- `src/services/email_file.py` — NEW
- `src/services/attachments.py` — EDIT
- `src/services/folder_text.py` — EDIT
- `src/static/index.html` — EDIT

## Test-to-file mapping

* `tests/test_html_text.py::test_html_to_text_strips_scripts_styles_images_and_keeps_unicode` -> `src/services/html_text.py`
* `tests/test_email_file.py::test_eml_headers_unicode_and_attachments_listed_without_opening` -> `src/services/email_file.py`
* `tests/test_email_file.py::test_eml_multipart_alternative_extracts_text_once_and_html_only_strips_scripts` -> `src/services/email_file.py`
* `tests/test_email_file.py::test_eml_legacy_encoding_and_long_quoted_thread` -> `src/services/email_file.py`
* `tests/test_email_file.py::test_eml_damaged_empty_misnamed_and_oversized_rejected` -> `src/services/email_file.py`
* `tests/test_attachment_eml.py::test_eml_attachment_upload_and_rejections` -> `src/services/attachments.py`
* `tests/test_attachment_eml.py::test_eml_attachment_with_web_search_and_remembered_pages` -> `src/services/attachments.py`
* `tests/test_folder_eml.py::test_folder_lists_searches_and_reads_eml_and_reports_damaged` -> `src/services/folder_text.py`
* `tests/test_folder_eml.py::test_folder_eml_works_with_remembered_pages` -> `src/services/folder_text.py`
* `tests/test_ui_attachment_eml.py::test_eml_picker_preview_error_send_and_reload` -> `src/static/index.html`

## Task DAG

Task order: T32 (src/services/html_text.py) -> T33 (src/services/email_file.py) -> T34 (src/services/attachments.py) -> T35 (src/services/folder_text.py) -> T36 (src/static/index.html)

`src/services/email_file.py` depends on `src/services/html_text.py`
`src/services/attachments.py` depends on `src/services/email_file.py`
`src/services/folder_text.py` depends on `src/services/email_file.py`
`src/static/index.html` depends on `src/services/attachments.py`
`src/static/index.html` depends on `src/services/folder_text.py`

## Coder briefs (verbatim)

### T32 — src/services/html_text.py (new)

Create src/services/html_text.py using Python stdlib only (html.parser, re); no third-party deps, no Any. Define html_to_text(html: str) -> str.

Subclass html.parser.HTMLParser (with convert_charrefs=True) to convert HTML into plain text without fetching any remote resources. Track a nesting depth counter for ignored tags (script, style, noscript, head, template, iframe) and discard all text while depth > 0. Ignore img tags completely (never emit src URLs or alt URLs). Emit a newline on block/break start or end tags (p, div, br, li, tr, h1 through h6, blockquote, hr, pre) and a space on td/th. Normalize CRLF/CR to LF, collapse runs of 3 or more newlines to 2, and strip leading/trailing whitespace. Keep all Unicode text (accents, Indian scripts, RTL) intact. No unused variables or swallowed errors.

### T33 — src/services/email_file.py (new)

Create src/services/email_file.py using stdlib only (from email.parser import BytesParser, from email.policy import default, from email.message import Message, import logging) plus html_to_text from src.services.html_text; no third-party deps, no Pydantic, no Any. Define MAX_TEXT_BYTES: int = 1_000_000, MAX_PARTS: int = 512, and extract_eml(raw: bytes, limit: int = MAX_TEXT_BYTES) -> str.

Reject empty raw or null bytes with ValueError. Parse raw with BytesParser(policy=default).parsebytes(raw). Require at least one non-empty standard header (From, To, Cc, Date, Subject, Message-ID, MIME-Version); else raise ValueError.

Keep present non-empty From, To, Cc, Date, Subject headers in order, collapsing line breaks to spaces, formatted "Label: value" per line.

Walk MIME parts recursively up to depth 20 via part.get_payload() (check isinstance(..., list) for subparts); count every visited part and raise ValueError past MAX_PARTS. For non-multipart parts with disposition "attachment", or a filename and type not text/plain or text/html, append filename (or "unnamed") to attachments without decoding; ignore other non-text parts. For multipart/alternative, collect non-attachment text/plain subparts first and use only them if any give non-blank text (skipping text/html); else use text/html. Walk other multipart containers in order.

For each text leaf, call get_payload(decode=True) and check isinstance(payload, bytes); decode via part.get_content_charset() if set, logging debug before falling back on LookupError or UnicodeDecodeError to utf-8, cp1252, latin-1 (replace last), normalizing line endings to LF. Pass text/html through html_to_text.

Raise ValueError if body and attachments are both empty (even with headers). Join headers, body parts, and optional "Attachments: " names with blank lines. Raise ValueError if UTF-8 bytes exceed limit ("holds more text than a message can carry").

### T34 — src/services/attachments.py (replaces)

Edit src/services/attachments.py so attached .eml files use the shared email reader. Import email_file from src.services alongside plain_text, vision, and xlsx.

In extract_file(name: str, raw: bytes), dispatch ext == ".eml" to email_file.extract_eml(raw) instead of falling through to plain_text.decode. Leave every other extension, validation check, Attachment model rule, and error message unchanged.

### T35 — src/services/folder_text.py (replaces)

Edit src/services/folder_text.py so .eml files in a connected folder use the shared email reader and document cache. Import email_file from src.services alongside attachments and xlsx.

Add ".eml" to the cached document extensions tuple in read_text(path: Path). In _document_text(path: Path), when ext == ".eml", return email_file.extract_eml(raw, MAX_TEXT_BYTES). Leave PDF, .docx, .xlsx, plain-text handling, cache limits, and error wrapping unchanged.

### T36 — src/static/index.html (replaces)

Edit src/static/index.html. Add .eml to the comma-separated accept attribute on the file input with id="attachment-input" and data-testid="attachment-input". Leave every other accepted extension, HTML element, stylesheet link, and script tag unchanged.
