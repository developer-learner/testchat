# ERD-DELTA v132 — Vortex client identity

## Changed acceptance criteria

- AC-213: WHEN Vortex reports models, discovery SHALL preserve identity, display name, quantization, engine and runtime in the deduplicated ready list.
- AC-214: WHEN a client lists models, the API SHALL expose the supplied model details and preserve legacy entries.
- AC-215: WHEN calling Vortex with a selected identity, the stream service SHALL send its raw value in the X-Vortex-Model-Identity header only.
- AC-216: WHEN an identity matches a ready model, chat SHALL use that exact Vortex model with the same identity.
- AC-217: IF a supplied identity is empty, stale or unavailable, chat SHALL reject the request with 409 model_changed before any inference, with no fallback.
- AC-218: IF Vortex rejects a pinned request with 404 or 409 after discovery, Testchat SHALL emit a single Model unavailable error without retrying.
- AC-219: WHEN there are multiple ready choices including an identified Vortex model on a fresh conversation, the picker SHALL present model details and wait for explicit choice.
- AC-220: WHEN a selected model disappears, the conversation SHALL remain paused across refresh and reload until the original selection returns or the user chooses another model.
- AC-221: IF the same public id now points to another identity, the picker SHALL require a deliberate fresh selection even across page reload.
- AC-222: WHEN switching between conversations, Testchat SHALL restore each conversation’s own identity or its paused state independently.
- AC-223: WHEN sending, the browser SHALL supply the selected identity and pause with an actionable message on a stale selection.

## Superseded acceptance criteria

None. AC-178 and AC-182 govern unpinned calls. The extension is opt-in.

## Changed files

- `src/services/models.py` — EDIT
- `src/api/models.py` — EDIT
- `src/services/llm.py` — EDIT
- `src/api/chat.py` — EDIT
- `src/static/catalog.js` — EDIT
- `src/static/threads.js` — EDIT
- `src/static/app.js` — EDIT

## Test-to-file mapping

* `tests/test_chat_model_routing.py::test_chat_invalid_model_type_is_422` -> `src/api/chat.py`
* `tests/test_chat_model_routing.py::test_chat_routes_to_lmstudio_and_passes_model` -> `src/api/chat.py`
* `tests/test_live_fix_regressions.py::test_stream_skips_a_chunk_without_choices` -> `src/services/llm.py`
* `tests/test_models_api.py::test_list_models_degrades_when_lmstudio_unreachable` -> `src/api/models.py`
* `tests/test_models_service.py::test_list_models_returns_empty_on_exception` -> `src/services/models.py`

* `tests/test_vortex_identity.py::test_discover_descriptor` -> `src/services/models.py`
* `tests/test_vortex_identity.py::test_public_model_response` -> `src/api/models.py`
* `tests/test_vortex_identity.py::test_stream_sends_identity_header` -> `src/services/llm.py`
* `tests/test_vortex_identity.py::test_chat_matching_pin` -> `src/api/chat.py`
* `tests/test_vortex_identity.py::test_never_fall_back_or_send_stale_selection` -> `src/api/chat.py`
* `tests/test_vortex_identity.py::test_changed_after_probe` -> `src/api/chat.py`
* `tests/test_ui_vortex_identity.py::test_show_identity_and_require_choice` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_disappears_and_returns` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_same_name_new_variant_is_not_consent` -> `src/static/catalog.js`
* `tests/test_ui_vortex_identity.py::test_switch_threads_restores_pin` -> `src/static/threads.js`
* `tests/test_ui_vortex_identity.py::test_send_exact_choice_and_pause_on_conflict` -> `src/static/app.js`

## Task DAG

Task order: T1 (src/services/models.py) -> T2 (src/api/models.py) -> T3 (src/services/llm.py) -> T4 (src/api/chat.py) -> T5 (src/static/catalog.js) -> T6 (src/static/threads.js) -> T7 (src/static/app.js)

`src/api/models.py` depends on `src/services/models.py`
`src/services/llm.py` depends on `src/api/models.py`
`src/api/chat.py` depends on `src/services/llm.py`
`src/static/catalog.js` depends on `src/api/chat.py`
`src/static/threads.js` depends on `src/static/catalog.js`
`src/static/app.js` depends on `src/static/threads.js`

