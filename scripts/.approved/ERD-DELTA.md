# ERD-DELTA v151 — Folder picked while the page loads (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-22. No coder work.

`folder.js` `forOpenChat` remembers the chat that is open when + is pressed. Before the history answer there is none, and the chosen folder was dropped. It is now held in `waiting`, shown in the tag, and saved with the first chat that opens.

Host check `browser`: run the frozen UI suite on the Mac.

## Changed acceptance criteria

- AC-304: WHEN the user presses the + button before the chats have loaded and chooses a folder, Testchat SHALL show the folder at once and connect it to the chat that opens, such that it is sent with that chat's questions and still there after a reload, and IF the user removes it before then Testchat SHALL connect nothing.

## Superseded acceptance criteria

None.

## Changed files

None. `src/static/folder.js` is carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_ui_folder.py::test_folder_picked_while_the_page_loads_is_connected` -> `src/static/folder.js`
* `tests/test_ui_folder.py::test_folder_removed_while_the_page_loads_stays_removed` -> `src/static/folder.js`
