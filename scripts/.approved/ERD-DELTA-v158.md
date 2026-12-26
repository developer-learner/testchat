# ERD-DELTA v158 — Nine faults found by the seven users (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-26. No coder work.

Seven made-up impatient users tried everything for an hour. The page followed a reply only while an update added less than one line; a failed save was tried again only with the next message; a second window's writing was refused and lost; Send turned into Stop under a double-click; waiting files were dropped on a chat switch; their label used colours no theme defines; tables were not drawn. A conflict on one chat is now settled by the page: it reads the server's version, continues it, or keeps its own as a chat of its own.

The folder test that failed on GitHub after v157 asked for a held request before it was held; it now waits for it. AC-304 is unchanged.

## Changed acceptance criteria

- AC-332: WHILE a reply is arriving, Testchat SHALL keep its newest line in view however much one update adds, such that it stops when the user scrolls up and goes on once they are back at the bottom.
- AC-333: WHEN a chat cannot be saved, Testchat SHALL say so, keep the chat in the browser and try again until it is saved, such that a reload in between loses no message.
- AC-334: WHEN two windows add to the history at the same time, Testchat SHALL keep what both wrote, such that two new chats stay two chats and one chat continued in both becomes two, the later one named with "(2)". The reload warning of AC-201 remains for a chat renamed in both windows and for a conflict that cannot be settled.
- AC-335: WHEN the user double-clicks Send, Testchat SHALL send the message once and SHALL not stop its reply.
- AC-336: WHILE files wait to be sent, Testchat SHALL keep them with their chat when the user looks at another one, such that an upload still under way lands in the chat it was started in and an earlier refusal goes when another file is attached.
- AC-337: THE name of a waiting file SHALL have a contrast of at least 4.5 to 1 in every theme.
- AC-338: WHEN a reply contains a table, Testchat SHALL show it as a table, such that cell text is never read as page code and a wide table scrolls inside its message.
- AC-339: WHEN the user asks for a new chat while an untouched new chat is open, Testchat SHALL stay in that chat.
- AC-340: WHEN a chat search finds nothing, Testchat SHALL say so, such that asking for a new chat ends the search.

## Superseded acceptance criteria

None.

## Changed files

None. The four files are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

Four acceptance-only tasks. No source file changes. The order only fixes which is checked first.

Task order: T1 (src/static/app.js) -> T2 (src/static/threads.js) -> T3 (src/static/attachments.js) -> T4 (src/static/markdown.js)

## Coder briefs (verbatim)

### T1 — src/static/app.js

No source edits (no_edit file). This task owns the acceptance signal that a reply is followed and a double-click on Send sends once.

### T2 — src/static/threads.js

No source edits (no_edit file). This task owns the acceptance signal that unsaved and conflicting chats are kept.

### T3 — src/static/attachments.js

No source edits (no_edit file). This task owns the acceptance signal that waiting files stay with their chat and are readable.

### T4 — src/static/markdown.js

No source edits (no_edit file). This task owns the acceptance signal that a table is shown as a table.

## Test-to-file mapping

* `tests/test_ui_seven_users.py::test_a_long_reply_is_followed_until_the_user_scrolls_up` -> `src/static/app.js`
* `tests/test_ui_seven_users.py::test_double_clicking_send_sends_once_and_gets_its_answer` -> `src/static/app.js`
* `tests/test_ui_seven_users.py::test_an_unsaved_message_is_saved_once_the_server_is_back` -> `src/static/threads.js`
* `tests/test_ui_seven_users.py::test_an_unsaved_message_survives_a_reload` -> `src/static/threads.js`
* `tests/test_ui_seven_users.py::test_new_chats_in_two_windows_are_both_kept` -> `src/static/threads.js`
* `tests/test_ui_seven_users.py::test_one_chat_written_in_two_windows_keeps_both_sides` -> `src/static/threads.js`
* `tests/test_ui_seven_users.py::test_new_chat_does_not_pile_up_empty_chats` -> `src/static/threads.js`
* `tests/test_ui_seven_users.py::test_a_search_without_hits_says_so_and_new_chat_ends_it` -> `src/static/threads.js`
* `tests/test_ui_seven_users.py::test_files_wait_with_their_chat` -> `src/static/attachments.js`
* `tests/test_ui_seven_users.py::test_an_upload_lands_in_the_chat_it_was_started_in` -> `src/static/attachments.js`
* `tests/test_ui_seven_users.py::test_an_attached_file_is_readable_in_every_theme` -> `src/static/attachments.js`
* `tests/test_ui_seven_users.py::test_an_old_file_refusal_goes_when_a_good_file_is_attached` -> `src/static/attachments.js`
* `tests/test_ui_seven_users.py::test_a_table_is_shown_as_a_table` -> `src/static/markdown.js`
* `tests/test_ui_folder.py::test_folder_removed_while_the_page_loads_stays_removed` -> `src/static/attachments.js`
