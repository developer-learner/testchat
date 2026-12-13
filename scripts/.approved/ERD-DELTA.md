# ERD-DELTA v142 — Conversation attachments: saved-label fallback matches label()

Found by a fresh full-suite run before push: when a conversation renders before /static/attachments.js has loaded, threads.js used its own fallback label 'name (0 KB)' without spacing, so AC-243/AC-244 held only when the module won the race.

## Changed acceptance criteria

- AC-246: WHEN a conversation is opened before the composer module has loaded, Testchat SHALL render each saved attachment label in the same text and spacing as label() does, such that labels read 'name (N bytes)' and adjacent labels never touch.

## Superseded acceptance criteria

None.

## Changed files

- `src/static/threads.js` — EDIT

Acceptance-only carry (no_edit_files): `src/api/chat.py`, `src/static/app.js`, `src/static/attachments.js`, `src/api/threads.py`, `src/services/attachments.py`.

## Test-to-file mapping

* `tests/test_ui_attachment_fallback.py::test_saved_labels_without_composer_module` -> `src/static/threads.js`

## Task DAG

Task order: T1 (src/static/threads.js) -> T2 (src/api/chat.py) -> T3 (src/static/app.js) -> T4 (src/static/attachments.js) -> T5 (src/api/threads.py) -> T6 (src/services/attachments.py)

`src/api/chat.py` depends on `src/static/threads.js`
`src/static/app.js` depends on `src/api/chat.py`
`src/static/attachments.js` depends on `src/static/app.js`
`src/api/threads.py` depends on `src/static/attachments.js`
`src/services/attachments.py` depends on `src/api/threads.py`

## Coder briefs (verbatim)

### T1 — src/static/threads.js (edit)

Make exactly one edit to src/static/threads.js, as one SEARCH/REPLACE block whose SEARCH text is the single line quoted. Change nothing else.

Replace the line (twelve leading spaces)
            fallbackSpan.textContent = file.name + ' (' + Math.round(file.size / 1024) + ' KB)';
with these three lines
            fallbackSpan.textContent = file.name + ' (' + file.size + ' bytes)';
            fallbackSpan.style.display = 'inline-block';
            fallbackSpan.style.marginRight = '0.75em';

### T2 — src/api/chat.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T3 — src/static/app.js (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T4 — src/static/attachments.js (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T5 — src/api/threads.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T6 — src/services/attachments.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its existing tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.
