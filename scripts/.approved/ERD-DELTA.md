# ERD-DELTA v150 — Context readout, V button and early attachments (ratify, D-63)

Records direct changes (D-132) made on 2026-12-22. No coder work.

`llm.stream_reply` asks the model server for token counts and yields them once as `("usage", used)`. `chat.py` adds the context size from Vortex's `/api/catalog` (`ctx_size`, None when unknown) and sends SSE `event: usage`. `app.js` saves both numbers with the reply (`HistoryEntry.context`) and `context-use.js` shows them after RAM.

The Vortex link shows "V"; its full wording is the tooltip and accessible name.

With no saved chats the page makes one when the history answer arrives, and that cleared files already picked. `createThread(true)` at startup now leaves them. Five attachment browser tests failed at random on busy machines for this reason.

Host check `browser`: run the frozen UI suite on the Mac.

## Changed acceptance criteria

- AC-296: WHEN a model reply ends and the model server reported its token counts, Testchat SHALL send the browser one `usage` event before `done`, holding the tokens used by the question and its reply and the context size Vortex runs that model with, and IF the server reports counts more than once the last SHALL hold.
- AC-297: IF the context size is not known, Testchat SHALL still send the count, with no size, and IF the server reports no counts Testchat SHALL send no `usage` event, such that the reply itself is the same either way.
- AC-298: WHEN a question uses a folder, web search, attached documents or history, Testchat SHALL report the count of the last model request made for it.
- AC-299: WHEN a reply reported its count, Testchat SHALL show it in the status line after the RAM figure as `Context used/size (share%)`, only the share where there is no room for the numbers, and only the count where the size is not known.
- AC-300: WHILE a chat uses 80% or more of the context, Testchat SHALL show the figure in amber, and from 95% in red.
- AC-301: WHEN a chat is saved, Testchat SHALL keep the count with its reply, such that reloading the page or returning to the chat shows it again and a chat without a count shows none.
- AC-302: The `manage-in-vortex` control SHALL show a "V" and carry "Manage models in Vortex ↗" as its tooltip and accessible name.
- AC-303: WHEN the user attaches a file before the saved history has loaded and there turn out to be no chats, Testchat SHALL keep the file, such that it is still attached once the page has made the first chat.

## Superseded acceptance criteria

- AC-185: superseded by AC-302 for the visible text. The control still opens Vortex in a new tab.

## Changed files

None. `src/api/chat.py`, `src/static/context-use.js`, `src/static/index.html`, `src/static/threads.js` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_context_use.py::test_reply_reports_context_used_and_size` -> `src/api/chat.py`
* `tests/test_context_use.py::test_unknown_context_size_still_reports_the_count` -> `src/api/chat.py`
* `tests/test_context_use.py::test_model_outside_vortex_has_no_known_size` -> `src/api/chat.py`
* `tests/test_context_use.py::test_reply_without_counts_reports_nothing` -> `src/api/chat.py`
* `tests/test_context_use.py::test_count_with_folder_web_documents_and_history` -> `src/api/chat.py`
* `tests/test_context_use.py::test_count_with_web_search_and_documents` -> `src/api/chat.py`
* `tests/test_ui_context_use.py::test_shows_used_size_and_share_after_ram` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_narrow_window_shows_only_the_share` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_unknown_size_shows_only_the_count` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_colour_warns_as_the_context_fills` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_count_belongs_to_the_chat_and_survives_reload` -> `src/static/context-use.js`
* `tests/test_vortex_cutover.py::test_manage_control_shows_v_and_is_named_in_full` -> `src/static/index.html`
* `tests/test_ui_attachments.py::test_file_picked_before_an_empty_history_loads_is_kept` -> `src/static/threads.js`
