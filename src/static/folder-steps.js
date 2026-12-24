// The "what was opened" list under a reply from a chat with a folder.
window.FolderSteps = (function () {
  // steps: undefined = no folder was connected; [] = nothing was opened.
  function show(bubble, steps) {
    const old = bubble.querySelector('.msg-steps');
    const wasOpen = !!(old && old.open);
    if (old) old.remove();
    if (!steps) return;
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

  return { show: show };
})();