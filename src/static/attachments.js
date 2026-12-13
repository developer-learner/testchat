const MAX_SIZE = 5 * 1024 * 1024;
const MAX_PER_MESSAGE = 4;

let records = [];
let busy = false;
let generation = 0;

function read() {
    return busy ? null : [...records];
}

function reset() {
    generation++;
    records = [];
    error('');
    busy = false;
    const input = document.querySelector('[data-testid="attachment-input"]');
    if (input) input.value = '';
    render();
}

function error(message) {
    const el = document.querySelector('.attachment-error, [data-testid="attachment-error"]');
    if (el) el.textContent = message;
}

function label(file) {
    const span = document.createElement('span');
    span.dataset.testid = 'attachment-saved';
    span.style.display = 'inline-block';
    span.style.marginRight = '0.75em';
    span.textContent = `${file.name} (${file.size} bytes)`;
    return span;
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
    return all.filter((a) => a.kind).map((a) => ({ name: a.name, media_type: a.media_type, data: a.data }));
}

function formatSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

function render() {
    const list = document.getElementById('attachment-list');
    if (!list) return;
    while (list.firstChild) list.removeChild(list.firstChild);
    for (let i = 0; i < records.length; i++) {
        const rec = records[i];
        const chip = document.createElement('span');
        chip.dataset.testid = 'attachment-preview';
        chip.style.display = 'inline-flex';
        chip.style.alignItems = 'center';
        chip.style.gap = '0.25em';
        chip.style.padding = '0.2em 0.5em';
        chip.style.margin = '0.2em';
        chip.style.borderRadius = '1em';
        chip.style.backgroundColor = 'var(--surface-color, #e0e0e0)';
        chip.style.color = 'var(--text-color, inherit)';
        chip.style.fontSize = '0.85em';

        if (rec.kind === 'image') {
            const thumb = document.createElement('img');
            thumb.setAttribute('data-testid', 'attachment-thumb');
            thumb.alt = '';
            thumb.src = `data:${rec.media_type};base64,${rec.data}`;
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
            records.splice(i, 1);
            render();
        });
        chip.appendChild(removeBtn);

        list.appendChild(chip);
    }
}

async function uploadFile(file, gen) {
    if (!file.name || file.name.length > 180) {
        error(`Invalid filename`);
        return null;
    }
    if (file.size > MAX_SIZE) {
        error(`${file.name} exceeds the 5 MiB limit`);
        return null;
    }

    let response;
    try {
        response = await fetch(`/api/v1/attachments?name=${encodeURIComponent(file.name)}`, {
            method: 'POST',
            body: file,
        });
    } catch (networkErr) {
        if (gen !== generation) return null;
        error(`Network error uploading ${file.name}`);
        return null;
    }

    if (gen !== generation) return null;

    if (!response.ok) {
        let detail = `Upload failed for ${file.name}`;
        try {
            const errBody = await response.json();
            if (errBody && errBody.detail) detail = errBody.detail;
        } catch (parseErr) {
            // use default detail
        }
        error(detail);
        return null;
    }

    let data;
    try {
        data = await response.json();
    } catch (parseErr) {
        error(`Invalid response for ${file.name}`);
        return null;
    }

    if (gen !== generation) return null;

    const record = { name: data.name, size: data.size, text: data.text, data: data.data };
    if (data.kind) Object.assign(record, { kind: data.kind, media_type: data.media_type });
    return record;
}

async function handleFiles(fileList) {
    const files = Array.from(fileList);
    if (files.length === 0) return;

    const input = document.querySelector('[data-testid="attachment-input"]');
    if (input) input.value = '';

    if (records.length + files.length > MAX_PER_MESSAGE) {
        error(`Maximum ${MAX_PER_MESSAGE} attachments per message`);
        return;
    }

    const composer = document.querySelector('.composer, form');
    let savedDraft = '';
    if (composer) {
        const textarea = composer.querySelector('textarea, [contenteditable]');
        if (textarea) {
            savedDraft = textarea.value !== undefined ? textarea.value : (textarea.textContent || '');
        }
    }

    const currentGen = generation;
    busy = true;

    for (const file of files) {
        if (currentGen !== generation) break;
        const record = await uploadFile(file, currentGen);
        if (currentGen !== generation) break;
        if (record) {
            records.push(record);
        }
    }

    if (currentGen !== generation) return;

    busy = false;
    render();

    if (savedDraft && composer) {
        const textarea = composer.querySelector('textarea, [contenteditable]');
        if (textarea) {
            if (textarea.value !== undefined) textarea.value = savedDraft;
            else textarea.textContent = savedDraft;
        }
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
            fileInput.click();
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

window.Attachments = { read, reset, label, documentsFor, imagesFor, error };

export { read, reset, label, documentsFor, imagesFor, error };