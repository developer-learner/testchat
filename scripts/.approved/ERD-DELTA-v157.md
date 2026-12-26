# ERD-DELTA v157 — Clear reasons for two failures (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-26. No coder work.

The server refuses a message over 32,000 characters (D-166), and the page answered with "something went wrong". The page now checks the length first and says it. A model that ends its reply without any text was reported as unavailable; `src/services/llm.py` now says it gave no answer. The server's limit is unchanged.

## Changed acceptance criteria

- AC-330: IF a message is longer than 32,000 characters, Testchat SHALL not send it and SHALL say how long it is and what the most is, such that the text stays where it was typed, the chat is unchanged, and the note goes when a message is sent.
- AC-331: IF a model ends its reply without having sent any text, Testchat SHALL say that the model gave no answer, such that it is not reported as an unavailable model.

## Superseded acceptance criteria

None.

## Changed files

None. `src/static/app.js` and `src/services/llm.py` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

Two acceptance-only tasks. No source file changes. The order only fixes which is checked first.

Task order: T1 (src/static/app.js) -> T2 (src/services/llm.py)

## Coder briefs (verbatim)

### T1 — src/static/app.js

No source edits (no_edit file). This task owns the acceptance signal that a message that is too long says so and is kept.

### T2 — src/services/llm.py

No source edits (no_edit file). This task owns the acceptance signal that an empty reply is reported as no answer.

## Test-to-file mapping

* `tests/test_ui_answers.py::test_too_long_message_says_so_and_is_kept` -> `src/static/app.js`
* `tests/test_llm_service.py::TestM3StreamReplyCarried::test_empty_stream_yields_error_not_done` -> `src/services/llm.py`
