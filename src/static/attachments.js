const MAX_SIZE = 25 * 1024 * 1024;
const MAX_PER_MESSAGE = 10;

// Files waiting to be sent stay with their chat until they are sent, removed
// or the page is reloaded. `tray` is the open chat's; an upload keeps the tray
// it started with, so it lands in its own chat also after a switch.
const trays = new Map();   // chat id -> tray, for the chats not on screen
let openId = null;
let tray = newTray();

function newTray() {
    return { records: [], busy: false };
}

function read() {
    return tray.busy ? null : [...tray.records];
}

function show() {
    error('');
    const input = document.querySelector('[data-testid="attachment-input"]');
    if (input) input.value = '';
    render();
}

function reset() {
    tray = newTray();
    show();
}

// Called whenever the chat list is drawn, which includes every switch.
function sync() {
    const id = window.TC.activeThreadId;
    if (id === openId) return;
    // Files picked before the chats had loaded go to the chat that opens.
    if (openId !== null) {
        trays.set(openId, tray);
        tray = trays.get(id) || newTray();
        trays.delete(id);
        show();
    }
    openId = id;
}

function drop(id) {
    trays.delete(id);
    if (id === openId) reset();
}

// The chat got another id (threads.js).
function move(from, to) {
    if (openId === from) openId = to;
    if (trays.has(from)) trays.set(to, trays.get(from));
    trays.delete(from);
}

function waiting() {
    return tray.busy || tray.records.length > 0;
}

function error(message) {
    const el = document.querySelector('.attachment-error, [data-testid="attachment-error"]');
    if (el) el.textContent = message;
}

const BUSY_MESSAGE = 'Wait for the upload to finish, then send again';

function errorBusy() {
    error(BUSY_MESSAGE);
}

// Put attachments back in the composer after a send that did not go through.
function restore(list) {
    if (tray.busy || tray.records.length) return;
    tray.records = [...list];
    render();
}

function label(file) {
    const span = document.createElement('span');
    span.dataset.testid = 'attachment-saved';
    span.style.display = 'block';
    span.style.marginTop = '0.3em';
    const text = `${file.name} (${file.size} bytes)`;
    if (!file.data && !file.file) {
        span.textContent = text;
        return span;
    }
    if (file.kind === 'image' && INLINE_TYPES.has(file.media_type)) {
        const thumb = document.createElement('img');
        thumb.className = 'attachment-saved-thumb';
        thumb.alt = file.name;
        thumb.src = pictureUrl(file);
        thumb.style.display = 'block';
        thumb.style.maxWidth = '200px';
        thumb.style.maxHeight = '200px';
        thumb.style.borderRadius = '6px';
        thumb.style.marginTop = '0.4em';
        thumb.style.cursor = 'pointer';
        thumb.addEventListener('click', () => openAttachment(file));
        span.appendChild(thumb);
    }
    const link = document.createElement('a');
    link.href = '#';
    link.textContent = text;
    link.title = 'Open ' + file.name;
    link.style.color = 'inherit';
    link.addEventListener('click', (ev) => {
        ev.preventDefault();
        openAttachment(file);
    });
    span.appendChild(link);
    return span;
}

const INLINE_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp', 'application/pdf']);

// Larger originals are kept by the server and named by id.
function pictureUrl(file) {
    if (file.file) return `/api/v1/files/${file.file}`;
    return `data:${file.media_type};base64,${file.data}`;
}

function attachmentType(file) {
    if (INLINE_TYPES.has(file.media_type)) return file.media_type;
    if (/\.pdf$/i.test(file.name)) return 'application/pdf';
    // Served as plain text so .html/.js open as source, never execute.
    return /\.(docx|xlsx)$/i.test(file.name) ? 'application/octet-stream' : 'text/plain;charset=utf-8';
}

async function bytesOf(file) {
    if (file.file) return (await fetch(pictureUrl(file))).arrayBuffer();
    return Uint8Array.from(atob(file.data), (c) => c.charCodeAt(0));
}

async function openAttachment(file) {
    const bytes = await bytesOf(file);
    const type = attachmentType(file);
    const url = URL.createObjectURL(new Blob([bytes], { type }));
    if (type === 'application/octet-stream') {
        const a = document.createElement('a');
        a.href = url;
        a.download = file.name;
        a.click();
    } else {
        window.open(url, '_blank', 'noopener');
    }
    setTimeout(() => URL.revokeObjectURL(url), 60000);
}

function documentsFor(messages, pending) {
    const result = [];
    for (const msg of messages) {
        if (msg.role === 'user' && Array.isArray(msg.attachments)) {
            for (const att of msg.attachments) {
                if (att.kind) continue;
                result.push({ name: att.name, text: att.text });
            }
        }
    }
    for (const rec of pending) {
        if (rec.kind) continue;
        result.push({ name: rec.name, text: rec.text });
    }
    return result;
}

function imagesFor(messages, pending) {
    const all = [];
    for (const msg of messages) {
        if (msg.role === 'user' && Array.isArray(msg.attachments)) all.push(...msg.attachments);
    }
    all.push(...pending);
    return all.filter((a) => a.kind).map((a) => ({
        name: a.name, media_type: a.media_type, ...(a.file ? { file: a.file } : { data: a.data }),
    }));
}

function formatSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

