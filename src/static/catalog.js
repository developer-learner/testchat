// Catalog — T9 ready-only grouped model picker. Fetches /api/v1/models,
// populates a grouped <select> (Vortex shared primary / Local fallback),
// and persists per-thread model selection with identity pinning.
//
// Kept out of app.js so app.js can stay focused on chat/streaming. Depends
// on window.TC (from threads.js), calls window.App.pollStatus and
// window.App.appendBubble lazily (defined in app.js, which loads AFTER).
window.Catalog = (function () {
  const TC = window.TC;

  const IDENTITY_STORE_KEY = 'testchat-thread-model-identity';

  function readIdentityStore() {
    try { return JSON.parse(localStorage.getItem(IDENTITY_STORE_KEY)) || {}; }
    catch (e) { return {}; }
  }

  function storeIdentityModel(threadId, model, identity) {
    if (threadId == null) return;
    try {
      const map = readIdentityStore();
      if (model && identity) { map[String(threadId)] = { id: model, identity }; } else { delete map[String(threadId)]; }
      localStorage.setItem(IDENTITY_STORE_KEY, JSON.stringify(map));
    } catch (e) { /* private mode / quota */ }
  }

  function storedIdentityModel(threadId) {
    if (threadId == null) return null;
    return readIdentityStore()[String(threadId)] || null;
  }


  // P2-8: per-thread model selection, persisted client-side. The server also
  // stores thread.model, but only once a send/create/rename/delete PUTs the
  // thread — a bare model switch (no send) was lost on reload. This
  // localStorage map (threadId -> modelId) records every selection immediately
  // and is the authority when restoring the active thread's model on reload.
  const THREAD_MODEL_STORE_KEY = 'testchat-thread-models';

  function readThreadModelStore() {
    try { return JSON.parse(localStorage.getItem(THREAD_MODEL_STORE_KEY)) || {}; }
    catch (e) { return {}; }
  }

  function storeThreadModel(threadId, model) {
    if (threadId == null) return;
    try {
      const map = readThreadModelStore();
      if (model) { map[String(threadId)] = model; } else { delete map[String(threadId)]; }
      localStorage.setItem(THREAD_MODEL_STORE_KEY, JSON.stringify(map));
    } catch (e) { /* private mode / quota — best-effort; server persistence still applies */ }
  }

  function storedThreadModel(threadId) {
    if (threadId == null) return '';
    return readThreadModelStore()[String(threadId)] || '';
  }

  const modelSelect = document.getElementById('model-select');
  const manageInVortex = document.getElementById('manage-in-vortex');

  function appendBubble(text, type) {
    if (window.App && window.App.appendBubble) {
      window.App.appendBubble(text, type);
    }
  }

  function pollStatus() {
    if (window.App && window.App.pollStatus) window.App.pollStatus();
    if (window.ContextUse) window.ContextUse.refresh();   // the limit belongs to the picked model
  }

  let fetchInFlight = null;
  let fetchSeq = 0;
  let lastCatalogKey = null;

  function fetchModels() {
    const seq = ++fetchSeq;
    const req = fetch('/api/v1/models')
      .then(function (r) {
        if (!r.ok) throw new Error('Failed to fetch models');
        return r.json();
      })
      .then(function (data) {
        var models = data.models || [];
        var router = data.router || { configured: false, reachable: false };
        if (seq !== fetchSeq) return models;
        populateModelOptions(models, router);
        if (window.ContextUse) window.ContextUse.loadSizes();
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

  function findOptionByIdentity(id, identity) {
    const opts = modelSelect.querySelectorAll('option');
    for (let o = 0; o < opts.length; o++) {
      if (opts[o].value === id && opts[o].dataset.identity === identity) {
        const grp = opts[o].parentElement;
        if (grp && grp.tagName === 'OPTGROUP' && grp.disabled) return null;
        return opts[o];
      }
    }
    return null;
  }

  function findOptionById(id) {
    const opts = modelSelect.querySelectorAll('option');
    for (let o = 0; o < opts.length; o++) {
      if (opts[o].value === id) {
        const grp = opts[o].parentElement;
        if (grp && grp.tagName === 'OPTGROUP' && grp.disabled) return null;
        return opts[o];
      }
    }
    return null;
  }

  function getEnabledOptions() {
    const opts = modelSelect.querySelectorAll('option');
    const result = [];
    for (let o = 0; o < opts.length; o++) {
      const grp = opts[o].parentElement;
      if (grp && grp.tagName === 'OPTGROUP' && grp.disabled) continue;
      if (opts[o].value && opts[o].dataset.loaded === "true") result.push(opts[o]);
    }
    return result;
  }

  function setPlaceholder(text) {
    const existing = modelSelect.querySelector('option[value=""]');
    if (existing) existing.remove();
    const ph = document.createElement('option');
    ph.disabled = true;
    ph.value = '';
    ph.textContent = text;
    modelSelect.insertBefore(ph, modelSelect.firstChild);
    modelSelect.value = '';
  }

  function buildLabel(m) {
    const parts = ['\uD83D\uDFE2'];
    const name = m.display_name || m.id;
    parts.push(name);
    if (m.quant) parts.push(m.quant);
    if (m.engine) parts.push(m.engine);
    if (m.runtime && m.runtime !== m.engine) parts.push(m.runtime);
    return parts.join(' \u00B7 ');
  }

  function populateModelOptions(models, router) {
    const key = JSON.stringify({ models: models, router: router });
    if (key === lastCatalogKey && modelSelect.options.length > 0) return;
    lastCatalogKey = key;
    modelSelect.innerHTML = '';

    // Partition by source === 'router'.
    const routerModels = [];
    const localModels = [];
    const pictureModels = models.filter(function (m) { return m.source === 'image'; });
    for (let i = 0; i < models.length; i++) {
      if (models[i].source === 'router') {
        routerModels.push(models[i]);
      } else if (models[i].source !== 'image') {
        localModels.push(models[i]);
      }
    }

    // Vortex group: 'Vortex \u00B7 shared \u00B7 primary' first.
    const vortexGroup = document.createElement('optgroup');
    vortexGroup.label = 'Vortex \u00B7 shared \u00B7 primary';
    if (router.configured || routerModels.length) {
      if (!router.reachable) {
        vortexGroup.disabled = true;
      }
      for (let r = 0; r < routerModels.length; r++) {
        const ro = document.createElement('option');
        ro.value = routerModels[r].id;
        ro.textContent = buildLabel(routerModels[r]);
        ro.dataset.loaded = router.reachable ? 'true' : 'false';
        if (routerModels[r].identity) {
          ro.dataset.identity = routerModels[r].identity;
        }
        vortexGroup.appendChild(ro);
      }
      modelSelect.appendChild(vortexGroup);
    }

    // Local group: 'Local \u00B7 this machine \u00B7 fallback' second, always enabled.
    const localGroup = document.createElement('optgroup');
    localGroup.label = 'Local \u00B7 this machine \u00B7 fallback';
    for (let l = 0; l < localModels.length; l++) {
      const lo = document.createElement('option');
      lo.value = localModels[l].id;
      lo.textContent = buildLabel(localModels[l]);
      lo.dataset.loaded = 'true';
      localGroup.appendChild(lo);
    }
    modelSelect.appendChild(localGroup);
    if (pictureModels.length) addPictureGroup(pictureModels);

    restoreSelection();

    // Synchronize manage-in-vortex reachability.
    if (manageInVortex) {
      if (router && router.reachable) {
        manageInVortex.removeAttribute('aria-disabled');
      } else {
        manageInVortex.setAttribute('aria-disabled', 'true');
      }
    }

    // Poll status so status/source/Send state updates immediately.
    pollStatus();
  }

  // Models that draw. Never picked for the user: a chat starts with words.
  function addPictureGroup(models) {
    const group = document.createElement('optgroup');
    group.label = 'Pictures \u00B7 this machine';
    models.forEach(function (m) {
      const option = document.createElement('option');
      option.value = m.id;
      option.textContent = buildLabel(m);
      option.dataset.loaded = 'true';
      option.dataset.picture = 'true';
      group.appendChild(option);
    });
    modelSelect.appendChild(group);
  }

  // A copied chat keeps talking to the model its original was using.
  function copySelection(fromId, toId) {
    const pinned = storedIdentityModel(fromId);
    storeThreadModel(toId, storedThreadModel(fromId));
    storeIdentityModel(toId, pinned && pinned.id, pinned && pinned.identity);
  }

  function restoreSelection() {
    const pinned = storedIdentityModel(TC.activeThreadId);
    const legacyStored = storedThreadModel(TC.activeThreadId);
    const activeThread = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
    const threadModel = activeThread ? (activeThread.model || '') : '';
    const desired = legacyStored || threadModel;

    if (!activeThread && getEnabledOptions().some(o => o.dataset.identity)) {
      setPlaceholder('Select model...');
      return;
    }

    // Case 1: We have a pinned {id, identity} pair.
    if (pinned && pinned.id && pinned.identity) {
      const match = findOptionByIdentity(pinned.id, pinned.identity);
      if (match) {
        modelSelect.value = pinned.id;
        modelSelect.classList.toggle('select-empty', !modelSelect.value);
        if (activeThread) activeThread.model = pinned.id;
        return;
      }
      // Exact pair not found — retain pin, show unavailable placeholder.
      setPlaceholder('Model unavailable \u2014 select a model');
      modelSelect.classList.add('select-empty');
      return;
    }

    // Case 2: No pin, but we have a desired id from legacy store or thread.
    if (desired) {
      const opt = findOptionById(desired);
      if (opt) {
        if (opt.dataset.identity) {
          // Option now has an identity but no pin exists — require explicit confirmation.
          setPlaceholder('Model unavailable \u2014 select a model');
          modelSelect.classList.add('select-empty');
          return;
        }
        modelSelect.value = desired;
        modelSelect.classList.toggle('select-empty', !modelSelect.value);
        if (activeThread) activeThread.model = desired;
        return;
      }
      // Desired id not found at all.
      setPlaceholder('Model unavailable \u2014 select a model');
      modelSelect.classList.add('select-empty');
      return;
    }

    // Case 3: New unbound thread — pick from enabled options.
    const enabled = getEnabledOptions().filter(function (o) { return !o.dataset.picture; });
    const withIdentity = enabled.filter(function (o) { return !!o.dataset.identity; });

    if (withIdentity.length > 0) {
      if (enabled.length === 1 && activeThread && !activeThread.messages.length) {
        // Sole identity-bearing ready choice — choose and persist.
        modelSelect.value = withIdentity[0].value;
        modelSelect.classList.toggle('select-empty', !modelSelect.value);
        if (activeThread) activeThread.model = withIdentity[0].value;
        storeThreadModel(TC.activeThreadId, withIdentity[0].value);
        storeIdentityModel(TC.activeThreadId, withIdentity[0].value, withIdentity[0].dataset.identity);
        return;
      }
      // Multiple identity-bearing options — show generic placeholder.
      setPlaceholder('Select model...');
      modelSelect.classList.add('select-empty');
      return;
    }

    // Legacy list (no identity-bearing models) — keep existing defaults.
    if (enabled.length > 0) {
      modelSelect.value = enabled[0].value;
      modelSelect.classList.toggle('select-empty', !modelSelect.value);
      if (activeThread) activeThread.model = enabled[0].value;
      return;
    }

    setPlaceholder('Select model...');
    modelSelect.classList.add('select-empty');
  }

  function refreshModels() {
    return fetchModels();
  }

  function refreshOnOpen() {
    if (modelSelect.disabled || fetchInFlight) return;
    fetchModels();
  }

  modelSelect.addEventListener('mousedown', refreshOnOpen);
  modelSelect.addEventListener('focus', refreshOnOpen);

  // Manage-in-vortex link: prevent navigation while disabled.
  if (manageInVortex) {
    manageInVortex.addEventListener('click', function (e) {
      if (manageInVortex.getAttribute('aria-disabled') === 'true') {
        e.preventDefault();
      }
    });
  }

  modelSelect.addEventListener('change', function () {
    modelSelect.classList.toggle('select-empty', !modelSelect.value);
    const thread = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
    if (thread) thread.model = modelSelect.value;
    storeThreadModel(TC.activeThreadId, modelSelect.value);
    const selectedOpt = modelSelect.options[modelSelect.selectedIndex];
    if (selectedOpt && selectedOpt.dataset.identity) {
      storeIdentityModel(TC.activeThreadId, modelSelect.value, selectedOpt.dataset.identity);
    } else {
      storeIdentityModel(TC.activeThreadId, null, null);
    }
    pollStatus();
  });

  return {
    fetchModels: fetchModels,
    refreshModels: refreshModels,
    storedThreadModel: storedThreadModel,
    storeThreadModel: storeThreadModel,
    restoreSelection: restoreSelection,
    copySelection: copySelection
  };
})();
