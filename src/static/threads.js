window.TC = {
  threads: [],
  activeThreadId: null,
  threadCounter: 0,
  streaming: false,
  streamingThreadId: null,
  liveBubbles: null,
  // The message a live reply takes the place of, when a question is asked again.
  liveAt: null,
  currentController: null,
  showThinking: false,
  modelLoading: false,
  // Thread whose edit-and-resend has no reply yet; its saves are held.
  unsavedRewindId: null
};

let threadSearchQuery = '';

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
var _conflictLatched = false;       // true after a 409 — blocks every later PUT/DELETE until reload
var _savedThreads = {};             // chat id -> fingerprint of its last queued content
var _threadRevisions = {};          // chat id -> last accepted revision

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
    }), locked: !!t.locked, folder: t.folder || '' });
  }

  function _threadPayload(t) {
    return { id: t.id, title: t.title, messages: t.messages.map(function (m) {
      const copy = Object.assign({}, m);
      if (copy.attachments) copy.attachments = copy.attachments.map(function (a) { return Object.assign({}, a); });
      return copy;
    }), model: t.model || '', locked: !!t.locked, folder: t.folder || undefined };
  }

  function markHydrated(threads) {
    for (var i = 0; i < threads.length; i++) {
      var t = threads[i];
      _savedThreads[t.id] = _fingerprint(t);
      _threadRevisions[t.id] = t.revision || 0;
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
      if (res.status === 409) {
        return res.json().then(function () { _handleConflict(); });
      }
      if (!res.ok) { _threadSaveFailed(id); return; }
      return res.json().then(function (data) {
        if (isPut) { _threadRevisions[id] = data.revision; } else { delete _threadRevisions[id]; }
        el('status-save').textContent = '';
        _persistQueue.shift();
        _persistRunning = false;
        _drainPersistQueue();
      });
    }).catch(function () { _threadSaveFailed(id); });
  }

  function _threadSaveFailed(id) {
    el('status-save').textContent = 'not saved';
    delete _savedThreads[id];
    _persistQueue.shift();
    _persistRunning = false;
    _drainPersistQueue();
  }

  // --- ERD-DELTA v73: conflict handler — clear pending, latch page, write exact string ---
  function _handleConflict() {
    _conflictLatched = true;
    _persistQueue.length = 0;             // clear pending snapshots
    el('status-save').textContent = 'history changed elsewhere — reload required'; // AC-147/AC-148
    _persistRunning = false;              // allow drain to exit (queue is empty, latch blocks)
  }

  function persistThreads() {
    for (var i = 0; i < TC.threads.length; i++) {
      var t = TC.threads[i];
      if (t.id === TC.unsavedRewindId) continue;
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
    var live = TC.streaming && thread.id === TC.streamingThreadId ? (TC.liveBubbles || []) : [];
    var livePlaced = false;
    function placeLive() {
      for (var b = 0; b < live.length; b++) container.appendChild(live[b]);
      livePlaced = true;
    }
    for (var i = 0; i < thread.messages.length; i++) {
      var msg = thread.messages[i];
      if (live.length && TC.liveAt && msg === TC.liveAt.reply) { placeLive(); continue; }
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
      if (live.length && TC.liveAt && !TC.liveAt.reply && msg === TC.liveAt.question) placeLive();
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
    if (TC.streaming && thread.id === TC.streamingThreadId) return;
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
    // AC-119: every path that re-renders the sidebar also re-syncs the header
    // (switch, create, delete, retitle, sidebar rename).
    if (window.CurrentChat) window.CurrentChat.refresh();
    if (window.Folder) window.Folder.refresh();
    if (window.ContextUse) window.ContextUse.refresh();
    window.Drafts.sync();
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
      // Deleting the thread a stream is writing into: stop the stream so the
      // reply doesn't keep landing in an object that's about to be dropped.
      if (TC.streaming && id === TC.streamingThreadId && TC.currentController) {
        TC.currentController.abort();
      }
      if (id === TC.activeThreadId && window.Attachments && typeof window.Attachments.reset === 'function') {
        window.Attachments.reset();
      }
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

  // atStartup: the page made this chat itself because there was no history, so
  // files already picked belong to it. A chat the user opens starts empty.
  function createThread(atStartup) {
    if (!atStartup && window.Attachments && typeof window.Attachments.reset === 'function') window.Attachments.reset();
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
    var container = el('chat-container');
    container.innerHTML = '';
    container.classList.toggle('show-thinking', TC.showThinking);
    modelSelect.disabled = false;
    window.Catalog.restoreSelection();
    renderSidebar();
    el('message-input').focus();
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
    if (window.Attachments && typeof window.Attachments.reset === 'function') window.Attachments.reset();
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
    markHydrated: markHydrated
  };
})();


