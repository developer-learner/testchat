window.TC = {
  threads: [],
  activeThreadId: null,
  threadCounter: 0,
  streams: {},
  threadTps: {},
  unsavedRewinds: {},
  showThinking: false,
  modelLoading: false
};

let threadSearchQuery = '';
let _fresh = {};   // the chat last opened with + New Chat, and the model it started with

let hitElements = [];
let hitIndex = 0;

// Web-search source URLs are external, untrusted input. Only plain http(s)
// absolute URLs are navigable; anything else (javascript:, data:, vbscript:,
// …) is neutralized so a malicious source cannot inject a scripted link.
// Control chars/whitespace are stripped first because browsers ignore them
// when resolving a scheme (e.g. "java\tscript:").
function _safeHttpHref(url) {
  if (typeof url !== 'string') return '';
  var cleaned = url.replace(/[\u0000-\u0020]+/g, '');
  return /^https?:\/\//i.test(cleaned) ? url : '';
}

// ERD-DELTA v73: authoritative hydrated revision, ordered persist queue, conflict latch
var _hydratedRevision = null;       // set by app.js during startup hydration via window.Threads.setHydratedRevision()
var _persistQueue = [];             // ordered queue of { type: 'PUT'|'DELETE', snapshot: ... }
var _persistRunning = false;        // true while a fetch is in-flight (serializes the queue)
var _conflictLatched = false;       // true after a conflict only a reload settles — blocks every later save
var _savedThreads = {};             // chat id -> fingerprint of its last queued content
var _threadRevisions = {};          // chat id -> last accepted revision
var _serverTitles = {};             // chat id -> title in that revision
var _conflicts = 0;                 // conflicts in a row; too many means this page cannot settle them
var _notKept = false;               // a chat is neither saved nor kept here: leaving the page would lose it
var _retryTimer = null;
var _retryDelay = 2000;             // doubles up to 30 s while saves keep failing
const UNSAVED_KEY = 'testchat-unsaved';   // chat id -> { revision, thread } that did not reach the server

