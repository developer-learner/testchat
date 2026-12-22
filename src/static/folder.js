// The folder a chat can read: the tag above the message box. The + button adds it.
window.Folder = (function () {
  const TC = window.TC;
  const line = document.getElementById('folder-line');
  const name = document.getElementById('folder-name');

  function openChat() {
    return TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
  }

  function refresh() {
    const t = openChat();
    const path = (t && t.folder) || '';
    line.hidden = !path;
    name.textContent = path ? '📁 ' + path.split('/').pop() : '';
    name.title = path ? path + ' (read-only)' : '';
  }

  function save(t, path) {
    if (path) t.folder = path; else delete t.folder;
    window.Threads.persistThreads();
    refresh();
  }

  // For the + button: remembers the open chat, since its window can stay open a while.
  function forOpenChat() {
    const t = openChat();
    return function (path) { if (t) save(t, path); };
  }

  document.getElementById('folder-remove').addEventListener('click', function () {
    save(openChat(), '');
  });

  return { refresh: refresh, forOpenChat: forOpenChat };
})();
