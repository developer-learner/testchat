// Matrix rain backdrop — perspective fly-through.
// Rain columns live in 3D (x, z); the camera travels forward into them, so
// distant columns are small, dim and soft, then grow, brighten and slide out
// past the edges as we fly through. Within a column glyphs sit on a fixed
// grid while a brighter head falls and leaves a fading trail.
// Glyphs come from pre-rendered atlases, so each frame is drawImage calls.
//
// Kept out of the way of reading: the rain dims softly behind every visible
// message bubble, and the calm style also darkens/teals the rain and keeps
// near columns small (see STYLES).
(function () {
  'use strict';

  var KATA = 'ｦｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ';
  var OTHER = '0123457789Z:."=*+-<>|';
  var CHARS = (KATA + OTHER).split('');
  var MIRROR_FROM = KATA.length; // katakana are drawn mirrored, like the film
  var FONT = '"MS Gothic", "Hiragino Kaku Gothic ProN", "JetBrains Mono", "SF Mono", "Menlo", monospace';

  var ATLAS_PX = 40;       // glyph size the atlases are rendered at (css px)
  var FOCAL = 26;          // css px of one world glyph at depth z = 1
  var Z_FAR = 6;           // columns spawn here (fade in) ...
  var FLY_SPEED = 0.12;    // world units / s the camera moves forward
  var FALL = [2.5, 6];      // glyph rows / s a head falls
  var TRAIL = [10, 30];    // glyphs per trail
  var DENSITY = 1400;      // one column per this many css px² of viewport

  // Styles (chrome.js picks one via MatrixRain3D.setStyle):
  //  calm  — darker green cooling to teal with distance, near columns
  //          recycled before they grow large (~27px) and capped in brightness.
  //  vivid — the full-strength bright-green fly-through; message text is
  //          recoloured (glowing blue) in style.css to stand apart from it.
  // Both dim the rain behind message bubbles (reading zones below).
  var VIVID_TINT = { body: 'rgb(0, 255, 70)', head: 'rgb(0, 255, 70)', glow: 'rgba(0, 255, 70, 0.55)' };
  var STYLES = {
    calm: {
      zNear: 0.95, nearMax: 0.8, nearFadeSpan: 0.35, headBoost: 1.3,
      tints: {
        big:   { body: 'rgb(20, 190, 95)', head: 'rgb(90, 235, 140)', glow: 'rgba(20, 190, 95, 0.45)' },
        mid:   { body: 'rgb(0, 160, 105)', head: 'rgb(60, 205, 140)', glow: 'rgba(0, 160, 105, 0.4)' },
        small: { body: 'rgb(0, 118, 112)', head: 'rgb(40, 165, 150)', glow: 'rgba(0, 118, 112, 0.35)' },
      },
    },
    vivid: {
      zNear: 0.55, nearMax: 1, nearFadeSpan: 0, headBoost: 1.5,
      tints: { big: VIVID_TINT, mid: VIVID_TINT, small: VIVID_TINT },
    },
  };
  var cfg = STYLES.calm;

  // Reading zones: rain fades to ZONE_DIM behind message bubbles, easing
  // back to full over ZONE_FEATHER px outside them.
  var ZONE_SELECTOR = '.chat-bubble';
  var ZONE_PAD = 24;
  var ZONE_FEATHER = 80;
  var ZONE_DIM = 0.15;
  var ZONE_REFRESH_MS = 250;
  var zones = [];
  var lastZoneTs = -Infinity;

  var canvas = null;
  var ctx = null;
  var rafId = null;
  var prefersReducedMotion = false;
  var lastTime = 0;
  var dpr = 1;
  var W = 0;
  var H = 0;
  var cols = [];
  var atlases = null;

  function rand(a, b) { return a + Math.random() * (b - a); }
  function randChar() { return Math.floor(Math.random() * CHARS.length); }

  // Glyph sheet laid out as a grid (a single long strip can exceed the GPU
  // texture limit). Variant 0 = trail glyph, 1 = head glyph, in this tint.
  var GRID_COLS = 16;
  function buildAtlas(px, blurPx, tint) {
    var pad = Math.ceil(px * 0.35);
    var cssCell = px + pad * 2;
    var cell = Math.ceil(cssCell * dpr);
    var total = CHARS.length * 2;
    var c = document.createElement('canvas');
    c.width = cell * GRID_COLS;
    c.height = cell * Math.ceil(total / GRID_COLS);
    var a = c.getContext('2d');
    a.textAlign = 'center';
    a.textBaseline = 'middle';
    a.font = Math.round(px * dpr) + 'px ' + FONT;
    if (blurPx && 'filter' in a) a.filter = 'blur(' + (blurPx * dpr).toFixed(1) + 'px)';
    var glow = px / 40;
    var styles = [
      { fill: tint.body, glow: tint.glow, blur: 5 * glow },
      { fill: tint.head, glow: tint.glow, blur: 8 * glow },
    ];
    var pos = [];
    for (var v = 0; v < styles.length; v++) {
      a.fillStyle = styles[v].fill;
      a.shadowColor = styles[v].glow;
      a.shadowBlur = styles[v].blur * dpr;
      for (var i = 0; i < CHARS.length; i++) {
        var idx = v * CHARS.length + i;
        var x = (idx % GRID_COLS) * cell;
        var y = Math.floor(idx / GRID_COLS) * cell;
        pos[idx] = [x, y];
        a.save();
        a.translate(x + cell / 2, y + cell / 2);
        if (i < MIRROR_FROM) a.scale(-1, 1);
        a.fillText(CHARS[i], 0, 0);
        a.restore();
      }
    }
    return { canvas: c, cell: cell, scale: cssCell / px, pos: pos };
  }

  function halfW(z) { return (W / 2) * z / FOCAL; }
  function halfH(z) { return (H / 2) * z / FOCAL; }

  function resetHead(col) {
    col.head = -halfH(col.z) - rand(0, 25);
    col.fall = rand(FALL[0], FALL[1]);
    col.len = Math.round(rand(TRAIL[0], TRAIL[1]));
  }

  function spawn(col, z) {
    col.z = z;
    col.x = rand(-1.15, 1.15) * halfW(z);
    col.glyphs = col.glyphs || new Array(64);
    for (var i = 0; i < col.glyphs.length; i++) col.glyphs[i] = randChar();
    resetHead(col);
    // heads start anywhere in the column, not all at the top: with the slow
    // fall a top-only start leaves the bottom of the screen thin
    col.head = rand(-halfH(z), halfH(z) + col.len);
    return col;
  }

  function buildColumns() {
    var n = Math.round((W * H) / DENSITY);
    cols = [];
    for (var i = 0; i < n; i++) cols.push(spawn({}, rand(cfg.zNear + 0.3, Z_FAR)));
  }

  function buildAtlases() {
    atlases = {
      big: buildAtlas(ATLAS_PX, 0, cfg.tints.big),
      mid: buildAtlas(16, 0, cfg.tints.mid),
      small: buildAtlas(9, 0.7, cfg.tints.small),
    };
  }

  function resizeCanvas() {
    if (!canvas) return;
    W = window.innerWidth;
    H = window.innerHeight;
    var newDpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * newDpr);
    canvas.height = Math.round(H * newDpr);
    canvas.style.width = W + 'px';
    canvas.style.height = H + 'px';
    ctx = canvas.getContext('2d');
    ctx.setTransform(newDpr, 0, 0, newDpr, 0, 0);
    if (newDpr !== dpr || !atlases) {
      dpr = newDpr;
      buildAtlases();
    }
    buildColumns();
    if (prefersReducedMotion) draw(0);
  }

  function initCanvas() {
    canvas = document.createElement('canvas');
    canvas.setAttribute('data-testid', 'matrix-rain-3d');
    canvas.setAttribute('aria-hidden', 'true');
    canvas.className = 'matrix-rain';
    canvas.style.position = 'fixed';
    canvas.style.inset = '0';
    canvas.style.zIndex = '0';
    canvas.style.pointerEvents = 'none';
    document.body.insertBefore(canvas, document.body.firstChild);
    resizeCanvas();
  }

  function step(col, dt) {
    col.z -= FLY_SPEED * dt;
    if (col.z < cfg.zNear) {
      spawn(col, Z_FAR); // keeps spawn's random head height: even top-to-bottom density
      return;
    }
    col.head += col.fall * dt;
    if (col.head - col.len > halfH(col.z) + 1) resetHead(col);
    if (Math.random() < dt * 5) col.glyphs[Math.floor(Math.random() * col.glyphs.length)] = randChar();
  }

  function refreshZones() {
    zones = [];
    var els = document.querySelectorAll(ZONE_SELECTOR);
    for (var i = 0; i < els.length; i++) {
      var r = els[i].getBoundingClientRect();
      if (r.width === 0 || r.bottom < -ZONE_FEATHER || r.top > H + ZONE_FEATHER) continue;
      zones.push({ l: r.left - ZONE_PAD, t: r.top - ZONE_PAD, r: r.right + ZONE_PAD, b: r.bottom + ZONE_PAD });
    }
  }

  // zones whose feathered band overlaps the column at x
  function zonesNear(x, reach) {
    var out = null;
    for (var i = 0; i < zones.length; i++) {
      var zn = zones[i];
      if (x + reach > zn.l - ZONE_FEATHER && x - reach < zn.r + ZONE_FEATHER) (out = out || []).push(zn);
    }
    return out;
  }

  function zoneFactor(list, x, y) {
    var f = 1;
    for (var i = 0; i < list.length; i++) {
      var zn = list[i];
      var dx = Math.max(zn.l - x, 0, x - zn.r);
      var dy = Math.max(zn.t - y, 0, y - zn.b);
      var d = Math.sqrt(dx * dx + dy * dy);
      if (d >= ZONE_FEATHER) continue;
      var u = d / ZONE_FEATHER;
      var g = ZONE_DIM + (1 - ZONE_DIM) * u * u * (3 - 2 * u); // smoothstep
      if (g < f) f = g;
    }
    return f;
  }

  function drawColumn(col) {
    var z = col.z;
    var k = FOCAL / z;                      // world → css px at this depth
    var sx = W / 2 + col.x * k;
    if (sx < -k * 2 || sx > W + k * 2) return;
    // depth brightness: dim far away, fade in right after spawning
    var depth = Math.min(1, Math.max(0, 1.12 - z / (Z_FAR * 0.95)));
    var spawnFade = Math.min(1, (Z_FAR - z) / 0.8);
    var nearFade = cfg.nearFadeSpan ? Math.min(1, (z - cfg.zNear) / cfg.nearFadeSpan) : 1;
    var base = Math.min(cfg.nearMax, 0.4 + 0.6 * depth) * spawnFade * nearFade;
    if (base < 0.02) return;
    // pick the sheet closest to the drawn size (cheap downscale, far = soft)
    var at = k > 20 ? atlases.big : (k > 11 ? atlases.mid : atlases.small);
    var cell = at.cell;
    var dsz = k * at.scale;                 // drawn cell size (css px)
    var half = dsz / 2;
    var headRow = Math.floor(col.head);
    var cy = H / 2;
    var near = zonesNear(sx, half);
    for (var i = 0; i < col.len; i++) {
      var row = headRow - i;
      var sy = cy + (row + 0.5) * k;
      if (sy - half > H) continue;
      if (sy + half < 0) break;
      var fade = 1 - i / col.len;
      var alpha = i === 0 ? Math.min(1, base * cfg.headBoost) : base * (0.15 + 0.85 * fade * fade);
      if (near) alpha *= zoneFactor(near, sx, sy);
      if (alpha < 0.015) continue;
      var p = at.pos[(i === 0 ? CHARS.length : 0) + col.glyphs[((row % 64) + 64) % 64]];
      ctx.globalAlpha = alpha;
      ctx.drawImage(at.canvas, p[0], p[1], cell, cell, sx - half, sy - half, dsz, dsz);
    }
  }

  function byDepth(a, b) { return b.z - a.z; }

  function draw(ts) {
    if (!ctx || !canvas) return;
    var dt = lastTime && ts ? Math.min((ts - lastTime) / 1000, 0.1) : 0;
    lastTime = ts;
    if (!ts || ts - lastZoneTs > ZONE_REFRESH_MS) { refreshZones(); lastZoneTs = ts || 0; }
    for (var i = 0; i < cols.length; i++) step(cols[i], dt);
    cols.sort(byDepth);                     // far first, near paints on top
    ctx.globalAlpha = 1;
    ctx.clearRect(0, 0, W, H);
    for (var j = 0; j < cols.length; j++) drawColumn(cols[j]);
    ctx.globalAlpha = 1;
  }

  function loop(ts) {
    draw(ts);
    if (!prefersReducedMotion) rafId = requestAnimationFrame(loop);
  }

  function handleVisibilityChange() {
    if (prefersReducedMotion) return;
    if (document.hidden) {
      if (rafId !== null) { cancelAnimationFrame(rafId); rafId = null; }
    } else if (rafId === null) {
      lastTime = 0;
      rafId = requestAnimationFrame(loop);
    }
  }

  function start() {
    prefersReducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (!canvas) {
      initCanvas();
    } else {
      canvas.style.display = 'block';
      resizeCanvas();
    }
    document.addEventListener('visibilitychange', handleVisibilityChange);
    window.addEventListener('resize', resizeCanvas);
    lastTime = 0;
    if (prefersReducedMotion) {
      draw(0);
    } else if (rafId === null) {
      rafId = requestAnimationFrame(loop);
    }
  }

  function stop() {
    if (rafId !== null) { cancelAnimationFrame(rafId); rafId = null; }
    document.removeEventListener('visibilitychange', handleVisibilityChange);
    window.removeEventListener('resize', resizeCanvas);
    if (canvas) canvas.style.display = 'none';
  }

  function setStyle(name) {
    var next = STYLES[name] || STYLES.calm;
    if (next === cfg) return;
    cfg = next;
    if (canvas && atlases) { buildAtlases(); buildColumns(); }
  }

  window.MatrixRain3D = { start: start, stop: stop, setStyle: setStyle };
})();
