# ERD-DELTA v145 — UI tests wait for history to load before picking a model

Freeze context: a test-only recut (2026-12-13). No product behaviour changes,
no acceptance criterion changes, no coder work.

`tests/test_ui_vortex_identity.py::test_same_name_new_variant_is_not_consent`
failed in CI (run 49133489030, attempt 1) and
`test_switch_threads_restores_pin` failed on a host run under `pytest -n 4`.
Cause: the tests picked a model before the page's first
`GET /api/v1/threads` had loaded the saved history. Until then the page has
no active thread, so the choice is recorded for no thread. Loading the history
then restores the thread's earlier choice, and the assertion sees the
"Model unavailable" placeholder. With that GET delayed by 1 s in the browser,
the two vortex-identity tests and three `tests/test_ui.py` tests fail every
run; with the wait below they all pass.

## Design

- `tests/conftest.py` gains a `hydrated` fixture. It returns a function that
  waits for the first `thread-item` row. The sidebar draws those rows only
  once the history has loaded (or once the new thread created for an empty
  history exists), so a row's presence marks the page as ready. The fixture
  uses only `page.get_by_test_id`; conftest still imports no playwright.
- Every test that picks a model right after `page.goto` / `page.reload`
  requests `hydrated` and calls it after each load, before touching the
  model picker. Each assertion is unchanged.
- Tests that pick a model only after a completed send are already past
  hydration and are not touched.
- `tests/test_attachment_integration.py::test_extraction_runs_at_most_four_at_once`
  called `asyncio.run()` on the main thread. Run in one process after any
  browser test (Playwright's sync API leaves an event loop running there), it
  raised `RuntimeError: asyncio.run() cannot be called from a running event
  loop`. This failed the v145 verdict run in suite order, and reproduces on
  `main` with `pytest tests/test_ui.py tests/test_attachment_integration.py`.
  The burst now runs on a one-worker thread pool; its assertions are
  unchanged.

## Changed acceptance criteria

None. AC-48, AC-152, AC-168, AC-219..AC-223, AC-242 and the per-thread model ACs keep
their text; only the tests' setup waits change.

## Superseded acceptance criteria

None.

## Changed files

None. `src/static/catalog.js`, `src/static/app.js` and `src/api/chat.py` are
carried acceptance-only (no_edit) to own the recut tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_ui_vortex_identity.py::test_show_identity_and_require_choice` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_disappears_and_returns` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_same_name_new_variant_is_not_consent` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_switch_threads_restores_pin` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_send_exact_choice_and_pause_on_conflict` -> `src/static/app.js`
* `tests/test_ui.py::test_thread_model_selection_persists_across_reload_without_send` -> `src/static/catalog.js`
* `tests/test_ui.py::test_stop_button_keeps_partial_reply` -> `src/static/app.js`
* `tests/test_ui.py::test_message_input_shift_enter_inserts_newline_without_sending` -> `src/static/app.js`
* `tests/test_ui.py::test_message_input_plain_enter_sends` -> `src/static/app.js`
* `tests/test_ui.py::test_message_input_ctrl_enter_does_not_send` -> `src/static/app.js`
* `tests/test_ui.py::test_message_input_cmd_enter_does_not_send` -> `src/static/app.js`
* `tests/test_vortex_cutover.py::test_vortex_group_and_manage_disabled_when_unreachable` -> `src/static/catalog.js`
* `tests/test_vortex_cutover.py::test_active_model_source_indicator` -> `src/static/catalog.js`
* `tests/test_attachment_integration.py::test_extraction_runs_at_most_four_at_once` -> `src/api/chat.py`
