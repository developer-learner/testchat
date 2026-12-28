# ERD-DELTA v162 — The thinking button (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-28 and accepted (PR 28). No coder work.

The page hid all thinking text until the answer began, forgot the button on reload, and in eight of ten themes the shared button fill made off look like on. `src/static/app.js` now draws the thinking text under the placeholder and keeps the setting in localStorage `testchat-thinking`. `src/static/style.css` gives the button its own off and on look.

## Changed acceptance criteria

- AC-366: WHILE a model is thinking and has not yet answered, WHEN the thinking button is on, Testchat SHALL show the thinking text below the "thinking..." placeholder as it arrives, such that pressing the button shows or hides it at once.
- AC-367: WHEN the page is reloaded, Testchat SHALL keep the thinking button as the user last left it, such that it is also the same in every chat, and it is off until first pressed.
- AC-368: WHILE the thinking button is off, Testchat SHALL show it as an outline without a fill, and WHILE it is on SHALL show it filled, such that the two are told apart in every theme, with the pointer on the button or away from it.

## Superseded acceptance criteria

None.

## Changed files

None. `src/static/app.js` and `src/static/style.css` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

Two acceptance-only tasks. No source file changes. The order only fixes which is checked first.

Task order: T1 (src/static/app.js) -> T2 (src/static/style.css)

## Coder briefs (verbatim)

### T1 — src/static/app.js

No source edits (no_edit file). This task owns the acceptance signal that thinking text shows while it arrives and that the button keeps its setting.

### T2 — src/static/style.css

No source edits (no_edit file). This task owns the acceptance signal that off is an outline and on is filled in every theme.

## Test-to-file mapping

* `tests/test_ui_thinking.py::test_thinking_shows_while_it_arrives` -> `src/static/app.js`
* `tests/test_ui_thinking.py::test_choice_survives_reload_and_new_chats` -> `src/static/app.js`
* `tests/test_ui_thinking.py::test_off_is_an_outline_and_on_is_filled_in_every_theme` -> `src/static/style.css`
