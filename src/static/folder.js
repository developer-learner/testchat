// The folder a chat can use: the tag above the message box. The + button adds it.
// It is read-only until the user lets the model save new files there.
window.Folder = (function () {
  const TC = window.TC;
  const line = document.getElementById('folder-line');
  const name = document.getElementById('folder-name');
  const chip = document.querySelector('.folder-chip');
  const write = document.getElementById('folder-write');
  let waiting = '';   // picked while the page was still loading: no chat is open yet

  function openChat() {
    return TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
  }

  function refresh() {
    const t = openChat();
    if (t && waiting) {
      const picked = waiting;
      waiting = '';
      save(t, picked);
      return;
    }
    const path = (t ? t.folder : waiting) || '';
    line.hidden = !path;
    name.textContent = path.split('/').pop();
    name.title = path;
    const canSave = !!(t && t.folder_write);
    write.disabled = !t;
    write.setAttribute('aria-pressed', String(canSave));
    chip.classList.toggle('can-save', canSave);
    write.title = canSave
      ? 'The model can save new files here. It cannot change or delete files. Press to stop.'
      : 'The model can only read here. Press to let it save new files.';
  }

  function save(t, path) {
    if (path !== t.folder) delete t.folder_write;   // allowed for one folder, not the next
    if (path) t.folder = path; else delete t.folder;
    window.Threads.persistThreads();
    refresh();
  }

  // For the + button: remembers the open chat, since its window can stay open a while.
  // Pressed before any chat is open, the folder goes to the one that opens.
  function forOpenChat() {
    const t = openChat();
    return function (path) {
      if (t) { save(t, path); return; }
      waiting = path;
      refresh();
    };
  }

  write.addEventListener('click', function () {
    const t = openChat();
    t.folder_write = !t.folder_write;
    save(t, t.folder);
  });

  document.getElementById('folder-remove').addEventListener('click', function () {
    const t = openChat();
    if (t) { save(t, ''); return; }
    waiting = '';
    refresh();
  });

  return { refresh: refresh, forOpenChat: forOpenChat };
})();
