# ERD-DELTA v171 — MOBI correctness and same-origin protection

`src/services/mobi_file.py` fixes PalmDOC header unpacking to use the 16-byte big-endian layout (preventing offset shift onto the reserved field and catching DRM upfront) and enforces `limit` against the UTF-8 byte length of the extracted plain text instead of raw HTML bytes. `src/main.py` adds HTTP middleware that rejects cross-origin and cross-site mutating requests (`POST`, `PUT`, `DELETE`, `PATCH`) to `/api/` with HTTP 403.

## Changed acceptance criteria

- AC-420: WHEN validating a MOBI PalmDOC header in `src.services.mobi_file`, Testchat SHALL unpack the 16-byte big-endian header (compression, unused, 32-bit unsigned text length, 16-bit unsigned record count, 16-bit unsigned record size, 16-bit unsigned encryption type, 16-bit unsigned reserved) so that a non-zero reserved field on an unencrypted book is not misread as DRM, a 16-byte record 0 does not fail unpacking, and a non-zero encryption type at offset 12 is rejected before calling `mobi.extract`.
- AC-421: WHEN enforcing the active size `limit` on extracted MOBI HTML in `src.services.mobi_file`, Testchat SHALL measure the UTF-8 encoded byte length of the extracted plain text after `html_to_text` conversion rather than the raw HTML byte length, such that a markup-heavy book whose extracted UTF-8 text is within `limit` succeeds while a book whose extracted UTF-8 text exceeds `limit` is rejected.
- AC-422: WHEN a mutating HTTP request (`POST`, `PUT`, `DELETE`, `PATCH`) arrives at `/api/...` with a non-local `Origin` header (anything other than `http`/`https` on `localhost`, `127.0.0.1`, or `testserver`) or with `Sec-Fetch-Site: cross-site`, Testchat SHALL reject it with HTTP 403 before running the route handler, while allowing same-origin local requests, requests without those headers, and safe `GET`/`HEAD`/`OPTIONS` requests, such that cross-origin callers cannot mutate local chats, settings, or folders.

## Superseded acceptance criteria

- None.

## Changed files

- `src/services/mobi_file.py` — EDIT
- `src/main.py` — EDIT

## Test-to-file mapping

* `tests/test_mobi_file.py::test_mobi_extracts_unicode_strips_scripts_and_cleans_tempdir` -> `src/services/mobi_file.py`
* `tests/test_mobi_file.py::test_mobi_drm_damaged_bomb_and_oversized_rejected` -> `src/services/mobi_file.py`
* `tests/test_mobi_file.py::test_mobi_palmdoc_header_reserved_and_upfront_drm` -> `src/services/mobi_file.py`
* `tests/test_mobi_file.py::test_mobi_limit_checks_extracted_text_not_raw_html` -> `src/services/mobi_file.py`
* `tests/test_same_origin.py::test_same_origin_blocks_cross_origin_mutations_and_allows_local` -> `src/main.py`

## Task DAG

Task order: T45 (src/services/mobi_file.py) -> T46 (src/main.py)

## Coder briefs (verbatim)

### T45 — src/services/mobi_file.py (replaces)

Edit `src/services/mobi_file.py` to fix two defects in MOBI extraction.

First, in `_validate_palmdb`, unpack the 16-byte big-endian PalmDOC header at `record0_offset` as seven fields: 16-bit unsigned compression, 16-bit unsigned unused, 32-bit unsigned text length, 16-bit unsigned record count, 16-bit unsigned record size, 16-bit unsigned encryption type, and 16-bit unsigned reserved (16 bytes total, not 20 bytes). Keep all existing length, signature, record-table, `MAX_EXPANDED`, and non-zero encryption type checks unchanged.

Second, in `_process_extracted_file`, compare the UTF-8 encoded byte length of the extracted plain text (after `html_to_text`) against `limit` rather than comparing the raw HTML byte length against `limit`. Keep the raw HTML `MAX_EXPANDED` check, decoding fallbacks, blank-text check, `.epub` delegation, and temporary-directory cleanup unchanged.

### T46 — src/main.py (replaces)

Edit `src/main.py` to add an HTTP middleware function `same_origin_guard` decorated with `@app.middleware("http")` immediately below `no_stale_static`, without changing existing routers, `no_stale_static`, or `TrustedHostMiddleware`.

Import `urlparse` from `urllib.parse` and `JSONResponse` from `fastapi.responses`. Inside `same_origin_guard(request: Request, call_next) -> Response`, check whether `request.method` is one of `POST`, `PUT`, `DELETE`, or `PATCH` and `request.url.path` starts with `/api/`. If so: when the `origin` request header is present, parse it with `urlparse` and return a 403 `JSONResponse` if the scheme is not `http` or `https` or the hostname is not `localhost`, `127.0.0.1`, or `testserver`; when `origin` is absent and the `sec-fetch-site` header (lowercased and stripped) equals `cross-site`, return a 403 `JSONResponse`. For all other requests, return `await call_next(request)`.
