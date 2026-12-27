# ERD-DELTA v161 — The folder tag shows write access

Only the look of the permission changes. The `folder-write` button moves to the left of the folder's name and holds two icons; CSS shows one of them. `folder.js` puts the class `can-save` on the tag, which takes the theme's accent colour. The model is told to point the user to the padlock.

## Changed acceptance criteria

- AC-365: WHEN the user connects a folder, Testchat SHALL show it read-only with a padlock on the left of its name and the remove button on the right, and WHEN the user presses the padlock it SHALL show a pencil and give the whole tag the theme's strong colour, such that a chat that may save is told apart at a glance until the user presses again.

## Superseded acceptance criteria

- AC-361: narrowed. The permission is shown by the padlock or pencil and the colour of the tag (AC-365), not by words. The rest stands.

## Changed files

- `src/services/folder_prompt.py` — EDIT
- `src/static/folder.css` — EDIT
- `src/static/index.html` — EDIT
- `src/static/folder.js` — EDIT

## Test-to-file mapping

* `tests/test_folder_write.py::test_nothing_is_saved_until_the_user_allows_it` -> `src/services/folder_prompt.py`
* `tests/test_ui_folder_write.py::test_a_chat_starts_read_only_and_remembers_the_permission` -> `src/static/folder.js`
* `tests/test_ui_folder_write.py::test_the_permission_is_for_one_folder_in_one_chat` -> `src/static/folder.js`
* `tests/test_ui_folder_write.py::test_the_folder_tag_stands_out_while_the_model_may_save` -> `src/static/folder.js`

## Task DAG

Task order: T22 (src/services/folder_prompt.py) -> T24 (src/static/folder.css) -> T15 (src/static/index.html) -> T25 (src/static/folder.js)

`src/static/folder.css` depends on `src/services/folder_prompt.py`
`src/static/index.html` depends on `src/static/folder.css`
`src/static/folder.js` depends on `src/static/index.html`

## Coder briefs (verbatim)

### T22 — src/services/folder_prompt.py (replaces)

Reply with exactly these 1 SEARCH/REPLACE blocks for src/services/folder_prompt.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
    "You cannot save files here. If the user asks for one, tell them to press “Read only” beside "
=======
    "You cannot save files here. If the user asks for one, tell them to press the padlock beside "
>>>>>>> REPLACE
```

### T24 — src/static/folder.css (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/static/folder.css, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
.folder-chip { display: inline-flex; align-items: center; gap: 0.4em; box-sizing: border-box; max-width: calc(100% - 3rem); margin: 0.5rem max(1.5rem, calc((100% - 52rem) / 2)); padding: 0.2em 0.4em 0.2em 0.8em; border: 1px solid var(--input-border); border-radius: var(--row-radius); background: var(--panel); color: var(--muted-text); font-size: 0.85em; }
=======
.folder-chip { display: inline-flex; align-items: center; gap: 0.4em; box-sizing: border-box; max-width: calc(100% - 3rem); margin: 0.5rem max(1.5rem, calc((100% - 52rem) / 2)); padding: 0.2em 0.4em; border: 1px solid var(--input-border); border-radius: var(--row-radius); background: var(--panel); color: var(--muted-text); font-size: 0.85em; }
>>>>>>> REPLACE
<<<<<<< SEARCH
/* A word, not an icon: it says what the model may do here. */
.folder-chip .folder-write { flex: none; padding: 0.1em 0.7em; border: 1px solid var(--input-border); border-radius: 1em; }
.folder-chip .folder-write[aria-pressed="true"] { border-color: var(--accent); color: var(--accent); }
@container (min-width: 78rem) {
=======
/* A padlock while the model may only read, a pencil on a lit tag once it may save. */
.folder-chip .folder-write { display: grid; place-items: center; flex: none; padding: 0; }
.folder-open, .can-save .folder-locked { display: none; }
.can-save .folder-open { display: block; }
.folder-chip.can-save { border-color: var(--accent); background: color-mix(in srgb, var(--accent) 14%, var(--panel)); box-shadow: 0 0 0 1px var(--accent); color: var(--text); }
.can-save .folder-write { color: var(--accent); }
@container (min-width: 68rem) {
>>>>>>> REPLACE
```

### T15 — src/static/index.html (replaces)

Reply with exactly these 1 SEARCH/REPLACE blocks for src/static/index.html, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
        <span class="folder-chip" data-testid="folder-chip"><svg class="bar-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18V6.5A1.5 1.5 0 0 1 4.5 5h4.6l2.2 2.5h8.2A1.5 1.5 0 0 1 21 9v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18z"/></svg><span id="folder-name"></span><button type="button" class="folder-write" id="folder-write" data-testid="folder-write" aria-pressed="false">Read only</button><button type="button" id="folder-remove" data-testid="folder-remove" title="Stop reading this folder" aria-label="Stop reading this folder">×</button></span>
=======
        <span class="folder-chip" data-testid="folder-chip"><button type="button" class="folder-write" id="folder-write" data-testid="folder-write" aria-label="Let the model save new files" aria-pressed="false"><svg class="bar-icon folder-locked" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10.5" width="14" height="9.5" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/></svg><svg class="bar-icon folder-open" viewBox="0 0 24 24" aria-hidden="true"><path d="M4.5 19.5l1-4L16 5a1.9 1.9 0 0 1 3 3L8.5 18.5z"/><path d="M13.8 7.2l3 3"/></svg></button><span id="folder-name"></span><button type="button" id="folder-remove" data-testid="folder-remove" title="Stop reading this folder" aria-label="Stop reading this folder">×</button></span>
>>>>>>> REPLACE
```

### T25 — src/static/folder.js (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/static/folder.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
  const name = document.getElementById('folder-name');
=======
  const name = document.getElementById('folder-name');
  const chip = document.querySelector('.folder-chip');
>>>>>>> REPLACE
<<<<<<< SEARCH
    write.textContent = canSave ? 'Can save' : 'Read only';
=======
    chip.classList.toggle('can-save', canSave);
>>>>>>> REPLACE
```
