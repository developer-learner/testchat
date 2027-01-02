// Several answers to one question. "Ask again" asks the same question of the
// same or another ready model; every answer is kept, one is on show, and the
// rest are a click away or side by side in the compare view.
//
// The answer on show is the message itself (content, model, ts, ...), so
// search, copy, saving and what the model sees next need no special case. The
// others wait in message.others, oldest first; message.pick is the place of
// the shown one among them. Neither exists until there is a second answer.
window.Answers = (function () {
  const TC = window.TC;
  const FIELDS = ['content', 'ts', 'model', 'sources', 'steps', 'context', 'seconds', 'picture', 'pages'];

  function el(id) { return document.getElementById(id); }

  function take(from) {
    const answer = {};
    FIELDS.forEach(function (f) { if (from[f] !== undefined) answer[f] = from[f]; });
    return answer;
  }

  // Every answer in the order it was given.
  function list(msg) {
    const all = (msg.others || []).slice();
    all.splice(shownIndex(msg), 0, take(msg));
    return all;
  }

  function shownIndex(msg) {
    const others = msg.others || [];
    return Math.min(msg.pick === undefined ? others.length : msg.pick, others.length);
  }

  function put(msg, all, index) {
    FIELDS.forEach(function (f) { delete msg[f]; });
    Object.assign(msg, all[index]);
    msg.others = all.filter(function (a, i) { return i !== index; });
    msg.pick = index;
  }

  function add(msg, answer) {
    const all = list(msg);
    all.push(take(answer));
    put(msg, all, all.length - 1);
  }

  function choose(thread, msg, index) {
    // The reply being replaced right now must stay as it is until it ends.
    const stream = TC.streams && TC.streams[thread.id];
    if (stream && stream.liveAt && stream.liveAt.reply === msg) return;
    put(msg, list(msg), index);
    window.Threads.persistThreads();
    if (thread.id === TC.activeThreadId) window.App.rerenderInPlace();
  }

  function facts(answer) {
    const parts = [];
    if (answer.seconds) parts.push(answer.seconds < 10 ? answer.seconds.toFixed(1) + ' s' : Math.round(answer.seconds) + ' s');
    if (answer.picture) return parts.join('');
    const words = window.MD.stripThink(answer.content).split(/\s+/).filter(Boolean).length;
    parts.push(words.toLocaleString() + (words === 1 ? ' word' : ' words'));
    return parts.join(' · ');
  }

  function button(className, text, title, testid, onClick) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = className;
    b.textContent = text;
    b.title = title;
    b.setAttribute('aria-label', title);
    b.dataset.testid = testid;
    b.addEventListener('click', onClick);
    return b;
  }

  function askButton(bubble, className, text, title, question, reply, thread) {
    return button(className, text, title, 'ask-again-btn', function (e) {
      openMenu(e.currentTarget, thread, question, reply);
    });
  }

  // Adds what belongs under or on this message: "Ask again" on a reply, the
  // answer switcher when there are several, "Get an answer" on a question
  // that never got one.
  function show(bubble, thread, msg) {
    const at = thread.messages.indexOf(msg);
    if (at === -1) return;
    if (msg.role === 'user') {
      const next = thread.messages[at + 1];
      const stream = TC.streams && TC.streams[thread.id];
      const waiting = !!(stream && (stream.liveAt ? stream.liveAt.question === msg : at === thread.messages.length - 1));
      if ((next && next.role === 'assistant') || waiting) return;
      const row = document.createElement('div');
      row.className = 'unanswered';
      row.dataset.testid = 'unanswered';
      row.appendChild(document.createTextNode('No answer yet'));
      row.appendChild(askButton(bubble, 'answer-link', 'Get an answer', 'Ask this question again', msg, null, thread));
      bubble.after(row);
      return;
    }
    const actions = bubble.querySelector('.bubble-actions');
    const question = thread.messages[at - 1];
    if (question && question.role === 'user') {
      const again = askButton(bubble, 'b-act b-again', '', 'Ask again', question, msg, thread);
      if (actions) actions.insertBefore(again, actions.firstChild);
    }
    if (actions) {
      actions.insertBefore(button('b-act b-branch', '', 'Continue from here in a new chat', 'branch-btn', function () {
        window.Threads.branchThread(thread, msg);
      }), actions.querySelector('.b-del'));
    }
    const count = (msg.others || []).length + 1;
    if (count < 2) return;
    const index = shownIndex(msg);
    const bar = document.createElement('div');
    bar.className = 'answer-bar';
    bar.dataset.testid = 'answer-bar';
    const prev = button('answer-step', '‹', 'Previous answer', 'answer-prev', function () { choose(thread, msg, index - 1); });
    const next = button('answer-step', '›', 'Next answer', 'answer-next', function () { choose(thread, msg, index + 1); });
    prev.disabled = index === 0;
    next.disabled = index === count - 1;
    const place = document.createElement('span');
    place.className = 'answer-place';
    place.dataset.testid = 'answer-place';
    place.textContent = (index + 1) + ' of ' + count;
    const about = document.createElement('span');
    about.className = 'answer-about';
    about.textContent = [msg.model, facts(msg)].filter(Boolean).join(' · ');
    about.title = about.textContent;
    bar.append(prev, place, next, about,
      button('answer-link', 'Compare', 'See the answers side by side', 'compare-btn', function () { openCompare(thread, msg); }));
    bubble.appendChild(bar);
  }

  // --- choosing the model -------------------------------------------------

  let menu = null;

  function closeMenu() {
    if (!menu) return;
    menu.remove();
    menu = null;
    document.removeEventListener('mousedown', outside, true);
    document.removeEventListener('keydown', menuKeys, true);
    el('chat-container').removeEventListener('scroll', closeMenu);
    window.removeEventListener('resize', closeMenu);
  }

  function outside(e) { if (menu && !menu.contains(e.target)) closeMenu(); }

  function menuKeys(e) {
    const items = Array.from(menu.querySelectorAll('button'));
    if (!items.length && e.key !== 'Escape') return;
    const at = items.indexOf(document.activeElement);
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closeMenu(); }
    else if (e.key === 'ArrowDown') { e.preventDefault(); items[(at + 1) % items.length].focus(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); items[(at - 1 + items.length) % items.length].focus(); }
  }

  // A picture is asked again of picture models, words of the others.
  function readyModels(reply) {
    const pictures = reply ? !!reply.picture : window.Pictures.isModel(el('model-select').value);
    return Array.from(el('model-select').querySelectorAll('option')).filter(function (o) {
      return o.value && o.dataset.loaded === 'true' && !o.parentElement.disabled && !!o.dataset.picture === pictures;
    }).map(function (o) {
      return { id: o.value, identity: o.dataset.identity || '', label: o.textContent.replace(/^\S+ · /, '') };
    });
  }

  function openMenu(anchor, thread, question, reply) {
    closeMenu();
    if (TC.streams && TC.streams[thread.id]) { window.Attachments.error('Wait for the current reply to finish, or stop it.'); return; }
    const opened = menu = document.createElement('div');
    menu.className = 'answer-menu';
    menu.dataset.testid = 'answer-menu';
    menu.setAttribute('role', 'menu');
    document.body.appendChild(menu);
    const choose = function (models) { closeMenu(); askEach(thread, question, reply, models); };
    const known = JSON.stringify(readyModels(reply));
    fillMenu(anchor, reply, 'Looking for a ready model…', choose);
    document.addEventListener('mousedown', outside, true);
    document.addEventListener('keydown', menuKeys, true);
    el('chat-container').addEventListener('scroll', closeMenu);
    window.addEventListener('resize', closeMenu);
    // Models start and stop in Vortex: show what is known, then check.
    window.Catalog.refreshModels().then(function () {
      const now = JSON.stringify(readyModels(reply));
      if (menu === opened && (now !== known || now === '[]')) fillMenu(anchor, reply, 'No model is ready. Start one in Vortex.', choose);
    });
  }

  function fillMenu(anchor, reply, whenNone, choose) {
    const models = readyModels(reply);
    const focused = Array.from(menu.querySelectorAll('button')).findIndex(function (b) { return b === document.activeElement; });
    menu.replaceChildren();
    const head = document.createElement('div');
    head.className = 'answer-menu-head';
    head.textContent = models.length ? 'Ask again with' : whenNone;
    menu.appendChild(head);
    function item(text, note, picked) {
      const b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('role', 'menuitem');
      b.dataset.testid = 'answer-menu-item';
      b.textContent = text;
      if (note) {
        const n = document.createElement('span');
        n.textContent = note;
        b.appendChild(n);
      }
      b.addEventListener('click', function () { choose(picked); });
      menu.appendChild(b);
    }
    const tried = reply ? list(reply).map(function (a) { return a.model; }) : [];
    models.forEach(function (m) { item(m.label, tried.indexOf(m.id) !== -1 ? 'already answered' : '', [m]); });
    const untried = models.filter(function (m) { return tried.indexOf(m.id) === -1; });
    if (untried.length > 1) item('All ' + untried.length + (untried.length < models.length ? ' others' : '') + ', one after another', '', untried);
    const at = anchor.getBoundingClientRect();
    const size = menu.getBoundingClientRect();
    menu.style.left = Math.max(8, Math.min(at.right - size.width, window.innerWidth - size.width - 8)) + 'px';
    menu.style.top = (at.bottom + size.height + 12 > window.innerHeight ? Math.max(8, at.top - size.height - 4) : at.bottom + 4) + 'px';
    const items = menu.querySelectorAll('button');
    if (items.length) items[Math.min(Math.max(focused, 0), items.length - 1)].focus();
  }

  // One model after another: two large models answering at once would only
  // slow each other down. Stop, a failure or a new message ends the round.
  async function askEach(thread, question, reply, models) {
    for (let i = 0; i < models.length; i++) {
      const got = await window.App.askAgain(thread, question, reply, models[i]);
      if (!got) return;
      reply = got;
    }
  }

  // --- side by side -------------------------------------------------------

  function openCompare(thread, msg) {
    const question = thread.messages[thread.messages.indexOf(msg) - 1];
    el('compare-question').textContent = question ? question.content : '';
    const columns = el('compare-columns');
    columns.replaceChildren();
    list(msg).forEach(function (answer, i) {
      const column = document.createElement('section');
      column.className = 'compare-column';
      column.dataset.testid = 'compare-column';
      const shown = i === shownIndex(msg);
      column.classList.toggle('shown', shown);
      const head = document.createElement('header');
      const name = document.createElement('strong');
      name.textContent = answer.model || 'Unknown model';
      name.title = name.textContent;
      const about = document.createElement('span');
      about.textContent = facts(answer);
      const use = button('compare-use', shown ? 'In use' : 'Use this one', shown ? 'The chat continues from this answer' : 'Continue the chat from this answer', 'compare-use', function () {
        closeCompare();
        choose(thread, msg, i);
      });
      use.disabled = shown;
      head.append(name, about, use);
      const body = document.createElement('div');
      body.className = 'compare-body';
      const text = document.createElement('div');
      text.className = 'chat-bubble reply';   // same text styling as in the chat
      body.appendChild(text);
      text.innerHTML = window.MD.renderThink(answer.content.replace(/【(\d+)[†‡]?[^】]*】/g, '[$1]'));
      if (answer.picture) window.Pictures.show(text, answer);
      column.append(head, body);
      columns.appendChild(column);
    });
    el('compare-modal').hidden = false;
    el('compare-close').focus();
  }

  function closeCompare() { el('compare-modal').hidden = true; }

  el('compare-close').addEventListener('click', closeCompare);
  el('compare-modal').addEventListener('click', function (e) { if (e.target === el('compare-modal')) closeCompare(); });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !el('compare-modal').hidden) { e.stopImmediatePropagation(); closeCompare(); }
  });

  return { show: show, add: add, openMenu: openMenu, openCompare: openCompare };
})();
