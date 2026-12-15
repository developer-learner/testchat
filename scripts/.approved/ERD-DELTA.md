# ERD-DELTA v147 — Refresh model list when opening the model picker

Opening `model-select` (`mousedown` or `focus` when enabled) triggers a single deduplicated `GET /api/v1/models` refresh so models newly loaded in Vortex appear without reloading the page. When the returned `(models, router)` payload is identical to the currently rendered dropdown, `populateModelOptions` skips rebuilding `modelSelect.innerHTML` so an open native menu is not disrupted. Stale out-of-order responses are ignored via a monotonic sequence counter; explicit `Catalog.refreshModels()` calls always issue a fresh fetch.

## Changed acceptance criteria

- AC-263: WHEN the user opens the model picker (`model-select`) after initial history has loaded, Testchat SHALL re-fetch `/api/v1/models` and update the dropdown options with any newly ready or changed models while preserving the active conversation's selection rules.

## Superseded acceptance criteria

None.

## Changed files

- `src/static/catalog.js` — EDIT

## Test-to-file mapping

* `tests/test_ui_model_refresh.py::test_opening_model_picker_refreshes_models` -> `src/static/catalog.js`

## Task DAG

Task order: T1 (src/static/catalog.js)

## Coder briefs (verbatim)

### T1 — src/static/catalog.js (replaces)

Reply with exactly these 4 SEARCH/REPLACE blocks for src/static/catalog.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
  function fetchModels() {
    return fetch('/api/v1/models')
=======
  let fetchInFlight = null;
  let fetchSeq = 0;
  let lastCatalogKey = null;

  function fetchModels() {
    const seq = ++fetchSeq;
    const req = fetch('/api/v1/models')
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
        populateModelOptions(models, router);
        return models;
      })
      .catch(function () {
        modelSelect.innerHTML = '<option value="">Failed to load models</option>';
        if (manageInVortex) manageInVortex.setAttribute('aria-disabled', 'true');
        pollStatus();
        return [];
      });
  }
=======
        if (seq !== fetchSeq) return models;
        populateModelOptions(models, router);
        return models;
      })
      .catch(function () {
        if (seq !== fetchSeq) return [];
        lastCatalogKey = null;
        modelSelect.innerHTML = '<option value="">Failed to load models</option>';
        if (manageInVortex) manageInVortex.setAttribute('aria-disabled', 'true');
        pollStatus();
        return [];
      })
      .finally(function () {
        if (fetchInFlight === req) fetchInFlight = null;
      });
    fetchInFlight = req;
    return req;
  }
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
  function populateModelOptions(models, router) {
    modelSelect.innerHTML = '';
=======
  function populateModelOptions(models, router) {
    const key = JSON.stringify({ models: models, router: router });
    if (key === lastCatalogKey && modelSelect.options.length > 0) return;
    lastCatalogKey = key;
    modelSelect.innerHTML = '';
>>>>>>> REPLACE
```
```
<<<<<<< SEARCH
  function refreshModels() {
    return fetchModels();
  }
=======
  function refreshModels() {
    return fetchModels();
  }

  function refreshOnOpen() {
    if (modelSelect.disabled || fetchInFlight) return;
    fetchModels();
  }

  modelSelect.addEventListener('mousedown', refreshOnOpen);
  modelSelect.addEventListener('focus', refreshOnOpen);
>>>>>>> REPLACE
```