## Coder briefs (verbatim)

### T1 — src/services/models.py (replaces)

Update router_models in src/services/models.py. Keep id-based deduplication and order. For each Vortex row include identity, display_name, quant, engine and runtime when present alongside id and source router. Retain the exact two-key shape for old rows. Keep all LM Studio and reachability behavior. Verify mentally one row with metadata followed by an old id-only row.

### T2 — src/api/models.py (replaces)

In src/api/models.py extend ModelInfo with nullable string fields identity, display_name, quant, engine, runtime each defaulting to None. Pass discovery metadata through GET /api/v1/models for router entries, preserving id, source and the existing router status. Keep legacy responses compatible. Check mentally that each of the five supplied fields survives serialization.

### T3 — src/services/llm.py (replaces)

In src/services/llm.py append optional keyword parameter model_identity: str | None = None to stream_reply. If supplied, set X-Vortex-Model-Identity in the outgoing HTTP request headers to this raw string. The JSON body stays unchanged. When this pinned request receives HTTP 409 or 404, emit the existing error tuple with the explicit message "Model unavailable. Reload it or select another model." and end the generator. Keep existing handling for unpinned calls and other failures. Self-review existing HTTP transport call, payload, header placement and error handling.

### T4 — src/api/chat.py (replaces)

In src/api/chat.py add optional model_identity (StrictStr or None, default None) to ChatRequest. For any non-None identity (even empty), require a nonempty identity and a current router_models() row from models_mod matching both the requested model id and identical identity string, else raise HTTPException 409 detail model_changed before starting a stream, searching or calling an engine. Always use the router chat endpoint for matches. Pass the exact raw string as model_identity keyword to stream_reply only for a pinned request. Preserve existing call signature when absent for legacy clients. Forward the explicit error tuple message for a pinned model change as a single SSE error. Preserve streaming and existing nonblocking preflight execution. Verify imports are sorted and there is no fallback from a pinned request.

### T5 — src/static/catalog.js (replaces)

In src/static/catalog.js keep both groups and exact model option values. Label identity-bearing router options with display_name (fallback id), quant, engine and runtime, set option.dataset.identity to the raw identity. Track {id,identity} per TC.activeThreadId in localStorage, separate from the legacy id map. Explicit selection updates both stores, clearing the identity pin on explicit local selection. Use the same restoration policy when populating, refreshing or switching: only restore a pinned pair when BOTH id and identity match a loaded option in an enabled group. Otherwise retain pin, leave an enabled picker on an empty-value placeholder saying "Model unavailable — select a model", never substitute another model or overwrite the thread choice. If the exact pair returns restore it. For a new unbound thread with identity-bearing models choose and persist a sole ready choice, or show Select model... if multiple options. Keep existing defaults for legacy lists. For a prior stored bare id that now has an identity require explicit confirmation. Expose window.Catalog.restoreSelection() to apply this policy to current options after thread changes. Ensure refreshModels returns its fetch promise. Keep pollStatus and disabled Send state in sync. Verify mentally selection after unload, variant change and reload. Never call restore recursively.

### T6 — src/static/threads.js (replaces)

In src/static/threads.js make thread creation and switching honor the per-thread identity selection in window.Catalog.restoreSelection(). After setting the new active thread id and the existing picker synchronization, invoke that method when available so its decision is final. A new thread with multiple identity-bearing choices starts with an empty selection, not a copied model choice. Restore each returning thread's own selection even if a replacement reused the same id. Preserve the existing behavior for legacy options, persistence and the draft. Verify mentally choosing different models in two threads and switching back when the first model changed.

### T7 — src/static/app.js (replaces)

In src/static/app.js when sending with a selected option whose dataset.identity is present, add that exact raw string as bodyObj.model_identity alongside bodyObj.model. For HTTP 409 model_changed show a visible error bubble "Model unavailable. Reload it or select another model." and refresh via window.Catalog.refreshModels(), keeping the transcript and ending the send cleanly. Also refresh on SSE errors reporting Model unavailable. While the picker has empty value Send stays disabled and Enter preserves the draft, including after error cleanup. Keep existing unpinned send and Stop behavior. Check mentally the outgoing JSON, refresh and error path. Ensure the status bar uses the selected model's visible description for a pinned choice.
