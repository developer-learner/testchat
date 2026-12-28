// How much of the model's memory the open chat's files take: at most half.
// Tokens are estimated: figures cost one each.
window.FileRoom = (function () {
  const TC = window.TC;
  const UNKNOWN = 32768;      // for a model that does not say
  const MOST_BYTES = 1000000; // the most text the server takes
  const line = document.getElementById('file-room');
  const bar = document.getElementById('file-room-bar');
  const words = document.getElementById('file-room-text');
  const modelSelect = document.getElementById('model-select');
  let pending = [];           // text files waiting to be sent
  const counted = new Map();  // text -> { tokens, bytes }

  function count(text) {
    let c = counted.get(text);
    if (!c) {
      const spaces = (text.match(/ /g) || []).length;
      const letters = (text.match(/\p{Script=Latin}/gu) || []).length;
      c = { tokens: letters / 4 + (text.length - letters - spaces), bytes: new TextEncoder().encode(text).length };
      counted.set(text, c);
    }
    return c;
  }

  // 1 means full. docs: [{ name, text }]
  function share(docs) {
    let tokens = 0;
    let bytes = 0;
    docs.forEach(function (d) { const c = count(d.text); tokens += c.tokens; bytes += c.bytes; });
    const memory = window.ContextUse.sizeOf(modelSelect.value) || UNKNOWN;
    return Math.max(tokens / (memory / 2), bytes / MOST_BYTES);
  }

  function percent(s) {
    return s > 0 && s < 0.01 ? 'under 1%' : (s > 1 ? Math.ceil(s * 100) : Math.floor(s * 100)) + '%';
  }

  function tooMuch(s) {
    return 'The files need ' + percent(s) + ' of this chat\u2019s room for files. Remove one, start a new chat, or connect their folder instead.';
  }

  // Shown while text files wait. Without a list: the same, for the model now picked.
  function show(waiting) {
    if (waiting) pending = waiting.filter(function (f) { return !f.kind; });
    line.hidden = !pending.length;
    if (line.hidden) return;
    const t = TC.threads.find(function (x) { return x.id === TC.activeThreadId; });
    const s = share(window.Attachments.documentsFor(t ? t.messages : [], pending));
    line.classList.toggle('full', s > 1);
    bar.style.width = Math.min(100, s * 100) + '%';
    words.textContent = s > 1 ? tooMuch(s) : 'Files use ' + percent(s) + ' of this chat\u2019s room for files';
  }

  return { share: share, tooMuch: tooMuch, show: show };
})();