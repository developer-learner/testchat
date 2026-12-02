# ERD-DELTA v129 — Local model loader retired (Vortex owns lifecycle)

Freeze context: since T9 (v126) the browser exposes no model-lifecycle
control, and the CEO reports Vortex serves every model in use. The backend
that can still spawn, discover and kill model-server processes is retired.
CEO decisions 2026-12-02: delete (not a switchable module); the last
loader-bearing commit is kept as the git tag `archive/local-loader`
(`c6b9185`); no in-app fallback model source. Retained: LM Studio discovery
via `LLM_ENDPOINT`, the Vortex ready set (`VORTEX_URL`), chat routing, the
status strip RAM readout.

Seat note: the CEO assigned the TPM seat to the conductor LLM for this
milestone, which had already read `src/` — INV-1 independence (tests authored
without seeing the implementation) is knowingly waived for v129. Routing: the
build is a deterministic deletion with an exact oracle, so it lands as a
D-132 direct fix rather than an orchestrate run; the briefs below are the
complete specification of each file's change either way.

## Design (by file)

- `src/services/models.py` — delete the script-model registry and every
  process-lifecycle helper: `SCRIPT_MODELS`, the `NEMOTRON_*` / `DEEPSEEK_*`
  constants, `SCRIPT_MODEL_TERMINATE_GRACE_SECONDS`, `_find_listening_pid`,
  `_terminate_pid`, `_pid_is_model_server`, the sidecar helpers,
  `_script_processes`, `_nemotron_process`, `_load_lock`, `_synchronized`,
  `get_script_model`, `_sync_nemotron_alias`, `_get_process`, `_set_process`,
  `_responds_ready`, `is_script_model_loaded`, `_terminate_process`,
  `load_script_model`, `unload_script_model`, `list_model_catalog`,
  `is_nemotron_loaded`, `load_nemotron`, `unload_nemotron`. `list_models()`
  keeps the LM Studio block and `router_models()`; the script-model loop is
  removed. The router seams are unchanged. The `psutil` import goes.
- `src/api/models.py` — keep `GET /api/v1/models` (`ModelInfo`,
  `RouterStatus`, `ModelsListResponse`). Delete the catalog route,
  `CatalogEntry` and its list schema, the script-model and nemotron
  load/unload routes, their response schemas and aliases, `_load_response`,
  `_unload_response`, and `_require_same_origin` (no remaining caller).
  `ModelInfo.source` narrows to `Literal["lmstudio", "router"]`.
- `src/api/chat.py` — delete the script-model branch (lookup, 422 when not
  loaded, script endpoint override). Routing becomes: router-ready model →
  router endpoint; anything else → default path.
- `src/api/status.py` — delete the per-model RSS and loadable estimate
  (`_script_model_rss_gb`, `_nemotron_rss_gb`, `_loadable_gb`); the payload is
  `ram_used_gb`, `ram_total_gb`, `web_configured`.
- `src/static/app.js` — the status-strip renderer drops the per-model RSS,
  nemotron and loadable segments; it shows `RAM used/total GB`.

Out of the coder lane, same change set: `psutil` leaves `requirements.txt` if
nothing else imports it; `scripts/run-server-0731-*.sh` (loader launchers)
are deleted; `docs/archive/local-loader.md` records the removal and restore
command.

## Changed acceptance criteria

- **AC-208 (new):** no lifecycle or catalog route is served.
- **AC-209 (new):** the model list holds only `lmstudio` / `router` sources;
  `ModelInfo` rejects others.
- **AC-210 (new):** a former script-model id routes like any other id — no
  pre-stream 422.
- **AC-211 (new):** status reports RAM + `web_configured`, no script-model
  fields.
- **AC-212 (new):** the model service exposes no process-lifecycle symbol.
- **AC-205 (amended):** the non-blocking pre-stream check is now the router
  probe (test rewritten onto `is_router_model`).

## Superseded acceptance criteria

- **AC-5, AC-6** (load idempotent / load deadline) — loader retired.
- **AC-9 … AC-12** (M5 nemotron / script-model chat routing and the
  not-loaded 422) — superseded by AC-210.
