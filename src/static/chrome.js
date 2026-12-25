// Chrome — themes, focus mode, settings modal, and generic modal chrome
// (backdrop-click dismissal, Escape handler). Kept out of app.js so the
// chat surface there stays about model selection, streaming, and bubbles.
//
// Depends only on DOM ids present in index.html at load time; grabs
// appendBubble lazily through window.App because that function lives in
// app.js and app.js is script-loaded AFTER this file.
window.Chrome = (function () {
  var themeToggle = document.getElementById('theme-toggle');

  var THEMES = ['light', 'dark', 'matrix', 'phosphor', 'midnight', 'neon', 'crisp', 'ember', 'graphite-amber', 'graphite-forest'];
  // line-drawn so it matches the other top-bar icons
  var PILL_ICON = '<svg class="bar-icon" viewBox="0 0 24 24" aria-hidden="true"><g transform="rotate(-45 12 12)"><rect x="1.8" y="7.4" width="20.4" height="9.2" rx="4.6"/><path d="M12 7.4v9.2"/></g></svg>';
  var THEME_ICONS = { light: '☀️', dark: '🌙', matrix: PILL_ICON, phosphor: '&gt;_', midnight: '🌃', neon: '⚡', crisp: '🌤', ember: '🔥', 'graphite-amber': '🔶', 'graphite-forest': '🌲' };

  // Matrix sub-mode: 'classic' rain (default) or a 3D fly-through (rain3d.js)
  // in one of its looks. Not a separate theme, so the ten-theme cycle is
  // unchanged. The 3D button steps through RAIN_MODES in order.
  var RAIN_MODES = ['classic', '3d', '3d-blue'];
  // '3d-blue' is the vivid look; the name stays so saved picks keep working.
  var RAIN_LOOKS = {             // mode → rain style + message text colour
    '3d': { style: 'calm', text: 'green', title: '3D rain: calm (click for vivid)' },
    '3d-blue': { style: 'vivid', text: 'bright', title: '3D rain: vivid (click for classic)' },
  };
  var rainToggle = document.getElementById('rain-toggle');
  var rainMode = 'classic';
  try {
    var savedRain = localStorage.getItem('testchat-matrix-rain');
    if (RAIN_MODES.indexOf(savedRain) !== -1) rainMode = savedRain;
  } catch (e) { /* private mode */ }

  function applyRain(theme) {
    var root = document.documentElement;
    var look = theme === 'matrix' ? RAIN_LOOKS[rainMode] : null;
    var classic = theme === 'matrix' && rainMode === 'classic';
    if (typeof window.MatrixRain !== 'undefined') { classic ? window.MatrixRain.start() : window.MatrixRain.stop(); }
    if (typeof window.MatrixRain3D !== 'undefined') {
      if (look) { window.MatrixRain3D.setStyle(look.style); window.MatrixRain3D.start(); } else { window.MatrixRain3D.stop(); }
    }
    if (look) {
      root.setAttribute('data-rain', '3d');
      root.setAttribute('data-rain-text', look.text);
    } else {
      root.removeAttribute('data-rain');
      root.removeAttribute('data-rain-text');
    }
    if (rainToggle) {
      rainToggle.hidden = theme !== 'matrix';
      rainToggle.classList.toggle('on', !!look);
      rainToggle.setAttribute('aria-pressed', look ? 'true' : 'false');
      rainToggle.title = look ? look.title : '3D rain: off (click for calm 3D)';
    }
  }

  if (rainToggle) {
    rainToggle.addEventListener('click', function () {
      rainMode = RAIN_MODES[(RAIN_MODES.indexOf(rainMode) + 1) % RAIN_MODES.length];
      try { localStorage.setItem('testchat-matrix-rain', rainMode); } catch (e) { /* private mode */ }
      applyRain(document.documentElement.getAttribute('data-theme'));
    });
  }

  function applyTheme(theme) {
    if (THEMES.indexOf(theme) === -1) theme = 'light';
    document.documentElement.setAttribute('data-theme', theme);
    applyRain(theme);
    var titlebar = document.querySelector('[data-testid="terminal-titlebar"]');
    if (titlebar) {
      titlebar.style.display = theme === 'phosphor' ? 'flex' : 'none';
    }
    themeToggle.innerHTML = THEME_ICONS[theme];
    try { localStorage.setItem('testchat-theme', theme); } catch (e) { /* private mode */ }
  }

  themeToggle.addEventListener('click', function () {
    var current = document.documentElement.getAttribute('data-theme') || 'light';
    applyTheme(THEMES[(THEMES.indexOf(current) + 1) % THEMES.length]);
  });

  try { applyTheme(localStorage.getItem('testchat-theme') || 'light'); } catch (e) { applyTheme('light'); }

  // Focus mode
  var fullscreenToggle = document.getElementById('fullscreen-toggle');
  var statusTps = document.getElementById('status-tps');

  function fullscreenEl() {
    return document.fullscreenElement || document.webkitFullscreenElement || null;
  }

  function exitZen() {
    document.body.classList.remove('zen');
    if (!fullscreenEl()) return;
    if (document.exitFullscreen) {
      document.exitFullscreen().catch(function () { /* already out of fullscreen — nothing to exit */ });
    } else if (document.webkitExitFullscreen) {
      document.webkitExitFullscreen();
    }
  }

  function fsDiag(lastErr, method) {
    var d = document;
    var activation = 'n/a';
    if (navigator.userActivation) activation = String(navigator.userActivation.isActive);
    var msg = lastErr && lastErr.message ? lastErr.message : String(lastErr || 'unknown');
    var info = msg +
      ' | via: ' + (method || '?') +
      ', gestureActive: ' + activation +
      ', fullscreenEnabled: ' + (d.fullscreenEnabled !== undefined ? d.fullscreenEnabled : (d.webkitFullscreenEnabled !== undefined ? d.webkitFullscreenEnabled : 'unknown'));
    try { console.warn('fullscreen failed:', info); } catch (e) { /* console unavailable — diag is best-effort */ }
    if (statusTps) statusTps.textContent = 'fullscreen: ' + msg;
    if (window.App && window.App.appendBubble) {
      window.App.appendBubble('Browser fullscreen failed — ' + info, 'error');
    }
  }

  fullscreenToggle.addEventListener('click', function () {
    var gestureAtClick = navigator.userActivation ? String(navigator.userActivation.isActive) : 'n/a';
    var el = document.documentElement || document.body;
    var methodName = el.webkitRequestFullscreen ? 'webkitRequestFullscreen' : (el.requestFullscreen ? 'requestFullscreen' : null);
    var label = methodName + ' on ' + (el.className || el.tagName) + ', gestureAtClick: ' + gestureAtClick;
    if (methodName) {
      try {
        var p = el[methodName]();
        if (p && p.catch) {
          p.catch(function (err) { fsDiag(err, label); });
        } else {
          setTimeout(function () {
            if (!fullscreenEl()) fsDiag('request returned without entering fullscreen', label);
          }, 400);
        }
      } catch (err) {
        fsDiag(err, label);
      }
    } else {
      fsDiag('no Fullscreen API method on element', label);
    }
    document.body.classList.add('zen');
  });

  function onFullscreenChange() {
    if (!fullscreenEl()) document.body.classList.remove('zen');
  }

  document.addEventListener('fullscreenchange', onFullscreenChange);
  document.addEventListener('webkitfullscreenchange', onFullscreenChange);

  // Settings modal
  var settingsToggle = document.getElementById('settings-toggle');
  var settingsModal = document.getElementById('settings-modal');
  var systemPromptInput = document.getElementById('system-prompt-input');
  var settingsStatus = document.getElementById('settings-status');

  function openSettings() {
    if (settingsStatus) {
      settingsStatus.textContent = '';
      settingsStatus.hidden = true;
    }
    fetch('/api/v1/settings')
      .then(function (r) { return r.json(); })
      .then(function (d) { systemPromptInput.value = d.system_prompt || ''; })
      .catch(function () { systemPromptInput.value = ''; })
      .finally(function () {
        settingsModal.hidden = false;
        systemPromptInput.focus();
      });
  }

  function closeSettings() {
    settingsModal.hidden = true;
  }

  settingsToggle.addEventListener('click', openSettings);
  document.getElementById('settings-cancel').addEventListener('click', closeSettings);
  document.getElementById('settings-save').addEventListener('click', function () {
    fetch('/api/v1/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ system_prompt: systemPromptInput.value })
    }).then(function (r) {
      if (r.ok) {
        closeSettings();
      } else {
        showSettingsSaveFailure();
      }
    }).catch(showSettingsSaveFailure);
  });

  function showSettingsSaveFailure() {
    if (settingsStatus) {
      settingsStatus.textContent = 'Save failed — your changes were not applied.';
      settingsStatus.hidden = false;
    }
  }
  settingsModal.addEventListener('click', function (e) {
    if (e.target === settingsModal) closeSettings();
  });

  // Confirm-modal dismissals: click on the overlay backdrop = cancel.
  // Each modal keeps its cancel button as the primary dismiss path;
  // this is a convenience mirror, so it just triggers that button.
  var deleteConfirmModal = document.getElementById('delete-confirm-modal');
  var deleteCancelBtn = document.getElementById('delete-cancel');

  deleteConfirmModal.addEventListener('click', function (e) {
    if (e.target === deleteConfirmModal) deleteCancelBtn.click();
  });

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (!settingsModal.hidden) {
      closeSettings();
    } else if (!deleteConfirmModal.hidden) {
      deleteCancelBtn.click();
    } else if (document.body.classList.contains('zen')) {
      exitZen();
    }
  });

  return { themes: THEMES, applyTheme: applyTheme };
})();
