# Archived: testchat's local model loader (retired in spec v129, 2026-12-02)

Testchat used to start, stop and monitor local model servers itself
("script models": nemotron and three DeepSeek variants). Since the Vortex
cutover (T9, v126) Vortex owns model lifecycle, so this code was retired.
CEO decision 2026-12-02: delete it, keep it recoverable from git.

## Where the code is

Git tag **`archive/local-loader`** → commit `c6b9185` (main just before the
retirement). It has the loader fully intact and the suite green.

## What was removed

| Area | Removed |
|------|---------|
| `src/services/models.py` | `SCRIPT_MODELS` registry and per-model constants; process spawn / ready-probe / terminate (`load_script_model`, `unload_script_model`); port→PID discovery and identification (`_find_listening_pid`, `_pid_is_model_server`, sidecar records in `data/model-sidecars/`); `list_model_catalog`; nemotron helpers. `psutil` dependency. |
| `src/api/models.py` | `GET /api/v1/models/catalog`; `POST /api/v1/script-models/{id}/load` and `/unload`; `POST /api/v1/nemotron/load` and `/unload`; their response schemas; same-origin guard. |
| `src/api/chat.py` | Routing of script-model ids to their own endpoints, and the 422 "model not loaded" rejection. |
| `src/api/status.py` | Per-model RSS rows, `nemotron_*` fields, `loadable_gb` estimate. |
| `src/static/app.js` | Status-strip segments for model RSS and loadable memory. |
| `scripts/` | `run-server-0731-q2.sh`, `run-server-0731-ud.sh` launchers. |
| Tests | `test_model_lifecycle.py`, `test_nemotron_config.py`, and 40 loader tests in other files (see `scripts/.approved/ERD-DELTA-v129.md`). |
| ACs superseded | AC-5, AC-6, AC-9..12, AC-60, AC-61, AC-102..106, AC-149..151, AC-163..165, AC-176 (catalog half), AC-207. |

The UI controls (load prompt, Eject, unload modal) were removed earlier, in
T9 (v123..v126).

## Restoring it

Copying files back is not enough — the loader was woven into routing,
status and the picker, and its tests and ACs were retired through the
frozen spec. Restoring is a milestone:

1. Inspect the archived files:
   ```bash
   git show archive/local-loader:src/services/models.py
   ```
2. Bring them back as a starting point:
   ```bash
   git checkout archive/local-loader -- src/services/models.py src/api/models.py src/api/chat.py src/api/status.py
   ```
3. Reconcile with everything that changed since (router seams, Vortex picker,
   status payload), re-add `psutil` to `requirements.txt`, and restore the
   tests and ACs through a TPM refreeze. `tests/test_loader_retired.py` pins
   the retirement and will need to be superseded.
