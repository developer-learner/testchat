// Decode-in effect for streaming replies (matrix theme, 3D vivid look only).
//
// While a reply streams, app.js re-renders the whole bubble every ~30 ms.
// This module watches for those renders on the live bubble (the one holding
// a .stream-cursor), remembers when each visible character first appeared,
// and shows a cycling matrix glyph in its place for DURATION ms before it
// settles to the real character. Only the display is touched: the stored
// reply (bubble.dataset.raw, used for copy/persist) is never changed, and
// once streaming ends the final render is left exactly as app.js wrote it.
(function () {
  'use strict';

  var GLYPHS = 'ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾗﾘﾜ0123456789';
  var DURATION = 320;          // ms a new character scrambles before settling
  var SWAP_MS = 55;            // how often a scrambling glyph changes
  var SKIP = '.think-content, .stream-cursor, .bubble-actions, button, .katex';

  var container = document.getElementById('chat-container');
  if (!container || typeof MutationObserver === 'undefined') return;

  var reducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var arrivals = new WeakMap();   // bubble → [arrival ms per visible char index]
  var active = [];                // live glyph spans still scrambling
  var rafId = null;
  var lastSwap = 0;

  function enabled() {
    var root = document.documentElement;
    return !reducedMotion && root.getAttribute('data-theme') === 'matrix' &&
      root.getAttribute('data-rain-text') === 'bright';
  }

  function randGlyph() { return GLYPHS.charAt(Math.floor(Math.random() * GLYPHS.length)); }

  function textNodes(bubble) {
    var out = [];
    var walker = document.createTreeWalker(bubble, NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        return n.parentElement && n.parentElement.closest(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
      },
    });
    while (walker.nextNode()) out.push(walker.currentNode);
    return out;
  }

  // Rebuild scramble spans for the characters of this render that are still
  // within DURATION of their first appearance.
  function decorate(bubble, now) {
    var nodes = textNodes(bubble);
    // the "thinking..." placeholder is not reply text: start the clock fresh
    if (nodes.length === 1 && !bubble.querySelector('p, li, pre, code, h1, h2, h3') &&
        nodes[0].nodeValue.trim() === 'thinking...') {
      arrivals.set(bubble, []);
      return;
    }
    var times = arrivals.get(bubble) || [];
    arrivals.set(bubble, times);
    var idx = 0;
    for (var n = 0; n < nodes.length; n++) {
      var node = nodes[n];
      var s = node.nodeValue;
      var start = idx;
      var fresh = -1;
      for (var i = 0; i < s.length; i++, idx++) {
        if (times[idx] === undefined) times[idx] = now;
        if (fresh === -1 && now - times[idx] < DURATION) fresh = i;
      }
      if (fresh === -1) continue;
      var frag = document.createDocumentFragment();
      if (fresh > 0) frag.appendChild(document.createTextNode(s.slice(0, fresh)));
      for (var j = fresh; j < s.length; j++) {
        var ch = s.charAt(j);
        var age = now - times[start + j];
        if (age >= DURATION || /\s/.test(ch)) {
          frag.appendChild(document.createTextNode(ch));
          continue;
        }
        var span = document.createElement('span');
        span.className = 'decode-glyph';
        span.textContent = randGlyph();
        span._real = ch;
        span._until = times[start + j] + DURATION;
        frag.appendChild(span);
        active.push(span);
      }
      node.parentNode.replaceChild(frag, node);
    }
  }

  function tick(ts) {
    rafId = null;
    if (!active.length) return;
    if (ts - lastSwap >= SWAP_MS) {
      lastSwap = ts;
      var now = performance.now();
      observer.disconnect();
      var keep = [];
      for (var i = 0; i < active.length; i++) {
        var sp = active[i];
        if (!sp.isConnected) continue;            // wiped by the next render
        if (now >= sp._until) {
          sp.textContent = sp._real;
          sp.className = 'decode-done';
        } else {
          sp.textContent = randGlyph();
          keep.push(sp);
        }
      }
      active = keep;
      watch();
    }
    if (active.length) rafId = requestAnimationFrame(tick);
  }

  function onMutations() {
    if (!enabled()) return;
    var cursors = container.querySelectorAll('.chat-bubble .stream-cursor');
    if (!cursors.length) return;
    var now = performance.now();
    observer.disconnect();
    active = [];
    for (var i = 0; i < cursors.length; i++) {
      var bubble = cursors[i].closest('.chat-bubble');
      if (bubble) decorate(bubble, now);
    }
    watch();
    if (active.length && rafId === null) rafId = requestAnimationFrame(tick);
  }

  var observer = new MutationObserver(onMutations);
  function watch() { observer.observe(container, { childList: true, subtree: true }); }
  watch();
})();
