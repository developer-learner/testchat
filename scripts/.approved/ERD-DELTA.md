# ERD-DELTA v143 — Conversation attachments: visible remove control on pending chips

Carried over from the Qwen3.8 comparison run, where the live host check found the pending chip's remove control too small to see. On this branch the × renders at about 11.8 px; no frozen test pinned a minimum size.

## Changed acceptance criteria

- AC-247: WHEN files are pending, Testchat SHALL show each chip with a visible remove control of at least 12 by 12 pixels carrying a visible symbol, such that adjacent chips never touch.

## Superseded acceptance criteria

None.

## Changed files

- `src/static/attachments.js` — EDIT

Acceptance-only carry (no_edit_files): `src/api/chat.py`, `src/static/app.js`, `src/static/threads.js`, `src/api/threads.py`, `src/services/attachments.py`.

## Test-to-file mapping

* `tests/test_ui_attachment_preview_visible.py::test_preview_chips_and_remove_are_visible` -> `src/static/attachments.js`

## Task DAG

Task order: T1 (src/static/attachments.js) -> T2 (src/api/chat.py) -> T3 (src/static/app.js) -> T4 (src/static/threads.js) -> T5 (src/api/threads.py) -> T6 (src/services/attachments.py)

`src/api/chat.py` depends on `src/static/attachments.js`
`src/static/app.js` depends on `src/api/chat.py`
`src/static/threads.js` depends on `src/static/app.js`
`src/api/threads.py` depends on `src/static/threads.js`
`src/services/attachments.py` depends on `src/api/threads.py`

## Coder briefs (verbatim)

### T1 — src/static/attachments.js (edit)

Make exactly one edit to src/static/attachments.js in renderList, as one SEARCH/REPLACE block whose SEARCH text is the single line quoted. Change nothing else.

Replace the line (eight leading spaces)
        removeBtn.textContent = '×';
with
        removeBtn.textContent = '×';
        removeBtn.style.minWidth = '1.5em';
        removeBtn.style.minHeight = '1.5em';

### T2 — src/api/chat.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T3 — src/static/app.js (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T4 — src/static/threads.js (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T5 — src/api/threads.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.

### T6 — src/services/attachments.py (edit)

No change. This file is carried as acceptance-only (no_edit_files); its tests and smoke check gate it. If asked, reply with exactly the single line === NO CHANGES ===.
