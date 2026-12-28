# ERD-DELTA v167 — Price before a formula on the same line

In `src/static/math.js`, scanning from an opening single `$` must stop at the first unescaped `$` on the line: if that `$` cannot close a formula (preceded by space or followed by a digit), abandon the opening `$` as plain text so any formula later on the same line still renders.

## Changed acceptance criteria

- AC-405: WHEN a reply has a price like `$5` or `$5-$10` before an inline `$...$` or display `$$...$$` formula on the same line, Testchat SHALL leave the price as plain text and typeset the formula that follows it, such that prices never swallow later formulas on the same line.

## Superseded acceptance criteria

- None.

## Changed files

- `src/static/math.js` — EDIT

## Test-to-file mapping

* `tests/test_math_text.py::test_prices_and_code_keep_their_dollar_signs` -> `src/static/math.js`
* `tests/test_math_text.py::test_a_price_before_a_formula_on_the_same_line_keeps_both` -> `src/static/math.js`
* `tests/test_math_text.py::test_each_kind_of_formula_is_taken_out_in_order` -> `src/static/math.js`
* `tests/test_math_text.py::test_katex_gets_the_raw_formula_once` -> `src/static/math.js`
* `tests/test_math_text.py::test_a_broken_formula_shows_what_was_written` -> `src/static/math.js`
* `tests/test_math_text.py::test_a_formula_cannot_add_links_or_page_code` -> `src/static/math.js`

## Task DAG

Task order: T26 (src/static/math.js)

`src/static/math.js` depends on nothing in this delta.

## Coder briefs (verbatim)

### T26 — src/static/math.js (replaces)

Edit src/static/math.js. Keep everything else in the file unchanged.

In protect(text), when scanning forward from an opening single $ for a closing single $ on the same line, stop the inner loop as soon as you hit any unescaped $ (not preceded by a backslash): if that $ is a valid closer (not preceded by a space or backslash, and not followed by a digit), match the formula as before; otherwise break out of the inner loop immediately so the opening $ is left as plain text and scanning resumes right after it. That way a price like "$5" or "$5-$10" never skips past a later "$" to swallow an inline or display formula on the same line (such as "A $5 small pizza covers $\pi r^2$").
