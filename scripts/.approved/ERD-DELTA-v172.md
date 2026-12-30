# ERD-DELTA v172 — Web-search cleanup early exit and single-read storage

`src/services/web_pages.py` checks for expired `.json` files in `web-pages/` before reading any chat or backup files, avoiding full-history reads on routine web searches. `src/services/storage.py` removes the redundant second file read in `load_snapshot` and `save_snapshot` while preserving single-lock validation, quarantine, backup rotation, and durable flushing.

## Changed acceptance criteria

- AC-423: WHEN `forget_unused` in `src.services.web_pages` runs (directly or via `keep`) and there are no `.json` files in `web-pages/` older than `UNUSED_DAYS` (or the folder does not exist), Testchat SHALL return immediately without reading any chat or backup files beside `TESTCHAT_DATA`; AND WHEN one or more `.json` files are older than `UNUSED_DAYS`, Testchat SHALL read all chat and backup files whose names start with the chats file's stem, abort without removing anything if any cannot be read, and remove only the old `.json` files not referenced in any of them.
- AC-424: WHEN `load_snapshot` or `save_snapshot` in `src.services.storage` runs against an existing snapshot file, Testchat SHALL open and read the snapshot file at most once under the lock rather than re-reading it via a second load or read helper, preserving validation, `.corrupt-*` quarantine, `.bak` rotation, revision increments, and crash-safe flushing.

## Superseded acceptance criteria

- None.

## Changed files

- `src/services/web_pages.py` — EDIT
- `src/services/storage.py` — EDIT

## Test-to-file mapping

* `tests/test_web_pages.py::test_forget_unused_skips_reading_chats_when_no_old_pages` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_forget_unused_removes_old_unreferenced_pages_and_keeps_referenced` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_nothing_is_removed_while_a_chats_file_cannot_be_read` -> `src/services/web_pages.py`
* `tests/test_storage_service.py::test_load_and_save_snapshot_read_file_once` -> `src/services/storage.py`
* `tests/test_storage_service.py::test_roundtrip_preserves_snapshot` -> `src/services/storage.py`
* `tests/test_storage_service.py::test_corrupt_snapshot_is_quarantined` -> `src/services/storage.py`
* `tests/test_storage_service.py::test_save_rotates_previous_snapshot_to_bak` -> `src/services/storage.py`

## Task DAG

Task order: T47 (src/services/web_pages.py) -> T48 (src/services/storage.py)

## Coder briefs (verbatim)

### T47 — src/services/web_pages.py (replaces)

Edit `src/services/web_pages.py` so `forget_unused` checks for expired web-page files before reading any chat or backup files.

In `forget_unused`, list the web-pages folder first (returning immediately if the folder does not exist or cannot be listed) and collect only regular `.json` files whose modification time is strictly earlier than the seven-day cutoff. If no candidate files are older than the cutoff, return immediately without listing or reading any files in the chats directory. Only when at least one expired candidate exists should `forget_unused` scan the chats directory for entries whose names start with the chats file stem, read their text (returning without deleting anything if listing or reading any matching entry fails), and unlink each expired candidate whose stem does not appear in any read chat text. Keep `folder`, `keep`, `load_recent`, `UNUSED_DAYS`, `MAX_REMEMBERED_PAGES`, logging, and all other behavior unchanged.

### T48 — src/services/storage.py (replaces)

Edit `src/services/storage.py` to eliminate the redundant second file read in `load_snapshot` and `save_snapshot` without changing any other function or exception class.

In `load_snapshot`, hold the module lock for the entire operation: read and parse the snapshot file once, run the optional validator if provided, and return the threads list directly from the parsed data (returning the list as-is for a legacy JSON list, calling `_extract_threads` for a JSON dict, and quarantining with `must_succeed=False` and returning an empty list on unreadable, invalid JSON, validator failure, or unexpected shape). Do not call `load_versioned_snapshot` from `load_snapshot`.

In `save_snapshot`, hold the module lock for the entire operation: read the existing snapshot file at most once via `_read_any` to determine the current non-negative integer revision (defaulting to zero if missing or invalid), increment the revision by one, and write directly via `_write_threads_locked` instead of calling `_save_versioned_snapshot_locked`. Keep `load_versioned_snapshot`, `save_versioned_snapshot`, `save_thread_snapshot`, `delete_thread_snapshot`, `_write_threads_locked`, and `quarantine_files` unchanged.