- **AC-60, AC-61** (loadable-memory estimate) — superseded by AC-211.
- **AC-102 … AC-106** (process-lifecycle outcomes and failure paths) —
  loader retired.
- **AC-149 … AC-151** (deepseek-0731 registry entry and its schema sources)
  — superseded by AC-209 / AC-212.
- **AC-163 … AC-165** (unidentified-listener refusal, sidecar
  identification, non-blocking load) — loader retired.
- **AC-176, catalog half** ("router models never in the catalog") — the
  catalog route is retired (AC-208); the list half stands.
- **AC-207** (RAM readout finds an external script-model server by port) —
  superseded by AC-211.

Retired test files: `tests/test_model_lifecycle.py`,
`tests/test_nemotron_config.py` (REMOVED). Retired functions: 16 in
`tests/test_models_api.py`, 17 in `tests/test_models_service.py`, 4 in
`tests/test_chat_model_routing.py`, 1 each in
`tests/test_live_fix_regressions.py` (AC-207), `tests/test_router_route.py`
(catalog) and `tests/test_status_api.py` (loadable). UI tests that stub
`/api/v1/models/catalog` with `page.route` are unchanged: an unused stub is
inert once the page stops fetching the catalog.

## Changed files

- `src/services/models.py` — loader deleted; `list_models` loses the
  script-model loop.
- `src/api/models.py` — lifecycle/catalog routes and schemas deleted;
  `ModelInfo.source` narrowed.
- `src/api/chat.py` — script-model routing branch deleted.
- `src/api/status.py` — script-model status fields deleted.
- `src/static/app.js` — status strip renders RAM only.

## Coder briefs (verbatim)

### T1 — src/services/models.py (delete the loader)

Edit only `src/services/models.py`. Delete these module-level names and their definitions: every `NEMOTRON_*` and `DEEPSEEK_*` constant, `SCRIPT_MODEL_TERMINATE_GRACE_SECONDS`, `_find_listening_pid`, `_terminate_pid`, `_pid_is_model_server`, `_SIDECAR_DIR` and every sidecar helper (`_sidecar_path`, `_write_sidecar`, `_read_sidecar`, `_remove_sidecar`, `_sidecar_identifies` and their constants), `SCRIPT_MODELS`, `_script_processes`, `_nemotron_process`, `_load_lock`, `_F`, `_synchronized`, `get_script_model`, `_sync_nemotron_alias`, `_get_process`, `_set_process`, `_responds_ready`, `is_script_model_loaded`, `_terminate_process`, `load_script_model`, `unload_script_model`, `list_model_catalog`, `is_nemotron_loaded`, `load_nemotron`, `unload_nemotron`. In `list_models()` delete the final loop over `SCRIPT_MODELS`; keep the LM Studio block and `models.extend(router_models())`. Keep `_router_base_url`, `is_router_configured`, `router_chat_endpoint`, `_router_probe`, `router_models`, `is_router_model`, `router_status` unchanged. Remove imports left unused (`psutil`, `signal`, `subprocess`, `threading`, `time`, `functools`, `json`, `Callable`, `TypeVar`, `urlparse` as applicable). Update the module docstring to "Model discovery: LM Studio list and the Vortex ready set." Self-verify: `ruff check` and `mypy --explicit-package-bases` pass; none of the deleted names remains in the file.

### T2 — src/api/models.py (delete lifecycle routes)

Edit only `src/api/models.py`. Keep `ModelInfo`, `RouterStatus`, `ModelsListResponse` and the `GET /models` route. Change `ModelInfo.source` to `Literal["lmstudio", "router"]`. Delete the `GET /models/catalog` route, `CatalogEntry` and its response model, both `/script-models/{model_id}/load|unload` routes, both `/nemotron/load|unload` routes, `ScriptModelLoadResponse`, `ScriptModelUnloadResponse`, `NemotronLoadResponse`, `NemotronUnloadResponse`, `_load_response`, `_unload_response`, `_require_same_origin`, and imports left unused. Self-verify: `app.openapi()["paths"]` lists `/api/v1/models` and none of the deleted paths; ruff and mypy pass.

