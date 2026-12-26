// Pictures drawn by a picture model: shown in the reply and larger on click.
// The reply's stored text is what search finds and chat models later see.
window.Pictures = (function () {
  const box = document.createElement('div');
  box.className = 'modal-overlay picture-view';
  box.dataset.testid = 'picture-view';
  box.hidden = true;
  const large = document.createElement('img');
  box.appendChild(large);
  document.body.appendChild(box);

  function close() { box.hidden = true; }
  box.addEventListener('click', close);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !box.hidden) { e.stopImmediatePropagation(); close(); }
  }, true);

  function isModel(id) {
    return Array.from(document.getElementById('model-select').options).some(function (o) {
      return o.value === id && o.dataset.picture === 'true';
    });
  }

  function textFor(prompt) { return '[Picture: ' + prompt + ']'; }

  function fileName(text) {
    const words = text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
    return (words.slice(0, 6).join('-') || 'picture') + '.png';
  }

  // Replaces the bubble's text with the picture.
  function show(bubble, reply) {
    const asked = reply.content.replace(/^\[Picture: |\]$/g, '');
    const url = '/api/v1/pictures/' + reply.picture;
    const open = document.createElement('button');
    open.type = 'button';
    open.className = 'picture-open';
    open.title = 'See it larger';
    const img = document.createElement('img');
    img.dataset.testid = 'reply-picture';
    img.width = img.height = 1024;   // keeps its place while it loads
    img.alt = asked;
    img.src = url;
    open.appendChild(img);
    open.addEventListener('click', function () { large.src = url; large.alt = asked; box.hidden = false; });
    const save = document.createElement('a');
    save.className = 'picture-save';
    save.dataset.testid = 'picture-save';
    save.href = url;
    save.download = fileName(asked);
    save.textContent = 'Save picture';
    img.addEventListener('error', function () {
      bubble.classList.remove('picture');
      open.replaceWith('This picture is no longer on this Mac.');
      save.remove();
    });
    bubble.classList.add('picture');
    bubble.replaceChildren(open, save);
  }

  return { isModel: isModel, textFor: textFor, show: show };
})();