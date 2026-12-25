# ERD-DELTA v155 — Faster model list (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-25. No coder work.

`GET /api/v1/models` called `list_models` and then `router_status`, and each asked Vortex for `/v1/models`. Vortex answers one request at a time and takes from 0.3 to several seconds, so the wait was doubled. `models_and_router` reads the models and the router state from one answer. `list_models`, `router_models` and `router_status` keep their behavior.

## Changed acceptance criteria

- AC-328: WHEN the browser asks for `GET /api/v1/models`, Testchat SHALL send Vortex one request and take both the ready models and `router.reachable` from its answer, such that the wait is one Vortex answer long and the list never disagrees with the state shown beside it.

## Superseded acceptance criteria

None.

## Changed files

None. `src/services/models.py` is carried acceptance-only (no_edit) to own the test's pin.

## Task DAG

One acceptance-only task, T1. No source file changes.

## Coder briefs (verbatim)

### T1 — src/services/models.py

No source edits (no_edit file). This task owns the acceptance signal that one model list costs one request to Vortex.

## Test-to-file mapping

* `tests/test_vortex_cutover.py::test_model_list_asks_vortex_once` -> `src/services/models.py`
