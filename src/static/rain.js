// Matrix rain backdrop — layered "3D" digital rain.
// Three depth layers (far → near): far columns are small, dim, slow and
// soft-focus; near columns are large, bright, fast and glowing. Glyphs sit on
// a fixed grid per column while a bright head sweeps down and leaves a fading
// trail; trail glyphs mutate now and then. Glyphs are pre-rendered into a
// per-layer atlas so each frame is plain drawImage calls.
(function () {
  'use strict';

  var KATA = 'ｦｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ';
  var OTHER = '0123457789Z:."=*+-<>|';
  var CHARS = (KATA + OTHER).split('');
  var MIRROR_FROM = KATA.length; // katakana are drawn mirrored, like the film

  // speed in px/s; trail in glyphs; density = share of grid columns streaming
  var LAYERS = [
    { size: 11, speed: [55, 95],   alpha: 0.55, blur: 1.0, density: 0.95, trail: [14, 32], glow: 0 },
    { size: 16, speed: [110, 180], alpha: 0.8,  blur: 0.3, density: 0.5,  trail: [10, 24], glow: 4 },
    { size: 27, speed: [230, 340], alpha: 1.0,  blur: 0,   density: 0.14, trail: [6, 15],  glow: 10 },
  ];
  var BODY_RGB = '0, 255, 70';
  var HEAD_COLOR = '#eaffee';
  var FONT = '"MS Gothic", "Hiragino Kaku Gothic ProN", "JetBrains Mono", "SF Mono", "Menlo", monospace';

  var canvas = null;
  var ctx = null;
  var rafId = null;
  var prefersReducedMotion = false;
  var lastTime = 0;
  var dpr = 1;
  var W = 0;
  var H = 0;
  var streams = [];

  function rand(a, b) { return a + Math.random() * (b - a); }
  function randChar() { return Math.floor(Math.random() * CHARS.length); }

  // One atlas per layer: row 0 = trail glyphs (green), row 1 = head glyphs (white).
  function buildAtlas(layer) {
    var pad = Math.ceil(layer.glow + layer.blur * 2 + 2);
    var cssCell = layer.size + pad * 2;
    var cell = Math.ceil(cssCell * dpr);
    var atlas = document.createElement('canvas');
    atlas.width = cell * CHARS.length;
    atlas.height = cell * 2;
    var a = atlas.getContext('2d');
    a.textAlign = 'center';
    a.textBaseline = 'middle';
    a.font = Math.round(layer.size * dpr) + 'px ' + FONT;
    if (layer.blur && 'filter' in a) a.filter = 'blur(' + (layer.blur * dpr).toFixed(2) + 'px)';
    for (var row = 0; row < 2; row++) {
      var head = row === 1;
      a.fillStyle = head ? HEAD_COLOR : 'rgb(' + BODY_RGB + ')';
      a.shadowColor = head ? 'rgba(180, 255, 200, 0.9)' : 'rgba(' + BODY_RGB + ', 0.6)';
      a.shadowBlur = (head ? layer.glow + 4 : layer.glow * 0.5) * dpr;
      for (var i = 0; i < CHARS.length; i++) {
        var cx = i * cell + cell / 2;
        var cy = row * cell + cell / 2;
        a.save();
        a.translate(cx, cy);
        if (i < MIRROR_FROM) a.scale(-1, 1);
        a.fillText(CHARS[i], 0, 0);
        a.restore();
      }
    }
    layer.atlas = atlas;
    layer.cell = cell;
    layer.cssCell = cssCell;
    layer.pad = pad;
  }

  function newStream(layer, scatter) {
    var cols = Math.max(1, Math.floor(W / layer.size));
    var rows = Math.ceil(H / layer.size) + 1;
    var len = Math.round(rand(layer.trail[0], layer.trail[1]));
    var glyphs = new Array(rows + len);
    for (var i = 0; i < glyphs.length; i++) glyphs[i] = randChar();
    return {
      layer: layer,
      x: Math.floor(Math.random() * cols) * layer.size + layer.size / 2,
      // scatter: start anywhere on screen (initial fill); else above the top
      y: scatter ? rand(-H * 0.5, H) : rand(-H * 0.6, -layer.size),
      speed: rand(layer.speed[0], layer.speed[1]),
      len: len,
      glyphs: glyphs,
      rows: rows,
    };
  }

  function buildStreams() {
    streams = [];
    for (var l = 0; l < LAYERS.length; l++) {
      var layer = LAYERS[l];
      var count = Math.round(Math.floor(W / layer.size) * layer.density);
      for (var i = 0; i < count; i++) streams.push(newStream(layer, true));
    }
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
    if (newDpr !== dpr || !LAYERS[0].atlas) {
      dpr = newDpr;
      for (var l = 0; l < LAYERS.length; l++) buildAtlas(LAYERS[l]);
    }
    buildStreams();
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

  function drawStream(s, dt) {
    var layer = s.layer;
    var size = layer.size;
    s.y += s.speed * dt;
    var headRow = Math.floor(s.y / size);
    if ((headRow - s.len) * size > H) {
      var fresh = newStream(layer, false);
      for (var k in fresh) s[k] = fresh[k];
      return;
    }
    // trail glyphs occasionally flicker to a new character
    if (Math.random() < dt * 6) {
      s.glyphs[Math.floor(Math.random() * s.glyphs.length)] = randChar();
    }
    var atlas = layer.atlas;
    var cell = layer.cell;
    var cssCell = layer.cssCell;
    var off = layer.pad + size / 2;
    for (var i = 0; i < s.len; i++) {
      var row = headRow - i;
      if (row < 0) break;
      var y = row * size + size / 2;
      if (y - size > H) continue;
      var fade = 1 - i / s.len;
      var alpha = layer.alpha * (i === 0 ? 1 : fade * fade * 0.9);
      if (alpha < 0.02) continue;
      var g = s.glyphs[row % s.glyphs.length];
      var head = i === 0 ? 1 : 0;
      ctx.globalAlpha = alpha;
      ctx.drawImage(atlas, g * cell, head * cell, cell, cell, s.x - off, y - off, cssCell, cssCell);
    }
  }

  function draw(ts) {
    if (!ctx || !canvas) return;
    var dt = lastTime && ts ? Math.min((ts - lastTime) / 1000, 0.1) : 0;
    lastTime = ts;
    ctx.globalAlpha = 1;
    ctx.clearRect(0, 0, W, H);
    // streams are built far → near, so nearer layers paint on top
    for (var i = 0; i < streams.length; i++) drawStream(streams[i], dt);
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
