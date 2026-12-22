// How full the model's context is, in the status line: "Context 12K/131K (9%)".
// Exact counts reported by the model with its latest reply in the open chat.
window.ContextUse = (function () {
  const TC = window.TC;
  const el = document.getElementById('status-context');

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

  function refresh() {
    const t = TC.threads.find(function (x) { return x.id === TC.activeThreadId; });
    const last = t && t.messages.filter(function (m) { return m.context; }).pop();
    el.replaceChildren();
    el.className = '';
    el.title = '';
    if (!last) return;
    const used = last.context.used;
    const max = last.context.max;
    if (!max) {
      el.textContent = 'Context ' + short(used);
      el.title = used.toLocaleString() + ' tokens used by this chat. The limit for this model is not known.';
      return;
    }
    const share = used / max;
    const percent = share > 0 && share < 0.01 ? '<1%' : Math.floor(share * 100) + '%';
    el.append(
      part('ctx-full', 'Context ' + short(used) + '/' + short(max) + ' (' + percent + ')'),
      part('ctx-short', 'Context ' + percent));
    el.className = share >= 0.95 ? 'full' : share >= 0.8 ? 'filling' : '';
    el.title = used.toLocaleString() + ' of ' + max.toLocaleString() + ' tokens used by this chat';
  }

  return { refresh: refresh };
})();
