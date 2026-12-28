// Pasting into the message box: copied pictures and files are attached. Copied
// text stays text, also when the program it came from (Word, Excel) put a
// picture of it on the clipboard as well.
document.getElementById('chat-form').addEventListener('paste', function (event) {
  const files = Array.from(event.clipboardData.files);
  const text = event.clipboardData.getData('text/plain').trim();
  if (!files.length || (text && !files.some(function (f) { return text.includes(f.name); }))) return;
  event.preventDefault();
  window.Attachments.add(files.map(function (f) {
    if (!/^image\.\w+$/.test(f.name)) return f;   // a screenshot has no name of its own
    const time = new Date().toTimeString().slice(0, 8).replace(/:/g, '.');
    return new File([f], 'Pasted ' + time + f.name.slice(5), { type: f.type });
  }));
});