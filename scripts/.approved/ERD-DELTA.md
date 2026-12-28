# ERD-DELTA v169 — Books: EPUB and unencrypted MOBI

`src/services/epub_file.py` adds a stdlib `.epub` reader (`extract_epub`) that enforces zip-bomb, path-traversal, and DRM checks, walks chapters in OPF spine order, and strips HTML safely via `src/services/html_text.py`. `src/services/mobi_file.py` adds a `.mobi` reader (`extract_mobi`) backed by user-approved `mobi==0.4.1`, with upfront PalmDOC header DRM/size checks, guaranteed temp-dir cleanup, and delegation to `html_text` or `epub_file`. `plain_text.py` drops `.epub`/`.mobi` from `NOT_TEXT`, both `attachments.py` and `folder_text.py` dispatch `.epub` and `.mobi` to the shared readers, and `index.html` adds `.epub` and `.mobi` to the file picker.

## Changed acceptance criteria

- AC-412: WHEN an unencrypted `.epub` book is extracted, Testchat SHALL read its chapters in OPF spine reading order with headings intact, preserving accents, Indian scripts, and right-to-left text, such that the full book text appears in the author's intended order.
- AC-413: WHEN an unencrypted `.mobi` book is extracted, Testchat SHALL unpack it through `mobi` in a temporary directory that is always removed afterwards and extract its chapters and headings as plain text, preserving accents, Indian scripts, and right-to-left text, such that the book is readable and no temporary directory is left behind.
- AC-414: WHEN extracting HTML or XHTML inside an `.epub` or `.mobi` book, Testchat SHALL convert it to plain text through `src.services.html_text` so that `<script>`, `<style>`, `<noscript>`, `<head>`, `<template>`, `<iframe>`, and remote image URLs are removed and no network requests are ever made.
- AC-415: IF an `.epub` or `.mobi` book is copy-protected (DRM or archive encryption), Testchat SHALL refuse it with a readable message saying the book is copy-protected and SHALL never attempt to work around copy protection, such that protected books fail cleanly.
- AC-416: IF an `.epub` or `.mobi` file is empty, damaged, misnamed, contains a suspicious archive path, exceeds 512 archive entries, unpacks to more than 24 MiB, or produces more UTF-8 text than the active limit (1 MB attached, 20 MB in a connected folder), Testchat SHALL reject it with a readable error message and never crash, such that the caller receives an error explaining the refusal.
- AC-417: WHEN an `.epub` or `.mobi` file is attached through `/api/v1/attachments` or stored in a connected folder, Testchat SHALL extract it through the shared `src.services.epub_file` and `src.services.mobi_file` readers (removing `.epub` and `.mobi` from `plain_text.NOT_TEXT` while leaving other unsupported extensions refused), so that uploads, chats (including with web search and remembered web pages), and connected-folder `list_files`, `search`, and `read_file` lookups all work, while existing files and saved chats behave unchanged.
- AC-418: WHEN the user opens the attachment picker in Testchat, the file input SHALL include `.epub` and `.mobi` in its `accept` list, attach and preview valid books, show an error message for a protected or damaged book, send the extracted text in the chat, and keep the saved attachment label after reload.

## Superseded acceptance criteria

- None.

## Changed files

- `src/services/epub_file.py` — NEW
- `src/services/mobi_file.py` — NEW
- `src/services/plain_text.py` — EDIT
- `src/services/attachments.py` — EDIT
- `src/services/folder_text.py` — EDIT
- `src/static/index.html` — EDIT

## Test-to-file mapping

