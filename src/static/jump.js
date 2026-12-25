// Quick jump: Cmd+K (Ctrl+K elsewhere) opens one box that finds a chat by its
// title or by anything said in it, picks a theme by name, and runs the page's
// less-used actions, including saving a chat as a file.
window.Jump = (function () {
  const TC = window.TC;
  const MAX_CHATS = 8;
  const modal = document.getElementById('jump-modal');
  const input = document.getElementById('jump-input');
  const results = document.getElementById('jump-results');
  const isMac = /Mac/.test(navigator.platform);
  let rows = [];
  let current = 0;
  let cameFrom = null;

  function activeThread() {
    return TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
  }

  function plain(message) {
    return message.role === 'assistant' ? window.MD.stripThink(message.content) : message.content;
  }

  // --- a chat as Markdown ---------------------------------------------------

  function markdown(thread) {
    const parts = ['# ' + thread.title];
    thread.messages.forEach(function (m) {
      const when = m.ts ? new Date(m.ts * 1000).toLocaleString() : '';
      const who = m.role === 'user' ? 'You' : (m.model || 'Assistant');
      parts.push('## ' + who + (when ? ' · ' + when : ''));
      const files = (m.attachments || []).map(function (a) { return a.name; });
      if (files.length) parts.push('Attached: ' + files.join(', '));
      parts.push(plain(m).trim());
      (m.sources || []).forEach(function (s, i) { parts.push('[' + (i + 1) + '] ' + s.title + ' ' + s.url); });
    });
    return parts.join('\n\n') + '\n';
  }

  function saveFile(thread) {
    const name = thread.title.replace(/[^\p{L}\p{N}]+/gu, ' ').trim().slice(0, 60) || 'chat';
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([markdown(thread)], { type: 'text/markdown' }));
    link.download = name + '.md';
    link.click();
    setTimeout(function () { URL.revokeObjectURL(link.href); }, 1000);
  }

  // --- what can be found ----------------------------------------------------

  function press(id) { return function () { document.getElementById(id).click(); }; }

  function actions() {
    const thread = activeThread();
    const list = [
      { text: 'New chat', run: press('new-thread-btn') },
      { text: 'System prompt', run: press('settings-toggle') },
      { text: 'Show or hide thinking', run: press('think-toggle') },
      { text: 'Focus mode', run: press('fullscreen-toggle') }
    ];
    if (thread && thread.messages.length) {
      list.push(
        { text: 'Save this chat as a file', note: 'Markdown', run: function () { saveFile(thread); } },
        { text: 'Copy this whole chat', note: 'Markdown', run: function () { window.App.copyText(markdown(thread)); } });
    }
    return list;
  }

  function themes() {
    const now = document.documentElement.getAttribute('data-theme');
    return window.Chrome.themes.map(function (t) {
      const name = t.charAt(0).toUpperCase() + t.slice(1).replace('-', ' ');
      return { text: 'Theme: ' + name, note: t === now ? 'in use' : '', run: function () { window.Chrome.applyTheme(t); } };
    });
  }

  function snippet(text, query) {
    const at = text.toLowerCase().indexOf(query);
    if (at === -1) return '';
    const from = Math.max(0, at - 30);
    return (from ? '…' : '') + text.slice(from, at + query.length + 60).replace(/\s+/g, ' ').trim();
  }

  // Most recent first; chats whose title matches come before chats that only
  // mention the words.
  function chats(query) {
    const recent = TC.threads.slice().reverse();
    const byTitle = [];
    const byText = [];
    recent.forEach(function (t) {
      const row = { text: t.title, run: function () { window.Threads.switchThread(t.id); document.getElementById('message-input').focus(); } };
      if (!query) {
        if (t.id !== TC.activeThreadId) byTitle.push(row);
      } else if (t.title.toLowerCase().includes(query)) {
        byTitle.push(row);
      } else if (byText.length < MAX_CHATS) {
        for (let i = 0; i < t.messages.length; i++) {
          row.detail = snippet(plain(t.messages[i]), query);
          if (row.detail) { byText.push(row); break; }
        }
      }
    });
    return byTitle.concat(byText).slice(0, MAX_CHATS);
  }

  // --- the list -------------------------------------------------------------

  function matching(list, query) {
    return list.filter(function (a) { return a.text.toLowerCase().includes(query); });
  }

  function draw() {
    const query = input.value.trim().toLowerCase();
    const groups = [
      [query ? 'Chats' : 'Recent chats', chats(query)],
      ['Actions', matching(actions(), query)],
      ['Themes', query ? matching(themes(), query) : []]
    ];
    results.replaceChildren();
    rows = [];
    groups.forEach(function (g) {
      if (!g[1].length) return;
      const head = document.createElement('div');
      head.className = 'jump-group';
      head.textContent = g[0];
      results.appendChild(head);
      g[1].forEach(function (entry) {
        const at = rows.length;
        const row = document.createElement('div');
        row.className = 'jump-row';
        row.id = 'jump-row-' + at;
        row.dataset.testid = 'jump-row';
        row.setAttribute('role', 'option');
        const text = document.createElement('span');
        text.className = 'jump-text';
        text.textContent = entry.text;
        row.appendChild(text);
        if (entry.detail || entry.note) {
          const more = document.createElement('span');
          more.className = entry.detail ? 'jump-detail' : 'jump-note';
          more.textContent = entry.detail || entry.note;
          row.appendChild(more);
        }
        row.addEventListener('mousemove', function () { if (current !== at) select(at, true); });
        row.addEventListener('click', function () { run(at); });
        results.appendChild(row);
        rows.push({ el: row, run: entry.run });
      });
    });
    if (!rows.length) {
      const none = document.createElement('div');
      none.className = 'jump-group';
      none.textContent = 'Nothing found';
      results.appendChild(none);
    }
    select(0);
  }

  function select(at, byMouse) {
    if (rows[current]) rows[current].el.removeAttribute('aria-selected');
    current = at;
    if (!rows[at]) { input.removeAttribute('aria-activedescendant'); return; }
    rows[at].el.setAttribute('aria-selected', 'true');
    input.setAttribute('aria-activedescendant', rows[at].el.id);
    if (at === 0) results.scrollTop = 0;
    else if (!byMouse) rows[at].el.scrollIntoView({ block: 'nearest' });
  }

  function run(at) {
    if (!rows[at]) return;
    close();
    rows[at].run();
  }

  function open() {
    // Another dialog is waiting for an answer: leave it in front.
    if (document.querySelector('.modal-overlay:not([hidden])')) return;
    cameFrom = document.activeElement;
    modal.hidden = false;
    input.value = '';
    draw();
    input.focus();
  }

  function close() {
    modal.hidden = true;
    if (cameFrom && cameFrom.isConnected) cameFrom.focus();
  }

  input.addEventListener('input', draw);
  input.addEventListener('keydown', function (e) {
    if (e.isComposing) return;
    if (e.key === 'ArrowDown' && rows.length) { e.preventDefault(); select((current + 1) % rows.length); }
    else if (e.key === 'ArrowUp' && rows.length) { e.preventDefault(); select((current - 1 + rows.length) % rows.length); }
    else if (e.key === 'Enter') { e.preventDefault(); run(current); }
    else if (e.key === 'Tab') e.preventDefault();
  });
  modal.addEventListener('mousedown', function (e) { if (e.target === modal) { e.preventDefault(); close(); } });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !modal.hidden) { e.stopImmediatePropagation(); close(); return; }
    // Ctrl+K on a Mac deletes to the end of the line, so only Cmd+K there.
    const combo = isMac ? e.metaKey && !e.ctrlKey : e.ctrlKey && !e.metaKey;
    if (combo && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      if (modal.hidden) open(); else close();
    }
  });

  const button = document.getElementById('jump-btn');
  button.textContent = isMac ? '⌘K' : 'Ctrl K';
  button.addEventListener('click', open);

  return { open: open };
})();
