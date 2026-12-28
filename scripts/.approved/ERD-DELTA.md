# ERD-DELTA v166 — Code colouring and maths

Replies show formulas as typeset maths (KaTeX) and code in colour (highlight.js), offline and in every theme. Both libraries are already stored unchanged in `src/static/vendor/` (third-party files, not built here). `math.js` takes formulas out of a reply before it is escaped and typesets them afterwards; `code-colours.js` colours fenced code by its language; `markdown.js` calls both when they are there, so `app.js`, `threads.js` and `answers.js` need no change and copy, search and saved chats keep the original text. `decode.js` skips maths, `code-math.css` takes its colours from the theme variables, and `index.html` loads it all from the app's own files.

## Changed acceptance criteria

- AC-398: WHEN a reply contains a formula between `\(` and `\)` or single `$` signs (inline), or between `\[` and `\]` or `$$` (display), also over several lines and inside lists, tables and bold text, Testchat SHALL show it as typeset maths made by KaTeX, which receives the formula's own characters (`_`, `*`, `<`, `&`, `|` included) unchanged, such that formulas read as maths.
- AC-399: Testchat SHALL leave as plain text a `$` preceded by a backslash, an opening `$` followed by a space, a closing `$` preceded by a space or followed by a digit, and every `$` inside code, such that amounts like "$5 and $10" and code stay as written.
- AC-400: IF a formula cannot be typeset, or KaTeX or highlight.js is not there, Testchat SHALL show what was written as plain text, delimiters included, and SHALL never let a formula or a code block's language name add links, ids, tags or page code.
- AC-401: WHEN a fenced code block names a language that highlight.js knows (aliases included), Testchat SHALL colour the code with colours taken from the current theme's own variables; an unknown, empty or odd language name SHALL leave the code plain, and the code's text and its copy button stay the same.
- AC-402: Testchat SHALL show maths and coloured code alike while a reply streams, after a reload, for "Ask again" answers and in the compare view; an unfinished formula or code block SHALL show its text without an error; copying SHALL give the original text, the chat search SHALL still find it, saved chats SHALL stay unchanged, thinking text SHALL stay unformatted, and each formula SHALL be typeset once, such that long replies stream smoothly.
- AC-403: Testchat SHALL load KaTeX, its fonts and highlight.js only from its own files, such that maths and code colouring work without internet.
- AC-404: WHILE a formula or code block is wider than its reply, it SHALL scroll inside its own box, also at 390 pixels wide, and the Matrix theme's decode effect SHALL leave typeset maths alone.

## Superseded acceptance criteria

- None.

## Changed files

- `src/static/math.js` — NEW
- `src/static/code-colours.js` — NEW
- `src/static/markdown.js` — EDIT
- `src/static/decode.js` — EDIT
- `src/static/code-math.css` — NEW
- `src/static/index.html` — EDIT

## Test-to-file mapping

* `tests/test_math_text.py::test_prices_and_code_keep_their_dollar_signs` -> `src/static/math.js`
* `tests/test_math_text.py::test_each_kind_of_formula_is_taken_out_in_order` -> `src/static/math.js`
* `tests/test_math_text.py::test_katex_gets_the_raw_formula_once` -> `src/static/math.js`
* `tests/test_math_text.py::test_a_broken_formula_shows_what_was_written` -> `src/static/math.js`
* `tests/test_math_text.py::test_a_formula_cannot_add_links_or_page_code` -> `src/static/math.js`
* `tests/test_code_colours.py::test_known_languages_are_coloured` -> `src/static/code-colours.js`
* `tests/test_code_colours.py::test_unknown_or_odd_language_names_leave_code_plain` -> `src/static/code-colours.js`
* `tests/test_markdown_maths.py::test_formulas_inside_lists_tables_and_bold` -> `src/static/markdown.js`
* `tests/test_markdown_maths.py::test_display_maths_over_several_lines` -> `src/static/markdown.js`
* `tests/test_markdown_maths.py::test_code_blocks_are_coloured_and_keep_dollar_signs` -> `src/static/markdown.js`
* `tests/test_markdown_maths.py::test_replies_still_show_when_the_helpers_are_absent` -> `src/static/markdown.js`
* `tests/test_markdown_maths.py::test_thinking_text_is_left_as_it_is` -> `src/static/markdown.js`
* `tests/test_matrix_decode_maths.py::test_matrix_text_effect_leaves_formulas_alone` -> `src/static/decode.js`
* `tests/test_ui_code_and_maths.py::test_a_reply_shows_maths_and_coloured_code_offline` -> `src/static/index.html`
* `tests/test_ui_code_and_maths.py::test_saved_chats_reload_answers_and_compare_look_the_same` -> `src/static/index.html`
* `tests/test_ui_code_and_maths.py::test_half_arrived_formulas_and_code_show_their_text` -> `src/static/index.html`
* `tests/test_ui_code_and_maths.py::test_wide_formulas_and_code_scroll_inside_the_bubble_on_a_phone` -> `src/static/index.html`

## Task DAG

Task order: T26 (src/static/math.js) -> T27 (src/static/code-colours.js) -> T28 (src/static/markdown.js) -> T29 (src/static/decode.js) -> T30 (src/static/code-math.css) -> T31 (src/static/index.html)

