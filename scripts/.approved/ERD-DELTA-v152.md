# ERD-DELTA v152 — Context limit before the first reply (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-22. No coder work.

`models.context_limits` reads every known size from Vortex's `/api/catalog` in one call; `chat.py` uses it for the reply's `usage` event and `GET /api/v1/context-sizes` returns it. `catalog.js` asks for the sizes after the model list has been shown, because Vortex answers one request at a time and asking inside the list doubled its time from 0.4 to 0.8 seconds. `context-use.js` keeps the sizes and shows the picked model's before the first count.

Host check `browser`: run the frozen UI suite on the Mac.

## Changed acceptance criteria

- AC-305: WHEN the browser asks for `GET /api/v1/context-sizes`, Testchat SHALL return the context size of every model Vortex knows it for, such that models without a known size are left out, and IF Vortex is not set up or cannot say, the list SHALL be empty.
- AC-306: WHILE the open chat has no messages and the picked model's context size is known, Testchat SHALL show the readout as `Context 0/size (0%)`, or `Context 0%` where there is no room, such that picking another model shows that model's size, and nothing where it is not known.
- AC-307: WHILE the open chat has messages but no count, Testchat SHALL show only the size, as `Context –/size`, such that a chat of unknown length, or one whose first reply failed, is never shown as empty.
- AC-308: Testchat SHALL list the models without waiting for the context sizes, such that a slow answer about sizes never delays choosing a model.

## Superseded acceptance criteria

- AC-301: superseded by AC-307 where it says a chat without a count shows none. The rest stands.

## Changed files

None. `src/api/models.py`, `src/static/catalog.js`, `src/static/context-use.js` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_context_use.py::test_sizes_list_only_models_with_a_known_size` -> `src/api/models.py`
* `tests/test_context_use.py::test_sizes_are_empty_when_vortex_cannot_say` -> `src/api/models.py`
* `tests/test_context_use.py::test_sizes_are_empty_without_vortex` -> `src/api/models.py`
* `tests/test_ui_context_use.py::test_new_chat_starts_at_zero` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_uncounted_chat_shows_only_the_limit` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_failed_first_reply_is_not_shown_as_empty` -> `src/static/context-use.js`
* `tests/test_ui_context_use.py::test_picker_does_not_wait_for_the_sizes` -> `src/static/catalog.js`