### T3 — src/api/chat.py (delete script-model routing)

Edit only `src/api/chat.py`. In `chat()`, delete the `get_script_model` lookup, the `is_script_model_loaded` check with its 422 `HTTPException`, and the script endpoint override. The remaining routing is: `if request.model and models_mod.is_router_configured() and models_mod.is_router_model(request.model): endpoint_override = models_mod.router_chat_endpoint()`. Remove the `get_script_model, is_script_model_loaded` import and `HTTPException` if unused; keep the comments about the sync handler accurate (the blocking check is the router probe). Self-verify: a chat naming `nemotron` with no router returns 200 with `endpoint_override=None`.

### T4 — src/api/status.py (RAM only)

Edit only `src/api/status.py`. Delete `_script_model_rss_gb`, `_nemotron_rss_gb`, `_loadable_gb` and the `models_service` import. `get_status()` returns exactly `{"ram_used_gb": ..., "ram_total_gb": ..., "web_configured": websearch.is_configured()}` with the existing rounding. Keep `_ram_totals` unchanged. Self-verify: no `nemotron`, `loadable` or `rss` remains; ruff and mypy pass.

### T5 — src/static/app.js (status strip)

Edit only `src/static/app.js`. In the status-poll renderer, delete the `d.models` loop, the `d.nemotron_loaded` branch and the `d.loadable_gb` branch, so the strip text is `'RAM ' + d.ram_used_gb + '/' + d.ram_total_gb + ' GB'`. Fix the nearby comment that mentions an unloaded script model so it no longer refers to script models. Self-verify: `grep -n 'loadable_gb\|nemotron\|rss_gb' src/static/app.js` prints nothing.

## Task DAG

`src/api/models.py` depends on `src/services/models.py`
`src/api/chat.py` depends on `src/services/models.py`
`src/api/status.py` depends on `src/services/models.py`

Task order: T1 (src/services/models.py) -> T2 (src/api/models.py) -> T3 (src/api/chat.py) -> T4 (src/api/status.py) -> T5 (src/static/app.js)

## Test-to-file mapping

(Carried tests modified in this delta: the three LM Studio list tests now
use a URL-scoped `httpx.get` fake (S6), and the router list test drops its
`is_script_model_loaded` monkeypatch.)

* `tests/test_loader_retired.py::test_retired_lifecycle_route_is_not_served`
  -> `src/api/models.py`
* `tests/test_loader_retired.py::test_list_models_never_lists_a_script_model`
  -> `src/services/models.py`
* `tests/test_loader_retired.py::test_model_info_rejects_a_script_model_source`
  -> `src/api/models.py`
* `tests/test_loader_retired.py::test_model_info_accepts_lmstudio_and_router_sources`
  -> `src/api/models.py`
* `tests/test_loader_retired.py::test_chat_with_a_former_script_model_id_takes_the_default_path`
  -> `src/api/chat.py`
* `tests/test_loader_retired.py::test_status_has_no_script_model_fields`
  -> `src/api/status.py`
* `tests/test_loader_retired.py::test_model_service_has_no_lifecycle_symbol`
  -> `src/services/models.py`
* `tests/test_live_fix_regressions.py::test_chat_precheck_does_not_stall_other_requests`
  -> `src/api/chat.py`
* `tests/test_status_api.py::test_status_existing_fields_survive`
  -> `src/api/status.py`
* `tests/test_models_api.py::test_list_models_includes_lmstudio_loaded_instances`
  -> `src/api/models.py`
* `tests/test_models_service.py::test_list_models_includes_lmstudio_loaded_instances`
  -> `src/services/models.py`
* `tests/test_models_service.py::test_list_models_returns_empty_on_non_2xx`
  -> `src/services/models.py`
* `tests/test_router_route.py::test_router_models_included_in_list_models`
  -> `src/services/models.py`
