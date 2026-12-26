// Text typed but not sent stays with its chat: switching chats, a reload or a
// closed window no longer moves it to another chat or loses it. Kept in this
// browser only. Files waiting to be sent stay too, until a reload
// (attachments.js).
window.Drafts = (function () {
  const TC = window.TC;
  const STORE_KEY = 'testchat-drafts';
  const input = document.getElementById('message-input');
  let openId = null;   // the chat whose text is in the box

  function read() {
    try { return JSON.parse(localStorage.getItem(STORE_KEY)) || {}; }
    catch (e) { return {}; }
  }

  function save(id, text) {
    if (id === null) return;
    const all = read();
    if (text.trim()) all[id] = text; else delete all[id];
    try { localStorage.setItem(STORE_KEY, JSON.stringify(all)); } catch (e) { /* private mode / full */ }
    mark();
  }

  // Shows which other chats have text waiting.
  function mark() {
    const all = read();
    document.querySelectorAll('.thread-item').forEach(function (row) {
      const id = row.getAttribute('data-thread-id');
      row.classList.toggle('has-draft', Number(id) !== TC.activeThreadId && !!all[id]);
    });
  }

  // Called whenever the chat list is drawn, which includes every switch.
  function sync() {
    if (TC.activeThreadId !== openId) {
      // Typed before the chats had loaded: it goes to the chat that opens.
      const early = openId === null ? input.value : '';
      const kept = read()[TC.activeThreadId] || '';
      openId = TC.activeThreadId;
      input.value = [kept, early].filter(function (t) { return t.trim(); }).join('\n');
      input.dispatchEvent(new Event('input'));   // saves it and fits the box to it
    }
    mark();
  }

  input.addEventListener('input', function () { save(openId, input.value); });

  // The chat got another id (threads.js, when two windows used the same one).
  function move(from, to) {
    const text = read()[from] || '';
    if (openId === from) openId = to;
    save(from, '');
    save(to, text);
  }

  return {
    sync: sync,
    move: move,
    sent: function () { save(openId, ''); },
    drop: function (id) { save(id, ''); }
  };
})();
