// Matrix rain backdrop — perspective fly-through.
// Rain columns live in 3D (x, z); the camera travels forward into them, so
// distant columns are small, dim and soft, then grow, brighten and slide out
// past the edges as we fly through. Within a column glyphs sit on a fixed
// grid while a pure-white head falls and leaves a fading green trail.
// Glyphs come from pre-rendered atlases, so each frame is drawImage calls.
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
  var Z_NEAR = 0.55;       // ... and are recycled once the camera passes them
  var FLY_SPEED = 0.38;    // world units / s the camera moves forward
  var FALL = [7, 15];      // glyph rows / s a head falls
  var TRAIL = [10, 30];    // glyphs per trail
  var DENSITY = 2600;      // one column per this many css px² of viewport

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
  // texture limit). Variants: 0 trail green, 1 near-head pale green,
  // 2 head pure white. Cell for (glyph g, variant v) = index v * N + g.
  var GRID_COLS = 16;
  function buildAtlas(px, blurPx) {
    var pad = Math.ceil(px * 0.35);
    var cssCell = px + pad * 2;
    var cell = Math.ceil(cssCell * dpr);
    var total = CHARS.length * 3;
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
      { fill: 'rgb(0, 255, 70)', glow: 'rgba(0, 255, 70, 0.55)', blur: 6 * glow },
      { fill: 'rgb(170, 255, 190)', glow: 'rgba(120, 255, 150, 0.8)', blur: 10 * glow },
      { fill: '#ffffff', glow: 'rgba(255, 255, 255, 0.95)', blur: 14 * glow },
    ];
    var pos = [];
    for (var v = 0; v < 3; v++) {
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
        if (v === 2) a.fillText(CHARS[i], 0, 0); // double-strike: solid white core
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
    // initial fill: heads anywhere in the column, not all at the top
    col.head = rand(-halfH(z), halfH(z) + col.len);
    return col;
  }

  function buildColumns() {
    var n = Math.round((W * H) / DENSITY);
    cols = [];
    for (var i = 0; i < n; i++) cols.push(spawn({}, rand(Z_NEAR + 0.3, Z_FAR)));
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
      atlases = { big: buildAtlas(ATLAS_PX, 0), mid: buildAtlas(16, 0), small: buildAtlas(9, 0.7) };
    }
    buildColumns();
    if (prefersReducedMotion) draw(0);
  }

  function initCanvas() {
    canvas = document.createElement('canvas');
    canvas.setAttribute('data-testid', 'matrix-rain');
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
    if (col.z < Z_NEAR) {
      spawn(col, Z_FAR);
      resetHead(col);
      return;
    }
    col.head += col.fall * dt;
    if (col.head - col.len > halfH(col.z) + 1) resetHead(col);
    if (Math.random() < dt * 5) col.glyphs[Math.floor(Math.random() * col.glyphs.length)] = randChar();
  }

  function drawColumn(col) {
    var z = col.z;
    var k = FOCAL / z;                      // world → css px at this depth
    var sx = W / 2 + col.x * k;
    if (sx < -k * 2 || sx > W + k * 2) return;
    // depth brightness: dim far away, fade in right after spawning
    var depth = Math.min(1, Math.max(0, 1.12 - z / (Z_FAR * 0.95)));
    var spawnFade = Math.min(1, (Z_FAR - z) / 0.8);
    var base = (0.18 + 0.82 * depth) * spawnFade;
    if (base < 0.02) return;
    // pick the sheet closest to the drawn size (cheap downscale, far = soft)
    var at = k > 20 ? atlases.big : (k > 11 ? atlases.mid : atlases.small);
    var cell = at.cell;
    var dsz = k * at.scale;                 // drawn cell size (css px)
    var half = dsz / 2;
    var headRow = Math.floor(col.head);
    var cy = H / 2;
    for (var i = 0; i < col.len; i++) {
      var row = headRow - i;
      var sy = cy + (row + 0.5) * k;
      if (sy - half > H) continue;
      if (sy + half < 0) break;
      var tint = i === 0 ? 2 : (i === 1 ? 1 : 0);
      var fade = 1 - i / col.len;
      var alpha = i === 0 ? Math.min(1, base * 1.6) : base * fade * fade;
      if (alpha < 0.015) continue;
      var p = at.pos[tint * CHARS.length + col.glyphs[((row % 64) + 64) % 64]];
      ctx.globalAlpha = alpha;
      ctx.drawImage(at.canvas, p[0], p[1], cell, cell, sx - half, sy - half, dsz, dsz);
    }
  }

  function byDepth(a, b) { return b.z - a.z; }

  function draw(ts) {
    if (!ctx || !canvas) return;
    var dt = lastTime && ts ? Math.min((ts - lastTime) / 1000, 0.1) : 0;
    lastTime = ts;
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

  window.MatrixRain = { start: start, stop: stop };
})();