window.Threads = (function () {
  var TC = window.TC;

  function el(id) { return document.getElementById(id); }

  // --- ERD-DELTA v73: revision hook (called by app.js during startup hydration) ---
  function setHydratedRevision(rev) {
    _hydratedRevision = rev;
  }

  function _fingerprint(t) {
    return JSON.stringify({ id: t.id, title: t.title, messages: t.messages.map(function (m) {
      const copy = Object.assign({}, m);
      if (copy.attachments) copy.attachments = copy.attachments.map(function (a) { return Object.assign({}, a); });
      return copy;
    }), locked: !!t.locked, folder: t.folder || '', folder_write: !!t.folder_write });
  }

  function _threadPayload(t) {
    return { id: t.id, title: t.title, messages: t.messages.map(function (m) {
      const copy = Object.assign({}, m);
      if (copy.attachments) copy.attachments = copy.attachments.map(function (a) { return Object.assign({}, a); });
      return copy;
    }), model: t.model || '', locked: !!t.locked, folder: t.folder || undefined, folder_write: t.folder_write || undefined };
  }

  function markHydrated(threads) {
    for (var i = 0; i < threads.length; i++) {
      var t = threads[i];
      _savedThreads[t.id] = _fingerprint(t);
      _threadRevisions[t.id] = t.revision || 0;
      _serverTitles[t.id] = t.title;
    }
  }

  // --- ERD-DELTA v73: snapshot capture helpers (called at enqueue time) ---
  function _captureSnapshot() {
    return TC.threads.map(function (t) {
      return { id: t.id, title: t.title, messages: t.messages.map(function (m) {
        const copy = Object.assign({}, m);
        if (copy.attachments) copy.attachments = copy.attachments.map(function (a) { return Object.assign({}, a); });
        return copy;
      }), model: t.model || '', locked: !!t.locked };
    });
  }

  // --- ERD-DELTA v73: enqueue a mutation (PUT or DELETE) with its own snapshot ---
  function _enqueueMutation(type, payload) {
    if (_conflictLatched) return;          // latch blocks every later mutation until reload
    _persistQueue.push({ type: type, payload: JSON.parse(JSON.stringify(payload)) }); // deep-copy snapshot at enqueue time
    _drainPersistQueue();
  }

  // --- ERD-DELTA v73: drain the serialized queue, one at a time ---
  function _drainPersistQueue() {
    if (_persistRunning || _conflictLatched || _persistQueue.length === 0) return;
    if (_hydratedRevision == null && (_persistQueue[0].type === 'PUT' || _persistQueue[0].type === 'THREAD_PUT')) return; // cannot persist without a hydrated revision
    _persistRunning = true;
    var entry = _persistQueue[0];          // do NOT shift yet — only on 200 or after clearing on 409
    if (entry.type === 'PUT') {
      _doPersistPut(entry);
    } else if (entry.type === 'DELETE') {
      _doPersistDelete(entry);
    } else if (entry.type === 'THREAD_PUT' || entry.type === 'THREAD_DELETE') {
      _doThreadMutation(entry);
    } else {
      // safety: skip unknown entries and continue draining
      _persistQueue.shift();
      _persistRunning = false;
      _drainPersistQueue();
    }
  }

  function _doPersistPut(entry) {
    var body = JSON.stringify({ revision: _hydratedRevision, threads: entry.payload.threads });
    fetch('/api/v1/threads', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: body
    }).then(function (res) {
      if (res.status === 409) {
        return res.json().then(function () { _handleConflict(); });
      }
      if (!res.ok) {
        el('status-save').textContent = 'not saved'; // AC-75/AC-76
        _persistQueue.shift();
        _persistRunning = false;
        _drainPersistQueue();
        return;
      }
      // 200 OK — adopt the response revision before issuing next queued snapshot
      return res.json().then(function (data) {
        _hydratedRevision = data.revision;
        el('status-save').textContent = '';
        _persistQueue.shift();
        _persistRunning = false;
        _drainPersistQueue();
      });
    }).catch(function () {
      el('status-save').textContent = 'not saved'; // AC-75/AC-76
      _persistQueue.shift();
      _persistRunning = false;
      _drainPersistQueue();
    });
  }

  function _doPersistDelete(entry) {
    var body = JSON.stringify({ revision: _hydratedRevision });
    fetch('/api/v1/threads', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: body
    }).then(function (res) {
      if (res.status === 409) {
        return res.json().then(function () { _handleConflict(); });
      }
      if (!res.ok) {
        el('status-save').textContent = 'not saved'; // AC-75/AC-76
        _persistQueue.shift();
        _persistRunning = false;
        _drainPersistQueue();
        return;
      }
      // 200 OK — adopt the response revision before issuing next queued snapshot
      return res.json().then(function (data) {
        _hydratedRevision = data.revision;
        el('status-save').textContent = '';
        _persistQueue.shift();
        _persistRunning = false;
        _drainPersistQueue();
      });
    }).catch(function () {
      el('status-save').textContent = 'not saved'; // AC-75/AC-76
      _persistQueue.shift();
      _persistRunning = false;
      _drainPersistQueue();
    });
  }

  function _doThreadMutation(entry) {
    var id = entry.payload.id;
    var isPut = entry.type === 'THREAD_PUT';
    var body = { revision: _threadRevisions[id] || 0 };
    if (isPut) body.thread = entry.payload.thread;
    fetch('/api/v1/threads/' + id, {
      method: isPut ? 'PUT' : 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (res) {
      if (res.status === 409) return _settleConflict(id);
      if (!res.ok) { _threadSaveFailed(id); return; }
      return res.json().then(function (data) {
        if (isPut) {
          _threadRevisions[id] = data.revision;
          _serverTitles[id] = entry.payload.thread.title;
        } else {
          delete _threadRevisions[id];
        }
        _conflicts = 0;
        _retryDelay = 2000;
        _forgetUnsaved(id);
        el('status-save').textContent = '';
        _persistQueue.shift();
        _persistRunning = false;
        _drainPersistQueue();
      });
    }).catch(function () { _threadSaveFailed(id); });
  }

  // A save that did not get through is tried again until it does. Meanwhile
  // this browser keeps the chat, so a reload or a closed window loses nothing.
  function _threadSaveFailed(id) {
    el('status-save').textContent = 'not saved, trying again';
    _savedThreads[id] = '';   // differs from any content: persistThreads sends it again
    _keepUnsaved(id);
    if (_persistQueue.length && _persistQueue[0].payload.id === id) _persistQueue.shift();
    _persistRunning = false;
    if (!_retryTimer) {
      _retryTimer = setTimeout(function () { _retryTimer = null; persistThreads(); }, _retryDelay);
      _retryDelay = Math.min(_retryDelay * 2, 30000);
    }
    _drainPersistQueue();
  }

  function _readUnsaved() {
    try { return JSON.parse(localStorage.getItem(UNSAVED_KEY)) || {}; }
    catch (e) { return {}; }
  }

  function _writeUnsaved(all) {
    _notKept = false;
    try {
      if (Object.keys(all).length) localStorage.setItem(UNSAVED_KEY, JSON.stringify(all));
      else localStorage.removeItem(UNSAVED_KEY);
    } catch (e) { _notKept = true; }   // private mode, or too big to keep here
  }

  function _keepUnsaved(id) {
    if (TC.unsavedRewinds[id]) return;   // an edit without a reply is not kept (app.js)
    const thread = TC.threads.find(function (t) { return t.id === id; });
    if (!thread) return;
    const all = _readUnsaved();
    all[id] = { revision: _threadRevisions[id] || 0, thread: _threadPayload(thread) };
    _writeUnsaved(all);
  }

  function _forgetUnsaved(id) {
    const all = _readUnsaved();
    if (!all[id]) return;
    delete all[id];
    _writeUnsaved(all);
  }

  function hasUnsaved() { return Object.keys(_readUnsaved()).length > 0; }

  // At startup, after the server's chats are in: put back what never reached it.
  function recoverUnsaved() {
    const all = _readUnsaved();
    for (const key in all) {
      const id = Number(key);
      const mine = all[key].thread;
      const theirs = TC.threads.find(function (t) { return t.id === id; });
      const newer = theirs && _threadRevisions[id] !== all[key].revision;
      if (newer && _continues(theirs.messages, mine.messages)) {   // the server has all of it
        _forgetUnsaved(id);
        continue;
      }
      TC.threads = TC.threads.filter(function (t) { return t !== theirs; });
      TC.threads.push(mine);   // the latest activity: last, so on top
      TC.threadCounter = Math.max(TC.threadCounter, id);
      if (newer) _reconcile(id, theirs);
      else _savedThreads[id] = '';
      if (mine.id !== id) _forgetUnsaved(id);
    }
    persistThreads();
  }

  // Another window saved this chat, or used the same id for a new one. Both
  // versions are kept.
  function _settleConflict(id) {
    return fetch('/api/v1/threads').then(function (res) {
      if (!res.ok) throw new Error('history unavailable');
      return res.json();
    }).then(function (data) {
      const theirs = data.threads.find(function (t) { return t.id === id; });
      if (++_conflicts > 5 || _cannotSettle(id, theirs)) { _handleConflict(); return; }
      // What was queued for this chat is out of date; persistThreads sends it anew.
      _persistQueue = _persistQueue.filter(function (e) { return e.payload.id !== id; });
      data.threads.forEach(function (t) { TC.threadCounter = Math.max(TC.threadCounter, t.id); });
      const redraw = _reconcile(id, theirs);
      _forgetUnsaved(id);
      renderSidebar();
      if (redraw && id === TC.activeThreadId) switchThread(id);
      _persistRunning = false;
      persistThreads();
      _drainPersistQueue();
    });
  }

  function _sameMessage(a, b) {
    return a.role === b.role && a.content === b.content && (a.ts || 0) === (b.ts || 0) &&
      (a.pick || 0) === (b.pick || 0) && (a.others || []).length === (b.others || []).length;
  }

  // `longer` holds everything `shorter` does, and maybe more after it.
  function _continues(longer, shorter) {
    return shorter.length <= longer.length &&
      shorter.every(function (m, i) { return _sameMessage(m, longer[i]); });
  }

  // Both windows gave the chat a new name, or the server refuses a chat it
  // has not changed: only a reload helps (AC-201).
  function _cannotSettle(id, theirs) {
    const mine = TC.threads.find(function (t) { return t.id === id; });
    if (!mine || !theirs) return false;
    if (theirs.revision === _threadRevisions[id]) return true;
    return mine.title !== theirs.title && mine.title !== _serverTitles[id] && theirs.title !== _serverTitles[id] &&
      _continues(mine.messages, theirs.messages) && _continues(theirs.messages, mine.messages);
  }

  // `theirs` is the server's version of chat `id`. Returns true when the
  // messages of the chat here changed.
  function _reconcile(id, theirs) {
    const mine = TC.threads.find(function (t) { return t.id === id; });
    if (!theirs) {   // deleted elsewhere: saved again as new, if it is still here
      delete _threadRevisions[id];
      if (mine) _savedThreads[id] = ''; else delete _savedThreads[id];
      return false;
    }
    const renamedHere = mine && mine.title !== _serverTitles[id];
    markHydrated([theirs]);
    if (!mine) {   // deleted here, but changed elsewhere since: it stays
      TC.threads.push(theirs);
      return false;
    }
    if (_continues(mine.messages, theirs.messages)) {
      if (!renamedHere) mine.title = theirs.title;
      return false;
    }
    const busy = id === TC.streamingThreadId || id === TC.unsavedRewindId ||
      !!(TC.streams && TC.streams[id]) || !!(TC.unsavedRewinds && TC.unsavedRewinds[id]);
    if (mine.messages.length && !busy && _continues(theirs.messages, mine.messages)) {
      mine.messages = theirs.messages;
      if (!renamedHere) mine.title = theirs.title;
      return true;
    }
    // They went different ways: this window's version becomes a chat of its own.
    if (window.CurrentChat) window.CurrentChat.commitPending();
    const to = ++TC.threadCounter;
    window.Catalog.copySelection(id, to);
    window.Drafts.move(id, to);
    if (window.Attachments) window.Attachments.move(id, to);
    if (mine.messages.length && _sameMessage(mine.messages[0], theirs.messages[0])) mine.title = capTitle(mine.title) + ' (2)';
    mine.id = to;
    ['activeThreadId', 'streamingThreadId', 'unsavedRewindId'].forEach(function (k) { if (TC[k] === id) TC[k] = to; });
    ['streams', 'unsavedRewinds', 'threadTps'].forEach(function (k) {
      if (TC[k] && Object.prototype.hasOwnProperty.call(TC[k], id)) {
        TC[k][to] = TC[k][id];
        delete TC[k][id];
      }
    });
    TC.threads.splice(TC.threads.indexOf(mine), 0, theirs);
    return false;
  }

  // --- ERD-DELTA v73: conflict handler — clear pending, latch page, write exact string ---
  function _handleConflict() {
    _conflictLatched = true;
    _persistQueue.forEach(function (e) { _savedThreads[e.payload.id] = ''; });
    _persistQueue.length = 0;             // clear pending snapshots
    el('status-save').textContent = 'history changed elsewhere — reload required'; // AC-147/AC-148
    _persistRunning = false;              // allow drain to exit (queue is empty, latch blocks)
    persistThreads();                     // keeps what was not saved in this browser
  }

  function persistThreads() {
    if (_conflictLatched) {   // nothing is sent until the reload, which picks these up
      TC.threads.forEach(function (t) { if (_fingerprint(t) !== _savedThreads[t.id]) _keepUnsaved(t.id); });
      return;
    }
    for (var i = 0; i < TC.threads.length; i++) {
      var t = TC.threads[i];
      if (TC.unsavedRewinds && TC.unsavedRewinds[t.id]) continue;
      if (_fingerprint(t) !== _savedThreads[t.id]) {
        _savedThreads[t.id] = _fingerprint(t);
        _enqueueMutation('THREAD_PUT', { id: t.id, thread: _threadPayload(t) });
      }
    }
    for (var key in _savedThreads) {
      if (!TC.threads.some(function (t) { return t.id === Number(key); })) {
        delete _savedThreads[key];
        _enqueueMutation('THREAD_DELETE', { id: Number(key) });
      }
    }
  }

  function saveThreadModelState() {
    var thread = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
    if (thread) {
      thread.model = el('model-select').value;
    }
  }

  function restoreThreadModelState(thread) {
    // History and the model list may arrive in either order. A bare id
    // must never override the identity check when history arrives last.
    window.Catalog.restoreSelection();
  }

  function addBubbleChrome(bubble, raw, ts, model, idx) {
    bubble.dataset.raw = raw;
    var metaText = '';
    if (ts) {
      var d = new Date(ts * 1000);
      var time = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
      var now = new Date();
      var sameDay = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
      metaText = sameDay ? time : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: d.getFullYear() !== now.getFullYear() ? 'numeric' : undefined }) + ' ' + time;
    }
    if (model) metaText += (metaText ? ' · ' : '') + model;
    if (metaText) {
      var meta = document.createElement('span');
      meta.className = 'bubble-meta';
      meta.setAttribute('data-testid', 'msg-meta');
      meta.setAttribute('data-meta', metaText);
      bubble.appendChild(meta);
    }
    var actions = document.createElement('span');
    actions.className = 'bubble-actions';
    var copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'b-act b-copy';
    copyBtn.title = 'Copy message';
    actions.appendChild(copyBtn);
    if (bubble.classList.contains('user')) {
      var editBtn = document.createElement('button');
      editBtn.type = 'button';
      editBtn.className = 'b-act b-edit';
      editBtn.title = 'Edit and resend from here';
      editBtn.setAttribute('data-testid', 'msg-edit-btn');
      actions.appendChild(editBtn);
    }
    if (typeof idx === 'number') {
      var delBtn = document.createElement('button');
      delBtn.type = 'button';
      delBtn.className = 'b-act b-del';
      delBtn.title = 'Delete message';
      delBtn.setAttribute('data-idx', String(idx));
      actions.appendChild(delBtn);
    }
    // First child so position:sticky can pin it to the top of the visible
    // part of a long message (a sticky element only moves within its parent,
    // downward from where it sits in the flow).
    bubble.insertBefore(actions, bubble.firstChild);
  }