`src/static/code-colours.js` depends on `src/static/math.js`
`src/static/markdown.js` depends on `src/static/math.js`
`src/static/markdown.js` depends on `src/static/code-colours.js`
`src/static/decode.js` depends on `src/static/markdown.js`
`src/static/code-math.css` depends on `src/static/decode.js`
`src/static/index.html` depends on `src/static/math.js`
`src/static/index.html` depends on `src/static/code-colours.js`
`src/static/index.html` depends on `src/static/markdown.js`
`src/static/index.html` depends on `src/static/code-math.css`

## Coder briefs (verbatim)

### T26 — src/static/math.js (new)

Create src/static/math.js, a plain script (no import or export) that sets window.MathText = { protect, render }. KaTeX is already in the app as src/static/vendor/katex/katex.min.js. Use it only as window.katex, looked up on each render call; never copy it at load time.

protect(text) finds formulas in raw reply text and returns { text, formulas }. First strip \u0002 and \u0003. Walk the string with one character index from 0 to length (never split by line, so multiple formulas on one line and multi-line formulas both work). At the start of a line (index 0 or right after \n), if ``` appears, copy unchanged until the end of the next line starting with ``` (or end of text). Copy inline code (`...` within one line, closing ` before \n) unchanged. Elsewhere, match from the current index to the nearest closing delimiter: $$...$$ or \[...\] (display: true) or \(...\) (display: false), all allowed to span lines; or $...$ (display: false) within one line, where the opening $ is not preceded by \ or $ and not followed by a space or $, and the closing $ is not preceded by a space or \ and not followed by a digit. Replace each match with \u0002 + index + \u0003 and push { tex, display, source } (tex is the unchanged inner text, source includes delimiters).

Keep one module-level Map outside render, keyed by display + "\u0000" + tex, so repeated render calls typeset each formula once. render(html, formulas) replaces each \u0002<n>\u0003 using window.katex.renderToString(tex, { displayMode: display, throwOnError: true }) and caches the HTML. If window.katex is missing or throws, return source with & < > " escaped as HTML entities and do not cache it.

### T27 — src/static/code-colours.js (new)

Create src/static/code-colours.js, a plain script (no import or export) that sets window.CodeColours = { paint }. highlight.js is already in the app as src/static/vendor/highlight/highlight.min.js. Use it only as window.hljs, looked up on each call.

paint(code, info) returns the HTML that goes inside a code block's <code>. code is the block's text, already HTML-escaped as &amp; &lt; &gt; &quot;. info is the text after the opening ``` and may be empty. The language is the first word of info, lowercased.

If window.hljs exists and window.hljs.getLanguage(language) gives a language: turn the four entities back into & < > " (&amp; last) and return window.hljs.highlight(that text, { language: language, ignoreIllegals: true }).value. In every other case, and if highlighting throws, return code unchanged. Never put info itself into the result.

Keep one module-level Map outside paint, keyed by language and code, and empty it when it holds 300 entries.

### T28 — src/static/markdown.js (replaces)

Edit src/static/markdown.js so replies show maths and coloured code. window.MathText comes from src/static/math.js and window.CodeColours from src/static/code-colours.js. Either may be missing: look each up at the moment of rendering, and when one is missing, do that part as before. Everything else in the file stays unchanged.

In renderBlocks, a fenced code block keeps the text after ``` on its opening line, trimmed, as info. What goes between its <code> tags becomes window.CodeColours.paint(the joined lines, info) instead of the joined lines.

In renderThink, for each part outside thinking: before escaping, if window.MathText exists, call window.MathText.protect(part) and go on with its text. After renderBlocks has made that part's HTML, pass the HTML and the formulas to window.MathText.render and use what it returns. Thinking parts stay exactly as they are.

### T29 — src/static/decode.js (replaces)

Edit src/static/decode.js. The Matrix decode effect must leave typeset maths alone: text inside an element with the class katex is never scrambled. Add .katex to the selectors in SKIP. Everything else in the file stays unchanged.

### T30 — src/static/code-math.css (new)

Create src/static/code-math.css, the styles for coloured code and maths in replies. Use only colour variables that style.css defines for every theme: --text, --accent, --accent-hover, --danger, --think-color and --muted-text. No fixed colour values, so every theme keeps its own look.

Code, for highlight.js classes inside .code-block code:
- .hljs-keyword, .hljs-built_in, .hljs-literal, .hljs-type, .hljs-selector-tag: color var(--accent).
- .hljs-string, .hljs-regexp, .hljs-addition: color var(--danger).
- .hljs-number, .hljs-symbol, .hljs-variable, .hljs-template-variable: color var(--accent-hover).
- .hljs-comment, .hljs-quote, .hljs-deletion: color var(--think-color), italic.
- .hljs-title, .hljs-section: color var(--text), font-weight 600.
- .hljs-attr, .hljs-attribute, .hljs-meta, .hljs-params, .hljs-property: color var(--muted-text).

Maths, inside .chat-bubble:
- .katex: font-size 1.08em; color inherit.
- .katex-display: display block, max-width 100%, overflow-x auto, overflow-y hidden, margin 0.5em 0, padding 0.15em 0.

### T31 — src/static/index.html (replaces)

Edit src/static/index.html. In <head>, after the last stylesheet link, add a stylesheet link to /static/vendor/katex/katex.min.css and then one to /static/code-math.css. Before the script tag for /static/markdown.js, add four script tags in this order: /static/vendor/katex/katex.min.js, /static/vendor/highlight/highlight.min.js, /static/math.js, /static/code-colours.js. Make them plain script tags like the others: no defer, async or type. Everything else in the file stays unchanged.
