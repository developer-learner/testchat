// How full the model's context is, in the status line: "Context 12K/131K (9%)".
// Exact counts reported by the model with its latest reply in the open chat.
// Before the first count: "0/131K" in a new chat, "–/131K" in one that already
// has messages, because their size is unknown until the model next replies.
window.ContextUse = (function () {
  const TC = window.TC;
  const el = document.getElementById('status-context');
  const modelSelect = document.getElementById('model-select');
  TC.HISTORY_LIMIT = 100;   // earlier messages the server takes with a question
  const sizes = {};   // model id → context size, for the models Vortex knows it for

  function loadSizes() {
    fetch('/api/v1/context-sizes')
      .then(function (r) { return r.ok ? r.json() : { sizes: {} }; })
      .then(function (d) { Object.assign(sizes, d.sizes); refresh(); })
      .catch(function () { /* the readout then waits for the first reply */ });
  }

  function short(n) {
    if (n < 1000) return String(n);
    return (n < 9950 ? (n / 1000).toFixed(1) : Math.round(n / 1000)) + 'K';
  }

  function part(className, text) {
    const span = document.createElement('span');
    span.className = className;
    span.textContent = text;
    return span;
  }

  function show(used, max, share) {
    el.append(
      part('ctx-full', 'Context ' + used + '/' + short(max) + (share === '–' ? '' : ' (' + share + ')')),
      part('ctx-short', 'Context ' + share));
  }

  function showUncounted(t) {
    const max = sizes[modelSelect.value];
    if (!max) return;
    if (t.messages.length) {
      show('–', max, '–');
      el.title = 'Not counted yet. The next reply will show how much of ' + max.toLocaleString() + ' tokens this chat uses';
    } else {
      show('0', max, '0%');
      el.title = 'Nothing sent yet. This model has room for ' + max.toLocaleString() + ' tokens';
    }
  }

  function refresh() {
    if (window.FileRoom) window.FileRoom.show();   // the room depends on the model
    const t = TC.threads.find(function (x) { return x.id === TC.activeThreadId; });
    showUse(t);
    if (!t || t.messages.length <= TC.HISTORY_LIMIT) return;
    el.append((el.textContent ? ' · ' : '') + 'last ' + TC.HISTORY_LIMIT + ' messages');
    el.title += (el.title ? '. ' : '') + 'This chat is long, so the model sees only its ' + TC.HISTORY_LIMIT + ' most recent messages';
  }

  function showUse(t) {
    const last = t && t.messages.filter(function (m) { return m.context; }).pop();
    el.replaceChildren();
    el.className = '';
    el.title = '';
    if (!last) {
      if (t) showUncounted(t);
      return;
    }
    const used = last.context.used;
    const max = last.context.max;
    if (!max) {
      el.textContent = 'Context ' + short(used);
      el.title = used.toLocaleString() + ' tokens used by this chat. The limit for this model is not known.';
      return;
    }
    const share = used / max;
    const percent = share > 0 && share < 0.01 ? '<1%' : Math.floor(share * 100) + '%';
    show(short(used), max, percent);
    el.className = share >= 0.95 ? 'full' : share >= 0.8 ? 'filling' : '';
    el.title = used.toLocaleString() + ' of ' + max.toLocaleString() + ' tokens used by this chat';
  }

  function sizeOf(id) { return sizes[id]; }

  return { refresh: refresh, loadSizes: loadSizes, sizeOf: sizeOf };
})();