function addSources(bubble, sources, notice) {
  var box = document.createElement('div');
  box.className = 'msg-sources';
  box.setAttribute('data-testid', 'msg-sources');
  if (notice) {
    var n = document.createElement('span');
    n.className = 'web-notice';
    n.setAttribute('data-testid', 'web-notice');
    n.textContent = notice;
    box.appendChild(n);
  }
  for (var i = 0; i < sources.length; i++) {
    var a = document.createElement('a');
    a.className = 'source-link';
    a.setAttribute('data-testid', 'source-link');
    var safeHref = _safeHttpHref(sources[i].url);
    if (safeHref) {
      a.href = safeHref;
    }
    a.target = '_blank';
    a.rel = 'noopener';
    a.textContent = '[' + (i + 1) + '] ' + (sources[i].title || sources[i].url);
    // Defense in depth: block navigation at click time too, in case the href
    // was tampered with after render.
    a.addEventListener('click', function (ev) {
      if (!_safeHttpHref(this.getAttribute('href') || '')) {
        ev.preventDefault();
      }
    });
    box.appendChild(a);
  }
  bubble.appendChild(box);
}

  function renderThreadMessages(thread) {
    var container = el('chat-container');
    var stream = TC.streams && TC.streams[thread.id];
    var live = stream ? (stream.liveBubbles || []) : [];
    var liveAt = stream ? (stream.liveAt || null) : null;
    var livePlaced = false;
    function placeLive() {
      for (var b = 0; b < live.length; b++) container.appendChild(live[b]);
      livePlaced = true;
    }
    for (var i = 0; i < thread.messages.length; i++) {
      var msg = thread.messages[i];
      if (live.length && liveAt && msg === liveAt.reply) { placeLive(); continue; }
      var bubble = document.createElement('div');
      bubble.className = 'chat-bubble ' + (msg.role === 'user' ? 'user' : 'reply');
      bubble.setAttribute('data-testid', msg.role === 'user' ? 'msg-user' : 'msg-assistant');
      // The copy source has to match what renderReply stores while streaming:
      // citations normalized, reasoning stripped. Handing addBubbleChrome the
      // untouched msg.content is why copying a reply that came back from
      // history pasted raw <think> tags — the live path stripped, this one
      // never did. User text is copied verbatim; only replies carry reasoning.
      var copySource = String(msg.content || '');
      if (msg.role === 'assistant') {
        // AC-92: normalize Qwen 【N†…】 citations to [N] on the reload path,
        // matching renderReply's live-stream transform in app.js.
        var content = copySource.replace(/【(\d+)[†‡]?[^】]*】/g, '[$1]');
        bubble.innerHTML = MD.renderThink(content);
        copySource = MD.stripThink(content);
        if (msg.picture) window.Pictures.show(bubble, msg);
      } else {
        bubble.textContent = msg.content;
      }
      addBubbleChrome(bubble, copySource, msg.ts || 0, msg.role === 'assistant' ? (msg.model || '') : '', i);
      if (msg.role === 'user' && msg.attachments && msg.attachments.length > 0) {
        for (var ai = 0; ai < msg.attachments.length; ai++) {
          var file = msg.attachments[ai];
          if (window.Attachments && typeof window.Attachments.label === 'function') {
            bubble.appendChild(window.Attachments.label(file));
          } else {
            const fallbackSpan = document.createElement('span');
            fallbackSpan.className = 'attachment-saved';
            fallbackSpan.setAttribute('data-testid', 'attachment-saved');
            fallbackSpan.textContent = file.name + ' (' + file.size + ' bytes)';
            fallbackSpan.style.display = 'inline-block';
            fallbackSpan.style.marginRight = '0.75em';
            bubble.appendChild(fallbackSpan);
          }
        }
      }
      if (msg.role === 'assistant' && msg.sources && msg.sources.length) addSources(bubble, msg.sources, '');
      if (msg.role === 'assistant') window.FolderSteps.show(bubble, msg.steps);
      container.appendChild(bubble);
      window.Answers.show(bubble, thread, msg);
      if (msg.copied_from) addCopyLine(container, msg.copied_from);
      if (live.length && liveAt && !liveAt.reply && msg === liveAt.question) placeLive();
    }
    if (!livePlaced) placeLive();
    container.scrollTop = container.scrollHeight;
  }

  function highlightSearchHits() {
    var container = el('chat-container');
    if (!threadSearchQuery) { hitElements = []; updateHitNav(); return; }
    var walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, null, false);
    var textNodes = [];
    var node;
    while ((node = walker.nextNode())) {
      textNodes.push(node);
    }
    var firstMark = null;
    for (var i = 0; i < textNodes.length; i++) {
      var tn = textNodes[i];
      if (!tn.parentNode || tn.parentNode.closest('.answer-bar, .unanswered, .copy-line')) continue;
      var p = tn.parentNode;
      var insideMark = false;
      while (p && p !== container) {
        if (p.tagName === 'MARK') { insideMark = true; break; }
        p = p.parentNode;
      }
      if (insideMark) continue;
      var text = tn.textContent;
      var lowerText = text.toLowerCase();
      var query = threadSearchQuery;
      var idx = lowerText.indexOf(query);
      if (idx === -1) continue;
      var fragment = document.createDocumentFragment();
      var lastIndex = 0;
      while (idx !== -1) {
        if (idx > lastIndex) {
          fragment.appendChild(document.createTextNode(text.substring(lastIndex, idx)));
        }
        var mark = document.createElement('mark');
        mark.className = 'search-hit';
        mark.setAttribute('data-testid', 'search-hit');
        mark.textContent = text.substring(idx, idx + query.length);
        fragment.appendChild(mark);
        if (!firstMark) firstMark = mark;
        lastIndex = idx + query.length;
        idx = lowerText.indexOf(query, lastIndex);
      }
      if (lastIndex < text.length) {
        fragment.appendChild(document.createTextNode(text.substring(lastIndex)));
      }
      tn.parentNode.replaceChild(fragment, tn);
    }
    hitElements = Array.prototype.filter.call(document.querySelectorAll('mark.search-hit'), function (m) { return m.getClientRects().length > 0; });
    hitIndex = 0;
    updateHitNav();
  }

  function updateHitNav() {
    var nav = document.querySelector('.search-hit-nav');
    if (!nav) return;
    if (hitElements.length === 0) { nav.hidden = true; return; }
    nav.hidden = false;
    var countSpan = document.querySelector('[data-testid="search-hit-count"]');
    if (countSpan) countSpan.textContent = hitElements.length ? (hitIndex + 1) + '/' + hitElements.length : '0/0';
    hitElements.forEach(el => el.classList.remove('current'));
    if (hitElements.length > 0) {
      hitElements[hitIndex].classList.add('current');
      hitElements[hitIndex].scrollIntoView({ block: 'center' });
    }
  }

  function gotoHit(delta) {
    if (hitElements.length === 0) return;
    hitIndex = (hitIndex + delta % hitElements.length + hitElements.length) % hitElements.length;
    updateHitNav();
  }

  function pairSpan(thread, idx) {
    var msg = thread.messages[idx];
    if (msg.role === 'user' && idx + 1 < thread.messages.length && thread.messages[idx + 1].role === 'assistant') return 2;
    if (msg.role === 'assistant' && idx > 0 && thread.messages[idx - 1].role === 'user') return 2;
    return 1;
  }

  function confirmDelete(text, onConfirm) {
    var modal = el('delete-confirm-modal');
    el('delete-confirm-text').textContent = text;
    modal.hidden = false;
    // onclick assignment (not addEventListener) so repeat opens replace the
    // previous callbacks instead of stacking them.
    el('delete-cancel').onclick = function () { modal.hidden = true; };
    el('delete-confirm').onclick = function () {
      modal.hidden = true;
      onConfirm();
    };
  }

  function deleteMessagePair(idx) {
    var thread = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
    if (!thread || idx < 0 || idx >= thread.messages.length) return;
    // A delete re-renders the container, which would orphan the live stream
    // bubbles and shift the indices the done-handler is about to use.
    if (TC.streams && TC.streams[thread.id]) return;
    var span = pairSpan(thread, idx);
    var start = span === 2 && thread.messages[idx].role === 'assistant' ? idx - 1 : idx;
    var kept = thread.messages.slice(start, start + span).reduce(function (n, m) { return n + (m.others || []).length; }, 0);
    confirmDelete(
      'Delete this message' + (span === 2 ? ' pair' : '') + (kept ? ' and all ' + (kept + 1) + ' answers' : '') + '?',
      function () { doDeleteMessagePair(idx); }
    );
  }

  function doDeleteMessagePair(idx) {
    var thread = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
    if (!thread || idx < 0 || idx >= thread.messages.length) return;
    var span = pairSpan(thread, idx);
    var start = idx;
    if (span === 2 && thread.messages[idx].role === 'assistant') start = idx - 1;
    thread.messages.splice(start, span);
    persistThreads();
    var container = el('chat-container');
    container.innerHTML = '';
    container.classList.toggle('show-thinking', TC.showThinking);
    renderThreadMessages(thread);
  }

  // When each listed chat was last used, in list order (oldest first). A chat
  // is never older than one listed below it: a chat moved up by being copied,
  // or left with only older messages after a delete, keeps its place.
  function lastUsedTimes() {
    var latest = 0;
    return TC.threads.map(function (t) {
      var last = t.messages[t.messages.length - 1];
      latest = Math.max(latest, last ? (last.ts || 0) * 1000 : Date.now());
      return latest;
    });
  }

  function dateGroup(ms) {
    if (!ms) return 'Older';
    var day = new Date();
    day.setHours(0, 0, 0, 0);
    if (ms >= day.getTime()) return 'Today';
    day.setDate(day.getDate() - 1);
    if (ms >= day.getTime()) return 'Yesterday';
    day.setDate(day.getDate() - 6);
    if (ms >= day.getTime()) return 'Last 7 days';
    var d = new Date(ms);
    return d.toLocaleDateString(undefined, d.getFullYear() === new Date().getFullYear()
      ? { month: 'long' } : { month: 'long', year: 'numeric' });
  }

  function renderSidebar() {
    var threadListEl = el('thread-list');
    threadListEl.innerHTML = '';
    var times = lastUsedTimes();
    var group = '';
    for (var i = TC.threads.length - 1; i >= 0; i--) {
      (function (thread) {
        if (threadSearchQuery) {
          var titleMatch = thread.title.toLowerCase().includes(threadSearchQuery);
          var msgMatch = false;
          for (var m = 0; m < thread.messages.length; m++) {
            if (thread.messages[m].content.toLowerCase().includes(threadSearchQuery)) { msgMatch = true; break; }
          }
          if (!titleMatch && !msgMatch) return;
        }
        var label = dateGroup(times[i]);
        if (label !== group) {
          group = label;
          var heading = document.createElement('div');
          heading.className = 'thread-group';
          heading.setAttribute('data-testid', 'thread-group');
          heading.textContent = label;
          threadListEl.appendChild(heading);
        }
        var item = document.createElement('div');
        item.className = 'thread-item' + (thread.id === TC.activeThreadId ? ' active' : '');
        item.setAttribute('data-testid', 'thread-item');
        // AC-121: exactly one row carries data-active="true".
        item.setAttribute('data-active', thread.id === TC.activeThreadId ? 'true' : 'false');
        item.setAttribute('data-thread-id', thread.id);

        var title = document.createElement('span');
        title.className = 'thread-title';
        title.textContent = thread.title;
        item.appendChild(title);

        var actions = document.createElement('span');
        actions.className = 'thread-actions';
        var renBtn = document.createElement('button');
        renBtn.type = 'button';
        renBtn.className = 't-act t-ren';
        renBtn.title = 'Rename';
        renBtn.setAttribute('data-testid', 'thread-rename-btn');
        var delBtn = document.createElement('button');
        delBtn.type = 'button';
        delBtn.className = 't-act t-del';
        delBtn.title = 'Delete';
        delBtn.setAttribute('data-testid', 'thread-delete-btn');
        actions.appendChild(renBtn);
        actions.appendChild(delBtn);
        item.appendChild(actions);

        item.addEventListener('click', function () { switchThread(thread.id); });
        renBtn.addEventListener('click', function (e) {
          e.stopPropagation();
          startRename(thread, title, item);
        });
        delBtn.addEventListener('click', function (e) {
          e.stopPropagation();
          deleteThread(thread.id);
        });

        threadListEl.appendChild(item);
      })(TC.threads[i]);
    }
    if (threadSearchQuery && !group) {
      const none = document.createElement('div');
      none.className = 'thread-group';
      none.setAttribute('data-testid', 'no-hits');
      none.textContent = 'No chats found';
      threadListEl.appendChild(none);
    }
    // AC-119: every path that re-renders the sidebar also re-syncs the header
    // (switch, create, delete, retitle, sidebar rename).
    if (window.CurrentChat) window.CurrentChat.refresh();
    if (window.Folder) window.Folder.refresh();
    if (window.ContextUse) window.ContextUse.refresh();
    window.Drafts.sync();
    if (window.Attachments) window.Attachments.sync();
  }

  function startRename(thread, titleEl, itemEl) {
    var inp = document.createElement('input');
    inp.className = 'thread-rename';
    inp.setAttribute('data-testid', 'thread-rename-input');
    inp.value = thread.title;
    itemEl.replaceChild(inp, titleEl);
    inp.focus();
    inp.select();
    var done = false;
    function commit() {
      if (done) return;
      done = true;
      var v = inp.value.trim();
      if (v) {
        thread.title = v;
        persistThreads();
      }
      renderSidebar();
    }
    inp.addEventListener('click', function (e) { e.stopPropagation(); });
    inp.addEventListener('keydown', function (e) {
      e.stopPropagation();
      if (e.key === 'Enter') commit();
      if (e.key === 'Escape') { done = true; renderSidebar(); }
    });
    inp.addEventListener('blur', commit);
  }

  function deleteThread(id) {
    confirmDelete('Delete this chat?', function () {
      // Deleting a thread with an active stream: stop only that thread's
      // stream so the reply doesn't keep landing in an object that's about
      // to be dropped, and drop its per-thread stream state.
      if (TC.streams && TC.streams[id]) {
        const streamEntry = TC.streams[id];
        if (streamEntry.controller) streamEntry.controller.abort();
        if (streamEntry.timer != null) clearTimeout(streamEntry.timer);
        delete TC.streams[id];
      }
      if (TC.threadTps) delete TC.threadTps[id];
      if (TC.unsavedRewinds) delete TC.unsavedRewinds[id];
      if (window.Attachments) window.Attachments.drop(id);
      _forgetUnsaved(id);
      TC.threads = TC.threads.filter(function (t) { return t.id !== id; });
      window.Drafts.drop(id);
      // Re-render the sidebar immediately so the UI reflects the survivors.
      renderSidebar();
      // Enqueue a revisioned PUT with the survivor snapshot to persist the change.
      persistThreads();
      if (TC.activeThreadId === id) {
        if (TC.threads.length) {
          // AC-122/123: fall back to the NEWEST remaining thread — the row the
          // sidebar renders at the top — not the oldest.
          switchThread(TC.threads[TC.threads.length - 1].id);
        } else {
          createThread();
        }
      }
    });
  }

  // Titles are stored in full and truncated at render time by
  // .thread-title's text-overflow — baking '...' into the string at 30 chars
  // made a widened sidebar unable to ever reveal more, and pushed the ellipsis
  // into the header title and its tooltip too. TITLE_CAP only stops a
  // pathological first message from becoming a pathological title.
  var TITLE_CAP = 120;

  function capTitle(text) {
    return text.length > TITLE_CAP ? text.substring(0, TITLE_CAP) : text;
  }

  function updateTitle(thread, firstMessage) {
    thread.title = capTitle(firstMessage.trim());
    renderSidebar();
  }

  function maybeRetitle(thread) {
    var generic = thread.title === 'New Chat' ||
      (/^(hi+|hello|hey|yo|sup|test)\b/i.test(thread.title) && thread.title.length <= 12);
    if (!generic) return;
    var reply = null;
    for (var i = 0; i < thread.messages.length; i++) {
      if (thread.messages[i].role === 'assistant') { reply = thread.messages[i]; break; }
    }
    if (!reply) return;
    var t = MD.stripThink(reply.content).replace(/[#*`>_]/g, '').replace(/\s+/g, ' ').trim();
    if (t) {
      thread.title = capTitle(t);
      renderSidebar();
    }
  }

  function createThread() {
    if (threadSearchQuery) {   // or the new chat would be hidden by the search
      threadSearchQuery = '';
      el('thread-search').value = '';
      renderSidebar();
    }
    const open = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
    if (open && !open.messages.length && open.title === 'New Chat' && !open.folder &&
        open.id === _fresh.id && el('model-select').value === _fresh.model && TC.streamingThreadId !== open.id &&
        !(TC.streams && TC.streams[open.id]) &&
        !el('message-input').value.trim() && !(window.Attachments && window.Attachments.waiting())) {
      el('message-input').focus();   // already in a new, empty chat
      return;
    }
    TC.threadCounter++;
    var modelSelect = el('model-select');
    var thread = {
      id: TC.threadCounter,
      title: 'New Chat',
      messages: [],
      model: '',
      locked: false
    };
    TC.threads.push(thread);
    TC.activeThreadId = thread.id;
    if (window.App && typeof window.App.syncStreamControls === 'function') window.App.syncStreamControls();
    var container = el('chat-container');
    container.innerHTML = '';
    container.classList.toggle('show-thinking', TC.showThinking);
    modelSelect.disabled = false;
    window.Catalog.restoreSelection();
    renderSidebar();
    el('message-input').focus();
    _fresh = { id: thread.id, model: modelSelect.value };
    persistThreads();
  }

  // Copy the chat up to and including this message into a new chat, so a side
  // question can go its own way. The original is untouched.
  function branchThread(thread, msg) {
    var at = thread.messages.indexOf(msg);
    if (at === -1) return;
    TC.threadCounter++;
    var copy = {
      id: TC.threadCounter,
      title: capTitle('\u21b3 ' + thread.title.replace(/^\u21b3 /, '')),
      messages: JSON.parse(JSON.stringify(thread.messages.slice(0, at + 1))),
      model: thread.model || '',
      locked: false
    };
    copy.messages.forEach(function (m) { delete m.copied_from; });
    copy.messages[at].copied_from = { id: thread.id, title: thread.title };
    if (thread.folder) copy.folder = thread.folder;
    window.Catalog.copySelection(thread.id, copy.id);
    TC.threads.push(copy);
    switchThread(copy.id);
    persistThreads();
    el('message-input').focus();
  }

  // Marks where a copied chat leaves its original, with the way back.
  function addCopyLine(container, from) {
    var line = document.createElement('div');
    line.className = 'copy-line';
    line.setAttribute('data-testid', 'copy-line');
    var text = document.createElement('span');
    text.textContent = 'New chat, copied up to here from \u201c' + from.title + '\u201d';
    line.appendChild(text);
    if (TC.threads.some(function (t) { return t.id === from.id; })) {
      var back = document.createElement('button');
      back.type = 'button';
      back.className = 'answer-link';
      back.textContent = 'Back to original';
      back.setAttribute('data-testid', 'copy-back');
      back.addEventListener('click', function () { switchThread(from.id); });
      line.appendChild(back);
    }
    container.appendChild(line);
  }

  function switchThread(id) {
    // AC-118: an open header rename belongs to the thread being left, so it
    // has to land before activeThreadId moves.
    if (window.CurrentChat) window.CurrentChat.commitPending();
    saveThreadModelState();
    TC.activeThreadId = id;
    var container = el('chat-container');
    container.innerHTML = '';
    container.classList.toggle('show-thinking', TC.showThinking);
    var thread = TC.threads.find(function (t) { return t.id === id; });
    if (thread) {
      renderThreadMessages(thread);
      restoreThreadModelState(thread);
      highlightSearchHits();
      if (window.App && typeof window.App.scrollToBottom === 'function') {
        window.App.scrollToBottom(true);
      } else {
        container.scrollTop = container.scrollHeight;
      }
      if (window.App && typeof window.App.syncStreamControls === 'function') window.App.syncStreamControls();
    }
    renderSidebar();
  }

  if (document.getElementById('thread-search')) {
    document.getElementById('thread-search').addEventListener('input', function (e) {
      threadSearchQuery = e.target.value.toLowerCase().trim();
      renderSidebar();
      var container = el('chat-container');
      container.innerHTML = '';
      container.classList.toggle('show-thinking', TC.showThinking);
      var thread = TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
      if (thread) {
        renderThreadMessages(thread);
      }
      highlightSearchHits();
    });
  }

  // Back on the network: do not wait for the next try.
  window.addEventListener('online', function () { persistThreads(); });
  window.addEventListener('beforeunload', function (e) { if (_notKept) e.preventDefault(); });

  var prevBtn = document.querySelector('[data-testid="search-prev-btn"]');
  var nextBtn = document.querySelector('[data-testid="search-next-btn"]');
  if (prevBtn) prevBtn.addEventListener('click', function () { gotoHit(-1); });
  if (nextBtn) nextBtn.addEventListener('click', function () { gotoHit(1); });

  return {
    addSources: addSources,
    persistThreads: persistThreads,
    saveThreadModelState: saveThreadModelState,
    restoreThreadModelState: restoreThreadModelState,
    addBubbleChrome: addBubbleChrome,
    renderThreadMessages: renderThreadMessages,
    deleteMessagePair: deleteMessagePair,
    renderSidebar: renderSidebar,
    updateTitle: updateTitle,
    maybeRetitle: maybeRetitle,
    createThread: createThread,
    branchThread: branchThread,
    switchThread: switchThread,
    lockThread: function (thread) {
      if (!thread || thread.locked) return;
      thread.locked = true;
    },
    // ERD-DELTA v73: hook for app.js to install the GET revision before any mutation can enqueue
    setHydratedRevision: setHydratedRevision,
    markHydrated: markHydrated,
    hasUnsaved: hasUnsaved,
    recoverUnsaved: recoverUnsaved
  };
})();


