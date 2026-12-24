# ERD-DELTA v153 — Saves survive a power cut; browser tests wait for saves (ratify, D-63)

Records the direct change (D-132) in PR #7 and recuts the browser tests that held it back. No coder work.

`storage._write_threads_locked` writes the new history to a temporary file, copies the current one to `.bak` and flushes it, then issues one drive-level flush (`F_FULLFSYNC` on macOS, `fsync` elsewhere) on the new file before `os.replace`, and flushes the folder after it. The drive-level flush covers everything flushed before it, so one per save is enough. All writers share this path.

A change is on screen before its save reaches the server. Nine browser tests reloaded in that gap: `test_image_kept_for_follow_ups` failed `main` at `3350084`, `test_thread_delete_removes_thread` failed PR #7. With saves or deletes slowed by 0.6 to 1 s, all nine fail every run.

- `tests/conftest.py` gains `saved(title, messages, chats)`, which polls the server until it holds the change. It does not use `page.wait_for_function`: that takes an async check's promise as true and returns at once, so the wait added in v144 never waited.
- The `SLOWPING` stub cleared its release when the request arrived, but the page shows "thinking..." before then, so an early release was lost. A release now waits until the reply is being held.
- `test_two_tabs_editing_different_chats_both_persist` read the titles once after a reload; it now waits for them.

Every other assertion is unchanged. Host check `browser`: run the frozen UI suite on the Mac.

## Changed acceptance criteria

- AC-309: WHEN a save replaces the chat history, Testchat SHALL first force the new history and the backup onto the drive, such that a power cut at any moment leaves either the earlier or the new history whole, never an empty or cut-short file.
- AC-310: IF the new history cannot be forced onto the drive, Testchat SHALL report the save as failed, such that the earlier history stays in place and no temporary file is left behind.
- AC-311: IF the drive does not support the full flush, Testchat SHALL use the ordinary one, and IF the folder cannot be flushed after the swap Testchat SHALL log it, such that the save still counts as done.

## Superseded acceptance criteria

None.

## Changed files

None. `src/services/storage.py`, `src/static/app.js`, `src/static/threads.js` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_storage_service.py::test_save_reaches_the_drive_before_the_swap` -> `src/services/storage.py`
* `tests/test_storage_service.py::test_drive_without_full_flush_uses_the_ordinary_one` -> `src/services/storage.py`
* `tests/test_storage_service.py::test_failed_flush_fails_the_save_and_keeps_the_history` -> `src/services/storage.py`
* `tests/test_storage_service.py::test_failed_folder_flush_is_logged_not_reported` -> `src/services/storage.py`
* `tests/test_ui.py::test_threads_survive_reload` -> `src/static/app.js`
* `tests/test_ui.py::test_thinking_placeholder_shows_then_clears` -> `src/static/app.js`
* `tests/test_ui.py::test_reply_copy_source_strips_think_after_reload` -> `src/static/app.js`
* `tests/test_ui.py::test_thread_rename_via_sidebar_control` -> `src/static/threads.js`
* `tests/test_ui.py::test_thread_delete_removes_thread` -> `src/static/threads.js`
* `tests/test_ui.py::test_enter_commits_header_title_edit` -> `src/static/threads.js`
* `tests/test_ui.py::test_escape_reverts_header_title_edit` -> `src/static/threads.js`
* `tests/test_ui.py::test_reload_after_current_deleted_opens_newest_remaining` -> `src/static/threads.js`
* `tests/test_ui_websearch.py::test_sources_persist_across_reload` -> `src/static/app.js`
* `tests/test_ui_attachment_images.py::test_image_kept_for_follow_ups` -> `src/static/app.js`
* `tests/test_ui_thread_saves.py::test_two_tabs_editing_different_chats_both_persist` -> `src/static/threads.js`
