// What was saved and opened, under a reply from a chat with a folder.
window.FolderSteps = (function () {
  function isFile(step) { return /^(Saved to|Could not save) /.test(step); }

  // The files a reply saved, as text, for a reply that has no words.
  function saved(steps) {
    return (steps || []).filter(function (s) { return s.startsWith('Saved to '); }).join('\n\n');
  }

  // steps: undefined = no folder was connected; [] = nothing was opened.
  function show(bubble, steps) {
    const old = bubble.querySelector('.msg-steps');
    const wasOpen = !!(old && old.open);
    if (old) old.remove();
    bubble.querySelectorAll('.msg-file').forEach(function (f) { f.remove(); });
    if (!steps) return;
    steps.filter(isFile).forEach(function (s) {
      const file = document.createElement('div');
      file.className = 'msg-file';
      file.dataset.testid = 'msg-file';
      file.textContent = (s.startsWith('Saved') ? '💾 ' : '⚠️ ') + s;
      bubble.appendChild(file);
    });
    const files = steps.length;
    steps = steps.filter(function (s) { return !isFile(s); });
    if (files && !steps.length) return;
    const box = document.createElement('details');
    box.className = 'msg-steps';
    box.open = wasOpen;
    box.dataset.testid = 'msg-steps';
    const head = document.createElement('summary');
    head.textContent = steps.length ? '📁 ' + steps[steps.length - 1] + ' · ' + steps.length + (steps.length === 1 ? ' lookup' : ' lookups') : '📁 No files were opened for this answer';
    box.appendChild(head);
    const list = document.createElement('ul');
    steps.forEach(function (s) {
      const li = document.createElement('li');
      li.textContent = s;
      list.appendChild(li);
    });
    box.appendChild(list);
    bubble.appendChild(box);
  }

  return { show: show, saved: saved };
})();