* `tests/test_epub_file.py::test_epub_spine_order_headings_unicode_and_strips_scripts` -> `src/services/epub_file.py`
* `tests/test_epub_file.py::test_epub_drm_damaged_bomb_traversal_and_oversized_rejected` -> `src/services/epub_file.py`
* `tests/test_mobi_file.py::test_mobi_extracts_unicode_strips_scripts_and_cleans_tempdir` -> `src/services/mobi_file.py`
* `tests/test_mobi_file.py::test_mobi_drm_damaged_bomb_and_oversized_rejected` -> `src/services/mobi_file.py`
* `tests/test_plain_text_books.py::test_plain_text_not_text_allows_books_and_keeps_other_refusals` -> `src/services/plain_text.py`
* `tests/test_attachment_books.py::test_books_attachment_upload_and_rejections` -> `src/services/attachments.py`
* `tests/test_attachment_books.py::test_books_attachment_with_web_search_and_remembered_pages` -> `src/services/attachments.py`
* `tests/test_folder_books.py::test_folder_lists_searches_reads_books_and_reports_damaged_or_drm` -> `src/services/folder_text.py`
* `tests/test_folder_books.py::test_folder_books_work_with_remembered_pages` -> `src/services/folder_text.py`
* `tests/test_ui_attachment_books.py::test_books_picker_preview_error_send_and_reload` -> `src/static/index.html`
* `tests/test_ui_attachment_eml.py::test_eml_picker_preview_error_send_and_reload` -> `src/static/index.html`

## Task DAG

Task order: T37 (src/services/epub_file.py) -> T38 (src/services/mobi_file.py) -> T39 (src/services/plain_text.py) -> T40 (src/services/attachments.py) -> T41 (src/services/folder_text.py) -> T42 (src/static/index.html)

`src/services/mobi_file.py` depends on `src/services/epub_file.py`
`src/services/attachments.py` depends on `src/services/epub_file.py`
`src/services/attachments.py` depends on `src/services/mobi_file.py`
`src/services/attachments.py` depends on `src/services/plain_text.py`
`src/services/folder_text.py` depends on `src/services/epub_file.py`
`src/services/folder_text.py` depends on `src/services/mobi_file.py`
`src/static/index.html` depends on `src/services/attachments.py`
`src/static/index.html` depends on `src/services/folder_text.py`

## Coder briefs (verbatim)

### T37 — src/services/epub_file.py (new)

Create `src/services/epub_file.py` using only the Python standard library and `html_to_text` from `src.services.html_text`; no third-party libraries and no `Any` annotations. Export integer constants `MAX_TEXT_BYTES` (one million), `MAX_ENTRIES` (512), and `MAX_EXPANDED` (24 mebibytes), and `extract_epub` taking raw bytes and an optional integer `limit` defaulting to `MAX_TEXT_BYTES` and returning extracted plain text.

Reject empty bytes with `ValueError`. Open the bytes in memory as a ZIP archive, raising `ValueError` for a malformed EPUB if unreadable. Reject archives with more than `MAX_ENTRIES` members, total uncompressed size over `MAX_EXPANDED`, any member with ZIP encryption bit 0 set (copy-protected), or any member path starting with a slash/backslash or containing a `..` segment.

Map lowercased archive member names to original names. Raise a copy-protected (DRM) `ValueError` if `meta-inf/rights.xml` exists, or if `meta-inf/encryption.xml` exists and fails to parse or has any `EncryptedData` element (by local XML tag) lacking an `EncryptionMethod` whose `Algorithm` attribute contains IDPF (`idpf.org/2008/embedding`) or Adobe (`adobe.com/pdf/enc#RC`) font obfuscation.

From `meta-inf/container.xml`, read the `full-path` attribute of the first `rootfile` element (by local XML tag); raise `ValueError` if absent. Parse that OPF XML to map manifest ids to `href` targets and collect spine `itemref` idrefs in reading order. For each target, strip any URL fragment, URL-decode it, resolve it relative to the OPF directory with POSIX normalization (rejecting leading slashes or `..`), and look up both the OPF path and resolved chapter paths in the lowercased member map. Match XML local tag names by stripping any namespace prefix rather than using `QName.localname`.

Decode each found spine chapter as UTF-8 (logging debug before falling back to cp1252 or latin-1) and convert via `html_to_text`. Join non-empty chapters with blank lines; raise `ValueError` if empty or if UTF-8 bytes exceed `limit` (telling the user the book holds more text than a message can carry and to connect its folder instead). Never use a bare `pass` in an exception handler, and never re-wrap an existing `ValueError` as malformed EPUB.

