# ERD-DELTA v163 — Every state stands out (ratify, D-63)

Records a direct change (D-132) the CEO asked for on 2026-12-28. No coder work.

Tests read the class of a switch, never its look, so a switch that looked reversed passed. The new tests compare pictures of each switch, off and on, in all ten themes. They found two weak states, now fixed in `src/static/style.css`: the open chat in Neon and the 3D button in Matrix. The thinking and web switches now carry `aria-pressed`, and the test fails if a switch that carries it is not checked.

## Changed acceptance criteria

- AC-369: WHEN a switch is turned on, Testchat SHALL make it stand out from its surroundings clearly more than when it is off, such that on and off are told apart by eye in every theme, and SHALL state on or off in `aria-pressed`.
- AC-370: WHILE a row is the chosen one, in the chat list or in quick jump, Testchat SHALL give it a background that differs visibly from the other rows, such that it is found at a glance in every theme.

## Superseded acceptance criteria

None.

## Changed files

None. The three files are carried acceptance-only (no_edit) to own the tests' pins and checks.

## Task DAG

Three acceptance-only tasks. No source file changes. The order only fixes which is checked first.

Task order: T1 (src/static/app.js) -> T2 (src/static/index.html) -> T3 (src/static/style.css)

## Coder briefs (verbatim)

### T1 — src/static/app.js

No source edits (no_edit file). This task owns the signal that switches state on or off.

### T2 — src/static/index.html

No source edits (no_edit file). This task owns the signal that switches start as off.

### T3 — src/static/style.css

No source edits (no_edit file). This task owns the acceptance signal that every state stands out in every theme.

## Test-to-file mapping

* `tests/test_ui_states.py::test_every_switch_stands_out_when_on_in_every_theme` -> `src/static/style.css`
* `tests/test_ui_states.py::test_the_chosen_row_stands_out_in_every_theme` -> `src/static/style.css`