function render() {
    const list = document.getElementById('attachment-list');
    if (!list) return;
    window.FileRoom.show(tray.records);
    while (list.firstChild) list.removeChild(list.firstChild);
    for (let i = 0; i < tray.records.length; i++) {
        const rec = tray.records[i];
        const chip = document.createElement('span');
        chip.dataset.testid = 'attachment-preview';
        chip.style.display = 'inline-flex';
        chip.style.alignItems = 'center';
        chip.style.gap = '0.25em';
        chip.style.padding = '0.2em 0.5em';
        chip.style.margin = '0.2em';
        chip.style.borderRadius = '1em';
        chip.style.backgroundColor = 'var(--muted-bg)';
        chip.style.color = 'var(--text)';
        chip.style.border = '1px solid var(--border)';
        chip.style.fontSize = '0.85em';

        if (rec.kind === 'image') {
            const thumb = document.createElement('img');
            thumb.setAttribute('data-testid', 'attachment-thumb');
            thumb.alt = '';
            thumb.src = pictureUrl(rec);
            thumb.style.height = '1.5em';
            chip.appendChild(thumb);
        }
        const nameSpan = document.createElement('span');
        nameSpan.textContent = `${rec.name} (${formatSize(rec.size)})`;
        chip.appendChild(nameSpan);

        const removeBtn = document.createElement('button');
        removeBtn.type = 'button';
        removeBtn.className = 'attachment-remove';
        removeBtn.setAttribute('data-testid', 'attachment-remove');
        removeBtn.setAttribute('aria-label', `Remove ${rec.name}`);
        removeBtn.textContent = '\u00d7';
        removeBtn.style.minWidth = '1.5em';
        removeBtn.style.minHeight = '1.5em';
        removeBtn.addEventListener('click', () => {
            tray.records.splice(i, 1);
            render();
        });
        chip.appendChild(removeBtn);

        list.appendChild(chip);
    }
}

async function uploadFile(file, into) {
    if (!file.name || file.name.length > 180) {
        error(`Invalid filename`);
        return null;
    }
    if (file.size > MAX_SIZE) {
        error(`${file.name} exceeds the ${MAX_SIZE / 1048576} MiB limit`);
        return null;
    }

    let response;
    try {
        response = await fetch(`/api/v1/attachments?name=${encodeURIComponent(file.name)}`, {
            method: 'POST',
            body: file,
        });
    } catch (networkErr) {
        if (into === tray) error(`Network error uploading ${file.name}`);
        return null;
    }

    if (!response.ok) {
        let detail = `Upload failed for ${file.name}`;
        try {
            const errBody = await response.json();
            if (errBody && errBody.detail) detail = errBody.detail;
        } catch (parseErr) {
            // use default detail
        }
        if (into === tray) error(detail);
        return null;
    }

    try {
        return await response.json();   // the record that is saved with the message
    } catch (parseErr) {
        if (into === tray) error(`Invalid response for ${file.name}`);
        return null;
    }
}

async function handleFiles(fileList, into = tray) {
    const files = Array.from(fileList);
    if (files.length === 0) return;

    const input = document.querySelector('[data-testid="attachment-input"]');
    if (input) input.value = '';

    if (into.records.length + files.length > MAX_PER_MESSAGE) {
        if (into === tray) error(`Maximum ${MAX_PER_MESSAGE} attachments per message`);
        return;
    }

    into.busy = true;
    if (into === tray) error('');   // about an earlier file
    for (const file of files) {
        const record = await uploadFile(file, into);
        if (record) into.records.push(record);
    }
    into.busy = false;
    if (into !== tray) return;
    const shown = document.querySelector('[data-testid="attachment-error"]');
    if (shown && shown.textContent === BUSY_MESSAGE) error('');
    render();
}

// One Mac window for files or a folder. Where the server cannot open it, the
// browser's own picker (files only) is used instead.
async function choose(button, fileInput) {
    const into = tray;
    const connectFolder = window.Folder.forOpenChat();
    button.disabled = true;
    error('');
    try {
        const response = await fetch('/api/v1/folders/pick', { method: 'POST' });
        if (response.status === 501) {
            fileInput.click();
            return;
        }
        const chosen = await response.json();
        if (!response.ok) {
            if (into === tray) error(chosen.detail);
            return;
        }
        if (chosen.folder) connectFolder(chosen.folder.path);
        await handleFiles(chosen.files.map((f) =>
            new File([Uint8Array.from(atob(f.data), (c) => c.charCodeAt(0))], f.name)), into);
    } catch (pickErr) {
        if (into === tray) error('Could not open the file window. Is Testchat running?');
    } finally {
        button.disabled = false;
    }
}

function wireEvents() {
    const attachBtn = document.querySelector('[data-testid="attach-btn"]');
    const fileInput = document.querySelector('[data-testid="attachment-input"]');
    const messageForm = document.getElementById('message-input')?.closest('form')
        || document.querySelector('#message-input')?.closest('form');

    if (attachBtn && fileInput) {
        attachBtn.addEventListener('click', (e) => {
            e.preventDefault();
            choose(attachBtn, fileInput);
        });

        fileInput.addEventListener('change', () => {
            if (fileInput.files && fileInput.files.length > 0) {
                handleFiles(fileInput.files);
            }
        });
    }

    if (messageForm) {
        messageForm.addEventListener('dragover', (e) => {
            e.preventDefault();
            e.stopPropagation();
        });

        messageForm.addEventListener('drop', (e) => {
            e.preventDefault();
            e.stopPropagation();
            if (e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files.length > 0) {
                handleFiles(e.dataTransfer.files);
            }
        });
    }
}

try {
    wireEvents();
} catch (wireErr) {
    // Composer controls absent — standalone import is allowed
}

window.Attachments = { add: handleFiles, read, reset, restore, label, documentsFor, imagesFor, error, errorBusy, sync, drop, move, waiting };
if (window.TC) openId = window.TC.activeThreadId;

export { read, reset, restore, label, documentsFor, imagesFor, error, errorBusy };