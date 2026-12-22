# ERD-DELTA v149 — One + button for files and folders (ratify, D-63)

Records direct changes (D-132) the CEO accepted in live use on 2026-12-22; the tag's place beside the box is the CEO's request from the same session. No coder work.

`POST /api/v1/folders/pick` opens one NSOpenPanel through `osascript` that accepts files and folders, and returns the chosen folder (checked as in AC-273) and the files' names and bytes. `attachments.js` sends the files through the existing upload path and hands the folder to `folder.js`, which saves it with the chat that was open when + was pressed. A 501 falls back to the browser's file picker. The connected folder shows as a tag left of the message box, or above it in a narrow window. The top-bar button, its dialog and `/api/v1/folders/choose` are removed.

Host check `browser`: run the frozen UI suite on the Mac. The Mac window cannot run in the VM; the CEO picked a folder in it on the Mac on 2026-12-22.

`tests/test_ui_thread_saves.py::test_two_tabs_editing_different_chats_both_persist` read the chat list straight after a reload, before it had loaded, and failed at random on code from before this feature (`ecd58d4`). It now waits for the two rows first; its assertions are unchanged.

## Changed acceptance criteria

- AC-291: WHEN the user presses the + button, Testchat SHALL open one Mac window that takes files, a folder or both, attach the files to the message and connect the folder to the open chat, and IF nothing is chosen it SHALL change nothing.
- AC-292: IF the Mac window is unavailable, Testchat SHALL open the browser's own file picker instead.
- AC-293: WHILE a chat has a folder, Testchat SHALL show its name in a tag beside the message box, or above it where there is no room beside it, and WHEN the user removes it there Testchat SHALL forget it, such that the tag disappears and the next question is sent without a folder.
- AC-294: IF a choice has more than one folder, a folder without readable files, more than four files or a file over 5 MiB, Testchat SHALL refuse it with a readable reason above the message box, such that the typed question and the connected folder stay as they were.
- AC-295: WHEN a new choice is accepted or the window is closed without choosing, Testchat SHALL remove the earlier reason, such that no old message stays on screen.

## Superseded acceptance criteria

- AC-283: superseded by AC-293 for where the folder's name is shown. Its path is still sent with each question in that chat.
- AC-288: superseded by AC-294 and AC-295. There is no folder dialog any more.
- AC-289: superseded by AC-291.

`tests/test_ui_folder.py::test_browse_uses_the_chosen_folder` is retired with the dialog.

## Changed files

None. `src/api/folders.py`, `src/static/attachments.js`, `src/static/folder.js`, `src/static/folder.css`, `src/static/index.html`, `src/static/threads.js` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_folder_pick.py::test_files_and_a_folder_come_back_together` -> `src/api/folders.py`
* `tests/test_folder_pick.py::test_cancelling_returns_nothing` -> `src/api/folders.py`
* `tests/test_folder_pick.py::test_choices_that_cannot_be_used_say_why` -> `src/api/folders.py`
* `tests/test_folder_pick.py::test_other_systems_are_told_it_is_unavailable` -> `src/api/folders.py`
* `tests/test_ui_folder.py::test_connect_ask_reload_and_remove` -> `src/static/folder.js`
* `tests/test_ui_folder.py::test_folder_belongs_to_one_chat` -> `src/static/folder.js`
* `tests/test_ui_folder.py::test_refusal_and_cancel_change_nothing` -> `src/static/attachments.js`
* `tests/test_ui_folder.py::test_files_and_folder_from_one_window` -> `src/static/attachments.js`
* `tests/test_ui_folder.py::test_reply_without_lookups_says_so` -> `src/static/folder.js`
* `tests/test_ui_folder.py::test_browser_picker_when_the_mac_window_is_unavailable` -> `src/static/attachments.js`
* `tests/test_ui_folder.py::test_folder_tag_sits_beside_the_message_box_when_there_is_room` -> `src/static/folder.css`
* `tests/test_ui_thread_saves.py::test_two_tabs_editing_different_chats_both_persist` -> `src/static/threads.js`
