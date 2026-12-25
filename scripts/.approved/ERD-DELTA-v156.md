# ERD-DELTA v156 — Long chats go on (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-26. No coder work.

The server takes at most 100 earlier messages with a question (D-166), but the page sent all of them, so every question from the 52nd on was refused. The page now sends the latest 100. The server's limit is unchanged. `src/static/context-use.js` holds the page's copy of the limit and adds "last 100 messages" to the status line.

## Changed acceptance criteria

- AC-329: WHILE a chat has more than 100 earlier messages, Testchat SHALL send its 100 most recent ones with each question, starting with a question, such that the chat goes on however long it is, no stored message is removed, and the status line says that the model sees only the last 100 messages.

## Superseded acceptance criteria

None.

## Changed files

None. `src/static/app.js` is carried acceptance-only (no_edit) to own the test's pin.

## Task DAG

One acceptance-only task, T1. No source file changes.

## Coder briefs (verbatim)

### T1 — src/static/app.js

No source edits (no_edit file). This task owns the acceptance signal that a long chat goes on with its latest 100 messages.

## Test-to-file mapping

* `tests/test_ui_context_use.py::test_long_chat_goes_on_with_its_latest_messages` -> `src/static/app.js`
