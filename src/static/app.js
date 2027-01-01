    (function () {
      var TC = window.TC;
      var MD = window.MD;
      var Threads = window.Threads;
      var FALLBACK_REPLY = 'Sorry, something went wrong. Please try again.';

      var form = document.getElementById('chat-form');
      var input = document.getElementById('message-input');
      var container = document.getElementById('chat-container');
      var sendBtn = document.getElementById('send-btn');
      var thinkToggle = document.getElementById('think-toggle');
      var webToggle = document.getElementById('web-toggle');
      var webArmed = false;
      function showWebArmed() {
        webToggle.classList.toggle('active', webArmed);
        webToggle.setAttribute('aria-pressed', String(webArmed));
      }
      webToggle.addEventListener('click', function () {
        webArmed = !webArmed;
        showWebArmed();
      });
      var modelSelect = document.getElementById('model-select');
      var newThreadBtn = document.getElementById('new-thread-btn');
      var activeModelSource = document.getElementById('active-model-source');

      const MAX_MESSAGE_CHARS = 32000;   // the most the server takes (D-166)
      const MAX_ATTACHMENTS = 10;
      let attachmentsBusy = false;

      function readPendingAttachments() {
        if (!window.Attachments || typeof window.Attachments.read !== 'function') return null;
        try { return window.Attachments.read(); } catch (e) { return null; }
      }

      function modelReady() {
        var selectedOption = modelSelect.options[modelSelect.selectedIndex];
        return !!(modelSelect.value && selectedOption && selectedOption.dataset.loaded === 'true' &&
            !selectedOption.parentElement.disabled);
      }

      function getActiveThread() {
        return TC.threads.find(function (t) { return t.id === TC.activeThreadId; });
      }

      function collectAttachmentDocs(thread, pending) {
        if (!window.Attachments || typeof window.Attachments.documentsFor !== 'function') return [];
        const past = thread.messages
          .filter(function (m) { return m.role === 'user' && Array.isArray(m.attachments) && m.attachments.length > 0; })
          .map(function (m) { return m.attachments; });
        return window.Attachments.documentsFor(thread.messages, pending || []);
      }

      function addAttachmentLabels(bubble, pending) {
        if (!pending || !pending.length) return;
        for (let i = 0; i < pending.length; i++) {
          bubble.appendChild(window.Attachments.label(pending[i]));
        }
      }

      var statusModel = document.getElementById('status-model');
      var statusRam = document.getElementById('status-ram');
      var statusTps = document.getElementById('status-tps');

      function syncStreamControls() {
        var activeId = TC.activeThreadId;
        var stream = TC.streams && TC.streams[activeId];
        if (stream) {
          sendBtn.type = 'button';
          sendBtn.textContent = 'Stop';
          sendBtn.classList.add('stop');
          sendBtn.disabled = false;
          statusTps.textContent = stream.tpsText || '';
          return;
        }
        var currentOpt = modelSelect.options[modelSelect.selectedIndex];
        var currentLoaded = !!(currentOpt && currentOpt.dataset.loaded === 'true' &&
          !currentOpt.parentElement.disabled);
        sendBtn.type = 'submit';
        sendBtn.textContent = 'Send';
        sendBtn.classList.remove('stop');
        sendBtn.disabled = modelSelect.disabled || !currentLoaded;
        statusTps.textContent = (TC.threadTps && TC.threadTps[activeId]) || '';
      }

      function pollStatus() {
        // Status glyph must reflect ACTUAL ready state (dataset.loaded on the
        // selected option, and its group not disabled), not merely that a
        // dropdown value exists.
        var currentOpt = modelSelect.options[modelSelect.selectedIndex];
        var currentLoaded = !!(currentOpt && currentOpt.dataset.loaded === 'true' &&
          !currentOpt.parentElement.disabled);
        if (!modelSelect.value) {
          statusModel.textContent = 'no model';
        } else {
          statusModel.textContent = currentOpt && currentOpt.dataset.identity ? currentOpt.textContent : (currentLoaded ? '● ' : '○ ') + modelSelect.value;
        }
        statusModel.classList.toggle('ok', currentLoaded);
        // Send disabled unless a loaded model is selected. Guard: during
        // streaming the Send button IS the Stop button — must stay clickable.
        syncStreamControls();
        updateSourceIndicator();
        fetch('/api/v1/status')
          .then(function (r) { return r.json(); })
          .then(function (d) {
            statusRam.textContent = 'RAM ' + d.ram_used_gb + '/' + d.ram_total_gb + ' GB';
            webToggle.disabled = !d.web_configured;
            if (webToggle.disabled) { webArmed = false; showWebArmed(); }
          })
          .catch(function () { statusRam.textContent = ''; });
      }

      function updateSourceIndicator() {
        if (!activeModelSource) return;
        var sel = modelSelect.options[modelSelect.selectedIndex];
        var group = sel && sel.parentElement;
        var viaRouter = !!(group && group.tagName === 'OPTGROUP' &&
          !group.disabled && /Vortex/.test(group.label));
        activeModelSource.textContent = viaRouter ? 'via Vortex' : 'via local';
      }

      setInterval(pollStatus, 5000);
      pollStatus();

      // Bubble helpers
      function appendBubble(text, type, forceScroll) {
        noteScroll();
        var bubble = document.createElement('div');
        bubble.className = 'chat-bubble ' + type;
        bubble.textContent = text;
        bubble.setAttribute('data-testid',
          type === 'user' ? 'msg-user' : type === 'error' ? 'msg-error' : 'msg-assistant');
        container.appendChild(bubble);
        scrollToBottom(forceScroll);
        return bubble;
      }

      // Follow the reply until the user scrolls up to read, and again once they
      // are back at the bottom. Not judged by the distance from the bottom: a
      // new paragraph or list item adds more than a line at once.
      let following = true;
      let lastTop = 0;
      function noteScroll() {
        if (container.scrollHeight - container.scrollTop - container.clientHeight <= 24) following = true;
        else if (container.scrollTop < lastTop) following = false;
        lastTop = container.scrollTop;
      }
      container.addEventListener('scroll', noteScroll);

      function scrollToBottom(force) {
        if (force) following = true;
        if (!following) return;
        container.scrollTop = container.scrollHeight;
        lastTop = container.scrollTop;
      }

      container.addEventListener('load', function (e) {
        if (e.target && e.target.tagName === 'IMG' && following) {
          container.scrollTop = container.scrollHeight;
          lastTop = container.scrollTop;
        }
      }, true);

      function renderReply(bubble, text, live) {
        // Qwen/Alibaba models emit citations as 【N†anchor】; normalize to [N]
        // so users see plain numbers matching the source list under the reply.
        text = text.replace(/【(\d+)[†‡]?[^】]*】/g, '[$1]');
        var html = MD.renderThink(text);
        var visible = html.replace(/<span class=\"think-content\"[^>]*>[\s\S]*?<\/span>/g, '').replace(/<[^>]+>/g, '').trim();
        // Nothing but reasoning so far: keep the placeholder, with the reasoning
        // under it, so the thinking button shows it while it arrives.
        bubble.innerHTML = visible === '' ? 'thinking...' + html : html;
        bubble.dataset.raw = MD.stripThink(text);
        if (live) appendStreamCursor(bubble);
      }

      modelSelect.addEventListener('change', function () {
        updateSourceIndicator();
      });

      function appendStreamCursor(bubble) {
        var el = bubble;
        while (el.lastElementChild && el.lastElementChild.tagName !== 'HR' &&
               !el.lastElementChild.classList.contains('copy-btn')) {
          el = el.lastElementChild;
        }
        var c = document.createElement('span');
        c.className = 'stream-cursor';
        el.appendChild(c);
      }

      // Auto-grow the textarea up to ~40vh so a multi-line paste (markdown
      // blocks, code) is readable without hiding the messages behind a
      // scrolling wall.
      function autogrow() {
        input.style.height = 'auto';
        var cap = Math.round(window.innerHeight * 0.4);
        var borders = input.offsetHeight - input.clientHeight; // not part of scrollHeight
        input.style.height = Math.min(input.scrollHeight + borders, cap) + 'px';
      }
      input.addEventListener('input', autogrow);
      autogrow();

      // Enter-to-send (AC-152, v104): plain Enter dispatches the same submit
      // event the Send button takes — including the no-model / unloaded-model
      // guards in the form submit handler. Shift+Enter is the native textarea
      // newline (AC-168); Ctrl/Cmd+Enter stay no-ops (AC-153/154 retired, still
      // non-sending in v104). During IME composition Enter confirms the
      // composition, never sends.
      input.addEventListener('keydown', function (e) {
        if (e.key !== 'Enter' || e.shiftKey || e.ctrlKey || e.metaKey || e.isComposing) {
          return;
        }
        e.preventDefault();
        form.dispatchEvent(new Event('submit', { cancelable: true }));
      });

      // Stop button
      sendBtn.addEventListener('click', function (e) {
        if (e.detail > 1) { e.preventDefault(); return; }   // the second half of a double-click on Send
        const stream = TC.streams && TC.streams[TC.activeThreadId];
        if (stream && stream.controller) stream.controller.abort();
      });

      // Chat form submit
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        sendMessage(input.value.trim(), null);
      });

      function composerError(text) {
        if (window.Attachments && window.Attachments.error) window.Attachments.error(text);
      }

      // Send `message` in the active thread. `rewindIdx` is null for a normal
      // send; for edit-and-resend it is the index of the edited message, which
      // is replaced along with everything after it. The replaced messages stay
      // on disk, and come back if no reply arrives.
      // `again` asks a stored question once more: {thread, question, reply,
      // model}. The new answer joins `reply` (answers.js), or becomes the
      // first one when the question never got any; nothing else changes.
      // Returns a promise when a request was made.
      function sendMessage(message, rewindIdx, again) {
        const targetThread = again ? again.thread : getActiveThread();
        if (!targetThread) return;
        if (TC.streams && TC.streams[targetThread.id]) return;
        if (!message) return;

        // No model chosen (fresh chat, nothing loaded): don't hit /api/v1/chat
        // with an unset model — the server would return a bare 422 the UI has
        // no handler for. Focus the selector so the fix is one keystroke away.
        if (!again && !modelReady()) {
          appendBubble('Pick a model from the dropdown before sending.', 'error');
          modelSelect.focus();
          return;
        }

        const length = Array.from(message).length;   // counted as the server does: an emoji is one
        if (length > MAX_MESSAGE_CHARS) {
          composerError('This message is too long: ' + length.toLocaleString('en-US') + ' characters. The most is '
            + MAX_MESSAGE_CHARS.toLocaleString('en-US') + '. Shorten it, or send it in parts.');
          return;
        }

        if (attachmentsBusy) return;
        let pending = again ? (again.question.attachments || []) : readPendingAttachments();
        if (pending === null) {
          if (window.Attachments && window.Attachments.errorBusy) window.Attachments.errorBusy();
          return;
        }

        const currentThread = targetThread;
        const isEdit = rewindIdx !== null;
        const addedAttachments = pending;
        const originalMessages = currentThread.messages.slice();
        const originalTitle = currentThread.title;
        // What the model sees as history: everything before this message.
        const base = again ? originalMessages.slice(0, originalMessages.indexOf(again.question))
          : isEdit ? originalMessages.slice(0, rewindIdx) : originalMessages;
        if (isEdit) {
          // The edited message's attachments ride along with the new one.
          const edited = originalMessages[rewindIdx];
          if (Array.isArray(edited.attachments)) pending = edited.attachments.concat(pending);
          if (pending.length > MAX_ATTACHMENTS) {
            composerError('Maximum ' + MAX_ATTACHMENTS + ' attachments per message');
            return;
          }
        }
        const drawing = window.Pictures.isModel(again ? again.model.id : modelSelect.value);
        if (drawing && pending.length) {
          composerError('A picture model cannot use files. Remove them, or pick a chat model.');
          return;
        }
        const attachmentDocs = collectAttachmentDocs({ messages: base }, pending);
        const room = window.FileRoom.share(attachmentDocs);
        if (room > 1) {
          composerError(window.FileRoom.tooMuch(room));
          return;
        }
        // Every check has passed: only now may an edit touch the thread. Saves
        // of it are held (TC.unsavedRewinds[currentThread.id]) until a reply
        // replaces the old messages, so a failure or a reload cannot lose them.
        if (isEdit) {
          currentThread.messages.splice(rewindIdx);
          (TC.unsavedRewinds = TC.unsavedRewinds || {})[currentThread.id] = true;
          rerenderActive();
        }
        const hasAttachments = pending.length > 0;
        const attachmentCopy = hasAttachments ? pending.slice() : [];

        if (!again && currentThread.messages.length === 0) {
          Threads.updateTitle(currentThread, message);
        }
        const sentTitle = currentThread.title;
        // Sidebar renders threads[] newest-last-first, so sending into a thread
        // moves it to the end: the most recently active chat sits on top.
        var curIdx = TC.threads.indexOf(currentThread);
        // Asking an earlier question again is not the chat's latest activity.
        const isLatest = !again || originalMessages.indexOf(again.reply || again.question) === originalMessages.length - 1;
        if (isLatest && curIdx !== -1 && curIdx !== TC.threads.length - 1) {
          TC.threads.splice(curIdx, 1);
          TC.threads.push(currentThread);
          Threads.renderSidebar();
        }

        var userBubble = null;
        if (!again) {
          userBubble = appendBubble(message, 'user', true);
          addAttachmentLabels(userBubble, attachmentCopy);
          Threads.addBubbleChrome(userBubble, message, Date.now() / 1000, '');
          if (window.Attachments && typeof window.Attachments.reset === 'function') {
            window.Attachments.reset();
          }
          if (!isEdit) {   // an edit leaves the composer draft alone
            input.value = '';
            window.Drafts.sent();
          }
          autogrow();
        }
        const controller = new AbortController();
        TC.currentController = controller;
        // The stream outlives UI state: capture the model now so a mid-stream
        // thread switch (which rewrites the selector) can't mislabel the reply.
        var streamModel = again ? again.model.id : modelSelect.value;
        let chunkCount = 0;
        let streamStartMs = Date.now();
        let tpsTimer = null;
        let lastTpsCount = 0;
        tpsTimer = setInterval(function () {
          const record = TC.streams && TC.streams[currentThread.id];
          if (drawing) {
            if (record) record.tpsText = '';
            (TC.threadTps = TC.threadTps || {})[currentThread.id] = '';
            if (currentThread.id === TC.activeThreadId) {
              if (!streamEnded) replyBubble.textContent = 'Drawing… ' + Math.round((Date.now() - streamStartMs) / 1000) + ' s';
              statusTps.textContent = '';
            }
            return;
          }
          const delta = chunkCount - lastTpsCount;
          lastTpsCount = chunkCount;
          const tpsText = delta + ' tok/s';
          if (record) record.tpsText = tpsText;
          (TC.threadTps = TC.threadTps || {})[currentThread.id] = tpsText;
          if (currentThread.id === TC.activeThreadId) statusTps.textContent = tpsText;
        }, 1000);

        var replyBubble = document.createElement('div');
        replyBubble.className = 'chat-bubble reply';
        replyBubble.setAttribute('data-testid', 'msg-assistant');
        replyBubble.textContent = drawing ? 'Drawing…' : 'thinking...';
        if (drawing && currentThread.id === TC.activeThreadId) statusTps.textContent = '';
        if (!again) {
          noteScroll();
          container.appendChild(replyBubble);
          scrollToBottom(true);
        }
        // Switching away wipes the container; keep a handle so switching back
        // mid-stream can re-attach the live reply instead of orphaning it. The
        // user message is already in the thread and renders from there.
        (TC.streams = TC.streams || {})[currentThread.id] = {
          controller: controller,
          liveBubbles: [replyBubble],
          liveAt: again || null,
          tpsText: '',
          timer: tpsTimer
        };
        syncStreamControls();
        if (again && currentThread.id === TC.activeThreadId) {
          rerenderInPlace();
          replyBubble.scrollIntoView({ block: 'nearest' });
        }
        let replyText = '';
        // Set when an edit got no reply and the old messages were put back.
        var editFailure = null;

        function keepEdit() {
          if (isEdit && TC.unsavedRewinds) delete TC.unsavedRewinds[currentThread.id];
        }

        // Where an arrived reply is kept; returns its place in the chat.
        function storeReply(msg) {
          if (again && again.reply) {
            window.Answers.add(again.reply, msg);
            return currentThread.messages.indexOf(again.reply);
          }
          const at = again ? currentThread.messages.indexOf(again.question) + 1 : currentThread.messages.length;
          currentThread.messages.splice(at, 0, msg);
          if (again) again.reply = msg;
          return at;
        }

        function undoEdit(reason) {
          currentThread.messages = originalMessages;
          if (currentThread.title === sentTitle) currentThread.title = originalTitle;
          if (TC.unsavedRewinds) delete TC.unsavedRewinds[currentThread.id];
          editFailure = { reason: reason };
        }

        let answered = false;   // a complete reply arrived
        let stopped = false;    // the user pressed Stop
        var streamEnded = false;
        var renderQueued = false;
        function queueRender() {
          if (renderQueued) return;
          renderQueued = true;
          setTimeout(function () {
            renderQueued = false;
            if (streamEnded) return;
            if (currentThread.id === TC.activeThreadId) {
              noteScroll();
              renderReply(replyBubble, replyText, true);
              if (steps && steps.length) window.FolderSteps.show(replyBubble, steps);
              scrollToBottom();
            } else {
              renderReply(replyBubble, replyText, true);
              if (steps && steps.length) window.FolderSteps.show(replyBubble, steps);
            }
          }, 30);
        }

        if (!again) currentThread.model = modelSelect.value;

        // The server takes at most TC.HISTORY_LIMIT earlier messages (D-166): send
        // the latest ones, starting with a question. The status line says so.
        let recent = base.slice(-TC.HISTORY_LIMIT);
        if (recent.length < base.length && recent[0].role === 'assistant') recent = recent.slice(1);
        var bodyObj = { message: message, history: recent.map(function (m) { return { role: m.role, content: MD.stripThink(m.content) }; }) };
        const pageIds = base
          .filter(function (m) { return m.role === 'assistant' && typeof m.pages === 'string'; })
          .map(function (m) { return m.pages; })
          .slice(-100);
        if (pageIds.length > 0) bodyObj.pages = pageIds;
        if (attachmentDocs.length > 0) {
          bodyObj.documents = attachmentDocs.map(function (d) { return { name: d.name, text: d.text }; });
        }
        var attachmentImages = window.Attachments && window.Attachments.imagesFor
          ? window.Attachments.imagesFor(base, pending) : [];
        if (attachmentImages.length > 0) bodyObj.images = attachmentImages;
        if (streamModel) {
          bodyObj.model = streamModel;
        }
        var selectedOpt = modelSelect.options[modelSelect.selectedIndex];
        const identity = again ? again.model.identity : selectedOpt && selectedOpt.dataset.identity;
        if (identity) {
          bodyObj.model_identity = identity;
        }
        if (again) {
          // The same question on the same terms: search the web if it did then.
          if (again.reply && again.reply.sources && !webToggle.disabled) bodyObj.web = true;
        } else {
          if (webArmed) bodyObj.web = true;
          webArmed = false;
          showWebArmed();
        }
        var pendingSources = [];
        var pendingPages = '';
        var pendingNotice = '';
        var contextUse;
        let picture;
        const steps = currentThread.folder && !drawing ? [] : undefined;
        if (steps) {
          bodyObj.folder = currentThread.folder;
          bodyObj.folder_write = !!currentThread.folder_write;
          bodyObj.chat = currentThread.id;
        }

        // Store the prompt now, not when the reply ends: a slow model can take
        // minutes, and a reload in that time must not lose it.
        if (!again) currentThread.messages.push(hasAttachments
          ? { role: 'user', content: message, ts: Date.now() / 1000, attachments: attachmentCopy }
          : { role: 'user', content: message, ts: Date.now() / 1000 });

        const reply = fetch('/api/v1/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(bodyObj),
          signal: TC.streams[currentThread.id].controller.signal
        });
        Threads.persistThreads();   // after the request, so saving never delays it

        return reply.then(function (response) {
          if (response.status === 409) {
            streamEnded = true;
            if (isEdit) undoEdit('Model unavailable. Reload it or select another model.');
            if (currentThread.id === TC.activeThreadId) noteScroll();
            replyBubble.className = 'chat-bubble error';
            replyBubble.setAttribute('data-testid', 'msg-error');
            replyBubble.textContent = 'Model unavailable. Reload it or select another model.';
            if (currentThread.id === TC.activeThreadId) scrollToBottom();
            Threads.persistThreads();
            if (window.Catalog && window.Catalog.refreshModels) window.Catalog.refreshModels();
            return;
          }
          if (!response.ok) {
            throw new Error('Request failed with status ' + response.status);
          }

          var reader = response.body.getReader();
          var decoder = new TextDecoder('utf-8');
          var buffer = '';

          function processFrame(frame) {
            if (!frame || !frame.trim()) return;

            var eventType = '';
            var dataStr = '';

            frame.split('\n').forEach(function (line) {
              if (line.indexOf('event:') === 0) {
                eventType = line.substring(6).trim();
              } else if (line.indexOf('data:') === 0) {
                dataStr += line.substring(5).trim();
              }
            });

            if (!eventType) return;

            if (eventType === 'sources') {
              try {
                var sd = JSON.parse(dataStr);
                pendingSources = sd.sources || [];
                pendingPages = typeof sd.pages === 'string' ? sd.pages : '';
                pendingNotice = sd.notice || '';
              } catch (err) { /* sources JSON parse failure — ignore, sources stay empty */ }
            } else if (eventType === 'usage') {
              contextUse = JSON.parse(dataStr);   // a folder question sends several; the last counts
            } else if (eventType === 'step') {
              steps.push(JSON.parse(dataStr).label);
              queueRender();
            } else if (eventType === 'picture') {
              picture = JSON.parse(dataStr).id;
              replyText = window.Pictures.textFor(message);
            } else if (eventType === 'token') {
              try {
                var parsed = JSON.parse(dataStr);
                replyText += parsed.content;
              } catch (err) {
                replyText += dataStr;
              }
              chunkCount++;
              queueRender();
            } else if (eventType === 'think') {
              try {
                var parsed = JSON.parse(dataStr);
                replyText += '<think>' + parsed.content + '</think>';
              } catch (err) {
                replyText += '<think>' + dataStr + '</think>';
              }
              chunkCount++;
              queueRender();
            } else if (eventType === 'done') {
              streamEnded = true;
              answered = true;
              keepEdit();
              var now = Date.now() / 1000;
              var am = { role: 'assistant', content: replyText, ts: now, model: streamModel || '', steps, context: contextUse, seconds: (Date.now() - streamStartMs) / 1000, picture };
              if (pendingSources.length) am.sources = pendingSources.map(function (s) { return { title: s.title, url: s.url }; });
              if (pendingPages) am.pages = pendingPages;
              const doneAt = storeReply(am);
              if (currentThread.id === TC.activeThreadId) noteScroll();
              if (pendingSources.length || pendingNotice) setTimeout(function () {
                if (currentThread.id === TC.activeThreadId) noteScroll();
                Threads.addSources(replyBubble, pendingSources, pendingNotice);
                if (currentThread.id === TC.activeThreadId) scrollToBottom();
              }, 0);
              renderReply(replyBubble, replyText);
              if (currentThread.id === TC.activeThreadId) scrollToBottom();
              if (picture) window.Pictures.show(replyBubble, am);
              Threads.addBubbleChrome(replyBubble, MD.stripThink(replyText), now, streamModel || '', doneAt);
              window.FolderSteps.show(replyBubble, steps);
              window.Answers.show(replyBubble, currentThread, currentThread.messages[doneAt]);
              Threads.maybeRetitle(currentThread);
              Threads.persistThreads();
            } else if (eventType === 'error') {
              streamEnded = true;
              var errMsg = FALLBACK_REPLY;
              try {
                var errData = JSON.parse(dataStr);
                errMsg = errData.message || FALLBACK_REPLY;
              } catch (err) {
                errMsg = dataStr || FALLBACK_REPLY;
              }
              // Mirror the abort path: a stream that dies after content keeps
              // the partial reply (the backend pins error-after-tokens for a
              // dropped stream); only a token-less failure becomes a bare
              // error bubble.
              var isModelUnavailable = errMsg.indexOf('Model unavailable') !== -1;
              var errPartial = MD.stripThink(replyText).replace(/^\s+|\s+$/g, '');
              if (!errPartial) errPartial = replyText = window.FolderSteps.saved(steps);
              if (isModelUnavailable) {
                if (window.Catalog && window.Catalog.refreshModels) window.Catalog.refreshModels();
              }
              if (errPartial) {
                keepEdit();
                var errNow = Date.now() / 1000;
                var errAssistant = { role: 'assistant', content: errPartial, ts: errNow, model: streamModel || '', steps };
                if (pendingSources.length) {
                  errAssistant.sources = pendingSources.map(function (s) { return { title: s.title, url: s.url }; });
                }
                if (pendingPages) errAssistant.pages = pendingPages;
                const errAt = storeReply(errAssistant);
                if (currentThread.id === TC.activeThreadId) noteScroll();
                renderReply(replyBubble, replyText);
                Threads.addBubbleChrome(replyBubble, errPartial, errNow, streamModel || '', errAt);
                window.FolderSteps.show(replyBubble, steps);
                window.Answers.show(replyBubble, currentThread, currentThread.messages[errAt]);
                if (currentThread.id === TC.activeThreadId) scrollToBottom();
                if (pendingSources.length || pendingNotice) {
                  setTimeout(function () {
                    if (currentThread.id === TC.activeThreadId) noteScroll();
                    Threads.addSources(replyBubble, pendingSources, pendingNotice);
                    if (currentThread.id === TC.activeThreadId) scrollToBottom();
                  }, 0);
                }
                // Only surface the transient error bubble if the stream's
                // thread is on screen — never inject it into another thread.
                if (replyBubble.parentNode) appendBubble(errMsg, 'error');
              } else {
                if (isEdit) undoEdit(errMsg);
                if (currentThread.id === TC.activeThreadId) noteScroll();
                replyBubble.className = 'chat-bubble error';
                replyBubble.textContent = errMsg;
                if (currentThread.id === TC.activeThreadId) scrollToBottom();
              }
              Threads.persistThreads();
            }
          }

          function read() {
            return reader.read().then(function (result) {
              if (result.done) {
                var remaining = buffer.trim();
                if (remaining) {
                  processFrame(remaining);
                }
                return;
              }

              buffer += decoder.decode(result.value, { stream: true });

              var parts = buffer.split('\n\n');
              for (var i = 0; i < parts.length - 1; i++) {
                processFrame(parts[i].trim());
              }
              buffer = parts[parts.length - 1];

              return read();
            });
          }

          // Lock the thread the stream belongs to, not whichever thread is
          // active when the headers arrive.
          Threads.lockThread(currentThread);
          return read();
        })
        .catch(function (err) {
          // A rejection can land AFTER the final SSE frame was processed
          // (Stop clicked as done arrives, or unclean connection teardown
          // right behind the last frame). Everything is stored and rendered
          // by then — pushing again would duplicate the reply in history.
          if (streamEnded) return;
          streamEnded = true;
          var caughtPartial = MD.stripThink(replyText).replace(/^\s+|\s+$/g, '');
          if (!caughtPartial) caughtPartial = replyText = window.FolderSteps.saved(steps);
          var isAbort = err && err.name === 'AbortError';
          stopped = isAbort;
          if (caughtPartial) keepEdit();
          else if (isEdit) undoEdit(isAbort ? '' : FALLBACK_REPLY);
          if (caughtPartial) {
            // Any post-token failure (stop button OR connection drop) keeps
            // the partial reply and its sources; only the abort path stays
            // silent about the error, the network case surfaces a bubble.
            var caughtNow = Date.now() / 1000;
            var caughtMsg = { role: 'assistant', content: caughtPartial, ts: caughtNow, model: streamModel || '', steps };
            if (pendingSources.length) {
              caughtMsg.sources = pendingSources.map(function (s) { return { title: s.title, url: s.url }; });
            }
            if (pendingPages) caughtMsg.pages = pendingPages;
            const caughtAt = storeReply(caughtMsg);
            if (currentThread.id === TC.activeThreadId) noteScroll();
            renderReply(replyBubble, replyText);
            Threads.addBubbleChrome(replyBubble, caughtPartial, caughtNow, streamModel || '', caughtAt);
            window.FolderSteps.show(replyBubble, steps);
            window.Answers.show(replyBubble, currentThread, currentThread.messages[caughtAt]);
            if (currentThread.id === TC.activeThreadId) scrollToBottom();
            if (pendingSources.length || pendingNotice) {
              setTimeout(function () {
                if (currentThread.id === TC.activeThreadId) noteScroll();
                Threads.addSources(replyBubble, pendingSources, pendingNotice);
                if (currentThread.id === TC.activeThreadId) scrollToBottom();
              }, 0);
            }
            if (!isAbort && replyBubble.parentNode) appendBubble(FALLBACK_REPLY, 'error');
          } else if (isAbort) {
            if (replyBubble.parentNode) replyBubble.parentNode.removeChild(replyBubble);
          } else {
            if (currentThread.id === TC.activeThreadId) noteScroll();
            replyBubble.className = 'chat-bubble error';
            replyBubble.textContent = FALLBACK_REPLY;
            if (currentThread.id === TC.activeThreadId) scrollToBottom();
          }
          Threads.persistThreads();
        })
        .finally(function () {
          TC.streaming = false;
          TC.streamingThreadId = null;
          TC.liveBubbles = null;
          TC.liveAt = null;
          TC.currentController = null;
          if (tpsTimer) { clearInterval(tpsTimer); tpsTimer = null; }
          if (TC.streams && TC.streams[currentThread.id] &&
              TC.streams[currentThread.id].controller === controller) {
            delete TC.streams[currentThread.id];
          }
          // If the stream's thread was deleted mid-stream, its bubbles are
          // stale DOM in whatever thread is now active — drop them.
          if (!TC.threads.some(function (t) { return t.id === currentThread.id; })) {
            if (userBubble && userBubble.parentNode) userBubble.parentNode.removeChild(userBubble);
            if (replyBubble.parentNode) replyBubble.parentNode.removeChild(replyBubble);
          } else if (currentThread.id !== TC.activeThreadId) {
            // Finished while another thread is on screen: re-render that
            // thread if the finished bubbles leaked into its container.
            if ((userBubble && userBubble.parentNode) || replyBubble.parentNode) {
              Threads.switchThread(TC.activeThreadId);
            }
          } else if (again) {
            endAskAgain();
          } else if (!isEdit) {
            // A question left without any answer offers to ask for one.
            const last = currentThread.messages[currentThread.messages.length - 1];
            if (last && last.role === 'user' && userBubble) window.Answers.show(userBubble, currentThread, last);
          }
          // After the last pieces (sources, buttons) are in place too.
          if (!again && currentThread.id === TC.activeThreadId) setTimeout(function () {
            if (currentThread.id === TC.activeThreadId) noteScroll();
            if (currentThread.id === TC.activeThreadId) scrollToBottom();
          }, 0);
          var dur = (Date.now() - streamStartMs) / 1000;
          if (chunkCount && dur > 0.5) {
            (TC.threadTps = TC.threadTps || {})[currentThread.id] =
              'avg ' + (chunkCount / dur).toFixed(1) + ' tok/s';
          }
          syncStreamControls();
          pollStatus();
          window.ContextUse.refresh();   // also after a failed or stopped reply, which has no count
          // Ready for the next message, unless the user is typing somewhere
          // else (a chat title, a search, a dialog) by now.
          const at = document.activeElement;
          const elsewhere = document.querySelector('.modal-overlay:not([hidden])') ||
            (at && at !== input && at.matches('input, textarea'));
          if (!elsewhere) input.focus();
          // Safety net: a stream that ended with no final event.
          if (isEdit && TC.unsavedRewinds && TC.unsavedRewinds[currentThread.id]) undoEdit(FALLBACK_REPLY);
          if (editFailure) showFailedEdit();
        }).then(function () {
          return again && answered && !stopped ? again.reply : null;
        });

        // Draw the chat as stored: the earlier answer returns if no new one
        // came, and the reason stays visible.
        function endAskAgain() {
          const failed = container.querySelector('.chat-bubble.error');
          const reason = failed ? failed.textContent : '';
          rerenderInPlace();
          if (reason) appendBubble(reason, 'error', true);
        }

        // The old messages are back; reopen the editor with the new wording so
        // it can be sent again.
        function showFailedEdit() {
          Threads.renderSidebar();
          if (currentThread.id !== TC.activeThreadId || getActiveThread() !== currentThread) return;
          rerenderActive();
          if (window.Attachments && window.Attachments.restore) window.Attachments.restore(addedAttachments);
          var ord = base.filter(function (m) { return m.role === 'user'; }).length;
          startEdit(container.querySelectorAll('.chat-bubble.user')[ord], message);
          if (editFailure.reason) composerError(editFailure.reason + ' Your original messages were kept.');
        }
      }

      // Per-message hover actions (event delegation)
      container.addEventListener('click', function (e) {
        var btn = e.target;
        if (!btn.classList) return;
        if (btn.classList.contains('b-copy')) {
          copyToClipboard(btn.closest('.chat-bubble').dataset.raw || '', btn);
        } else if (btn.classList.contains('b-del')) {
          Threads.deleteMessagePair(parseInt(btn.getAttribute('data-idx'), 10));
        } else if (btn.classList.contains('b-edit')) {
          startEdit(btn.closest('.chat-bubble'));
        }
      });

      function rerenderInPlace() {
        const top = container.scrollTop;
        const savedFollowing = following;
        const savedLastTop = lastTop;
        rerenderActive();
        // Not new messages, so no entrance animation.
        container.querySelectorAll('.chat-bubble').forEach(function (b) { b.style.animation = 'none'; });
        container.scrollTop = top;
        following = savedFollowing;
        lastTop = savedLastTop;
      }

      function rerenderActive() {
        var t = getActiveThread();
        container.innerHTML = '';
        container.classList.toggle('show-thinking', TC.showThinking);
        if (t) Threads.renderThreadMessages(t);
      }

      // Inline editor in a user bubble. The k-th user bubble on screen is the
      // k-th user message in the thread; bail out if the two ever disagree.
      // `text` prefills it (a failed resend); otherwise the message's own text.
      function startEdit(bubble, text) {
        if ((TC.streams && TC.streams[TC.activeThreadId]) || !bubble || container.querySelector('.edit-box')) return;
        var thread = getActiveThread();
        if (!thread) return;
        var bubbles = container.querySelectorAll('.chat-bubble.user');
        var userIdx = [];
        thread.messages.forEach(function (m, i) { if (m.role === 'user') userIdx.push(i); });
        var ord = Array.prototype.indexOf.call(bubbles, bubble);
        if (ord < 0 || bubbles.length !== userIdx.length) return;
        var idx = userIdx[ord];
        var later = thread.messages.length - idx - 1;

        var box = document.createElement('div');
        box.className = 'edit-box';
        var ta = document.createElement('textarea');
        ta.className = 'edit-input';
        ta.setAttribute('data-testid', 'msg-edit-input');
        ta.value = text !== undefined ? text : thread.messages[idx].content;
        var row = document.createElement('div');
        row.className = 'edit-row';
        var note = document.createElement('span');
        note.className = 'edit-note';
        note.textContent = later ? 'Resending removes the ' + later + ' message' + (later === 1 ? '' : 's') + ' after this one.' : '';
        var cancelBtn = document.createElement('button');
        cancelBtn.type = 'button';
        cancelBtn.className = 'edit-cancel';
        cancelBtn.textContent = 'Cancel';
        var sendEditBtn = document.createElement('button');
        sendEditBtn.type = 'button';
        sendEditBtn.className = 'edit-send';
        sendEditBtn.setAttribute('data-testid', 'msg-edit-send');
        sendEditBtn.textContent = 'Send';
        row.appendChild(note);
        row.appendChild(cancelBtn);
        row.appendChild(sendEditBtn);
        box.appendChild(ta);
        box.appendChild(row);
        bubble.innerHTML = '';
        bubble.classList.add('editing');
        bubble.appendChild(box);

        function submitEdit() {
          var text = ta.value.trim();
          if (!text || (TC.streams && TC.streams[TC.activeThreadId])) return;
          if (!modelReady()) {
            appendBubble('Pick a model from the dropdown before sending.', 'error');
            modelSelect.focus();
            return;
          }
          sendMessage(text, idx);
        }
        cancelBtn.addEventListener('click', rerenderActive);
        sendEditBtn.addEventListener('click', submitEdit);
        ta.addEventListener('keydown', function (e) {
          e.stopPropagation();
          if (e.key === 'Escape') { rerenderActive(); return; }
          if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.isComposing) {
            e.preventDefault();
            submitEdit();
          }
        });
        ta.focus();
        ta.setSelectionRange(ta.value.length, ta.value.length);
        ta.style.height = Math.min(ta.scrollHeight + 4, Math.round(window.innerHeight * 0.5)) + 'px';
      }

      function copyToClipboard(text, btn) {
        var flash = function () {
          btn.classList.add('done');
          setTimeout(function () { btn.classList.remove('done'); }, 1200);
        };
        var legacy = function () {
          var ta = document.createElement('textarea');
          ta.value = text;
          document.body.appendChild(ta);
          ta.select();
          try { if (document.execCommand('copy')) flash(); } catch (err) { /* legacy-copy fallback failed — no flash is the honest signal */ }
          document.body.removeChild(ta);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(flash).catch(legacy);
        } else {
          legacy();
        }
      }

      // Code block copy (event delegation)
      container.addEventListener('click', function (e) {
        var btn = e.target;
        if (!btn.classList || !btn.classList.contains('copy-btn')) return;
        var codeEl = btn.parentNode.querySelector('code');
        if (!codeEl) return;
        var text = codeEl.textContent;
        var copied = function () {
          btn.textContent = 'copied!';
          setTimeout(function () { btn.textContent = 'copy'; }, 1200);
        };
        var legacyCopy = function () {
          var ta = document.createElement('textarea');
          ta.value = text;
          document.body.appendChild(ta);
          ta.select();
          try { if (document.execCommand('copy')) copied(); } catch (err) { /* legacy-copy fallback failed — no copied-state is the honest signal */ }
          document.body.removeChild(ta);
        };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(copied).catch(legacyCopy);
        } else {
          legacyCopy();
        }
      });

      function applyThinking(on) {
        TC.showThinking = on;
        thinkToggle.classList.toggle('on', on);
        thinkToggle.setAttribute('aria-pressed', String(on));
        container.classList.toggle('show-thinking', on);
      }
      thinkToggle.addEventListener('click', function () {
        applyThinking(!TC.showThinking);
        try { localStorage.setItem('testchat-thinking', TC.showThinking ? 'on' : 'off'); } catch (e) { /* private mode */ }
      });
      try { applyThinking(localStorage.getItem('testchat-thinking') === 'on'); } catch (e) { /* private mode */ }

      newThreadBtn.addEventListener('click', function () {
        Threads.createThread();
        pollStatus();
      });

      document.getElementById('thread-list').addEventListener('click', pollStatus);

      // Exposed for chrome.js errors and catalog.js model refreshes.
      window.App = {
        appendBubble: appendBubble,
        pollStatus: pollStatus,
        scrollToBottom: scrollToBottom,
        rerenderInPlace: rerenderInPlace,
        syncStreamControls: syncStreamControls,
        copyText: function (text) { copyToClipboard(text, document.createElement('span')); },
        askAgain: function (thread, question, reply, model) {
          if ((TC.streams && TC.streams[thread.id]) || thread.messages.indexOf(question) === -1) return Promise.resolve(null);
          return Promise.resolve(sendMessage(question.content, null, { thread, question, reply, model }));
        }
      };

      // Initial load — retry loop until GET /api/v1/threads succeeds
      (function retryInitialLoad() {
        // At the START of every iteration, BEFORE issuing the fetch, write the
        // warning text to the history-status element. This re-asserts the
        // warning on every retry even if something else overwrites the element
        // in between (a standalone script-eval GET in threads.js that backs the
        // load-path quarantine indicator races this code and overwrites the
        // element with "" when no quarantine is present — the re-assert on the
        // next retry tick is what keeps the warning visible while hydration
        // keeps failing).
        var historyStatus = document.querySelector('[data-testid="history-status"]');
        if (historyStatus) historyStatus.textContent = 'history unavailable — retrying';
        modelSelect.disabled = true;

        fetch('/api/v1/threads')
          .then(function (response) {
            if (!response.ok) throw new Error('non-ok status');
            return response.json();
          })
          .then(function (data) {
            // On success: set the history-status text to the single-owner value
            // driven by the hydration response — the ONLY source for this element.
            if (historyStatus) historyStatus.textContent = data.quarantined ? 'history unreadable (backup kept)' : '';
            // ERD-DELTA v73: hydrate the persistence owner with the server's
            // revision BEFORE any mutation can enqueue (createThread calls
            // persistThreads, which enqueues a PUT that reads _hydratedRevision).
            Threads.setHydratedRevision(data.revision != null ? data.revision : 0);
            if ((data.threads && data.threads.length > 0) || Threads.hasUnsaved()) {
              // Order by last activity (the server keeps threads in creation
              // order); empty threads count as newest. Stable, so ties keep
              // their stored order.
              var lastActive = function (t) {
                var m = t.messages || [];
                return m.length ? (m[m.length - 1].ts || 0) : Infinity;
              };
              TC.threads = data.threads.slice().sort(function (a, b) {
                var x = lastActive(a), y = lastActive(b);
                return x === y ? 0 : (x < y ? -1 : 1);
              });
              TC.threadCounter = 0;
              for (var i = 0; i < TC.threads.length; i++) {
                if (TC.threads[i].id > TC.threadCounter) TC.threadCounter = TC.threads[i].id;
              }
              if (Threads.markHydrated) Threads.markHydrated(TC.threads);
              Threads.recoverUnsaved();
              // AC-123: open the NEWEST thread — the one the sidebar renders at
              // the top. threads[] is oldest-first, so that is the last element,
              // not the first. No last-opened pin is restored.
              var newest = TC.threads[TC.threads.length - 1];
              TC.activeThreadId = newest.id;
              Threads.renderThreadMessages(newest);
              Threads.restoreThreadModelState(newest);
              modelSelect.disabled = false;
              Threads.renderSidebar();
            } else {
              Threads.createThread();
            }
            pollStatus();
          })
          .catch(function () {
            // On failure: the warning text was already written at the top of
            // this iteration. Do NOT call Threads.createThread() on failure —
            // revision is unknown, so creating replacement state could destroy
            // survivors. Schedule the next retry via a short setTimeout loop.
            setTimeout(retryInitialLoad, 1000);
          });
      })();
      window.Catalog.fetchModels().then(pollStatus);
      input.focus();
    })();
