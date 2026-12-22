// The folder a chat can read: the tag above the message box. The + button adds it.
window.Folder = (function () {
  const TC = window.TC;
  const line = document.getElementById('folder-line');
  const name = document.getElementById('folder-name');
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
    name.title = path ? path + ' (read-only)' : '';
  }

  function save(t, path) {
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

  document.getElementById('folder-remove').addEventListener('click', function () {
    const t = openChat();
    if (t) { save(t, ''); return; }
    waiting = '';
    refresh();
  });

  return { refresh: refresh, forOpenChat: forOpenChat };
})();
