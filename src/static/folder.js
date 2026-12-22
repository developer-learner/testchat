// The folder a chat can read: top-bar button and dialog.
window.Folder = (function () {
  const TC = window.TC;
  const el = function (id) { return document.getElementById(id); };
  const modal = el('folder-modal');
  const input = el('folder-path-input');
  let target; // chat the dialog is for

  function thread() {
    return TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
  }

  function refresh() {
    const t = thread();
    const path = (t && t.folder) || '';
    const btn = el('folder-btn');
    btn.textContent = '📁 ' + (path ? path.split('/').pop() : 'Folder');
    btn.title = path ? path + ' (read-only)' : 'Let this chat read a folder';
    btn.classList.toggle('on', !!path);
    btn.disabled = !t;
  }

  function fail(text) { el('folder-error').textContent = text; }

  function open() {
    const t = target = thread();
    if (!t) return;
    input.value = t.folder || '';
    el('folder-remove').hidden = !t.folder;
    fail('');
    modal.hidden = false;
    input.focus();
  }

  function close() { modal.hidden = true; }

  function save(path) {
    const t = target;
    if (path) t.folder = path; else delete t.folder;
    window.Threads.persistThreads();
    refresh();
    close();
  }

  async function post(action, path, then) {
    fail('');
    try {
      const r = await fetch('/api/v1/folders/' + action, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ path: path })
      });
      const d = await r.json();
      if (r.ok) then(d); else fail(d.detail);
    } catch (e) { fail('That did not work.'); }
  }

  function connect() {
    post('check', input.value, function (d) {
      if (d.files) save(d.path); else fail('No readable files in that folder.');
    });
  }

  function browse() {
    post('choose', '', function (d) {
      if (d.path) { input.value = d.path; connect(); }
    });
  }

  const clicks = { btn: open, cancel: close, connect: connect, browse: browse, remove: function () { save(''); } };
  Object.keys(clicks).forEach(function (k) { el('folder-' + k).addEventListener('click', clicks[k]); });
  modal.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { e.stopPropagation(); close(); }
    if (e.key === 'Enter' && e.target === input) { e.preventDefault(); connect(); }
  });

  // For the + button: remembers the open chat, since its window can stay open a while.
  function forOpenChat() {
    const t = thread();
    return function (path) { target = t; if (t) save(path); };
  }

  return { refresh: refresh, forOpenChat: forOpenChat };
})();