### T38 — src/services/mobi_file.py (new)

Create `src/services/mobi_file.py` using `mobi` (already in `requirements.txt` as `mobi==0.4.1`; annotate the untyped import for mypy), the Python standard library, `html_to_text` from `src.services.html_text`, and `extract_epub` from `src.services.epub_file`; no `Any` annotations. Export integer constants `MAX_TEXT_BYTES` (one million) and `MAX_EXPANDED` (24 mebibytes), and `extract_mobi` taking raw bytes and an optional integer `limit` defaulting to `MAX_TEXT_BYTES` and returning extracted plain text.

Validate the PalmDB and PalmDOC headers before unpacking. Require at least 86 bytes and verify the 8-byte signature at offsets 60..67 is `BOOKMOBI` or `TEXtREAd`, else raise `ValueError` (not a valid MOBI book). Read the big-endian 16-bit unsigned record count at offsets 76..77 and require at least one record plus enough bytes for the 8-byte-per-record table starting at offset 78. Read the big-endian 32-bit unsigned offset of record 0 at offsets 78..81 and require at least 16 bytes from that offset. Parse the 16-byte big-endian PalmDOC header at record 0 (compression, unused, 32-bit unsigned text length, record count, record size, encryption type, reserved): raise `ValueError` if uncompressed text length exceeds `MAX_EXPANDED`, or if encryption type is non-zero (stating the MOBI book is copy-protected/DRM).

Write the bytes to `book.mobi` in a temporary directory and call `mobi.extract` on that path, which returns a pair of strings: the output directory and the extracted file path. Read and process the extracted file inside the `try` block before deleting the returned output directory in `finally` so no temporary directory leaks. If `mobi.extract` fails, log a warning and raise `ValueError` (copy-protected if the error mentions encryption or DRM, else malformed MOBI).

If the extracted file ends with `.epub`, delegate its bytes and `limit` to `extract_epub`. If it ends with `.html` or `.htm`, verify its size is at most `MAX_EXPANDED`, decode as UTF-8 (logging debug before cp1252 or latin-1 fallback), convert via `html_to_text`, and raise `ValueError` if blank or if UTF-8 bytes exceed `limit` (telling the user the book holds more text than a message can carry and to connect its folder instead). Reject other extensions with `ValueError`. Never use a bare `pass` in an exception handler.

### T39 — src/services/plain_text.py (replaces)

Edit src/services/plain_text.py. Remove ".epub" and ".mobi" from the NOT_TEXT frozenset so books are no longer listed as unsupported plain text. Keep every other extension in NOT_TEXT (including .doc, .rtf, .xls, .ppt, .pptx, .pages, .numbers, .gif) and keep decode() and _older() unchanged.

### T40 — src/services/attachments.py (replaces)

Edit src/services/attachments.py so attached .epub and .mobi books use the shared readers. Import epub_file and mobi_file from src.services alongside email_file, plain_text, vision, and xlsx.

In extract_file(name: str, raw: bytes), dispatch ext == ".epub" to epub_file.extract_epub(raw) and ext == ".mobi" to mobi_file.extract_mobi(raw). Leave every other extension, validation check, Attachment model rule, and error message unchanged.

### T41 — src/services/folder_text.py (replaces)

Edit src/services/folder_text.py so .epub and .mobi books in a connected folder use the shared readers and document cache. Import epub_file and mobi_file from src.services alongside attachments, email_file, and xlsx.

Add ".epub" and ".mobi" to the cached document extensions tuple in read_text(path: Path). In _document_text(path: Path), dispatch ext == ".epub" to epub_file.extract_epub(raw, MAX_TEXT_BYTES) and ext == ".mobi" to mobi_file.extract_mobi(raw, MAX_TEXT_BYTES). Leave every other type, cache limit, and error wrapping unchanged.

### T42 — src/static/index.html (replaces)

Edit src/static/index.html. Add .epub and .mobi to the comma-separated accept attribute on the file input with id="attachment-input" and data-testid="attachment-input". Leave every other accepted extension, HTML element, stylesheet link, and script tag unchanged.
