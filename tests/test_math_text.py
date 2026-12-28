"""Maths in replies (AC-398, AC-399, AC-400, AC-405): window.MathText on its own.

The page is the app's own. KaTeX and math.js are added to it here, because
index.html only loads them in a later task. Zero time.sleep.
"""
import pytest
from playwright.sync_api import Page


@pytest.fixture
def maths(page: Page, app_url: str) -> Page:
    page.goto(app_url)
    page.add_script_tag(url=f"{app_url}/static/vendor/katex/katex.min.js")
    page.add_script_tag(url=f"{app_url}/static/math.js")
    return page


def test_prices_and_code_keep_their_dollar_signs(maths: Page) -> None:
    """AC-399: amounts, spaced or escaped dollars and code are not formulas."""
    text = ("It costs $5 and $10, or $ 3 $ each.\nUse `$x$` here.\n"
            "```\nprint('$y$')\n```\nAnd \\$z\\$ too.")
    got = maths.evaluate("t => window.MathText.protect(t)", text)
    assert got == {"text": text, "formulas": []}


def test_a_price_before_a_formula_on_the_same_line_keeps_both(maths: Page) -> None:
    """AC-405: a price earlier on the line never swallows a formula that follows it."""
    sample = (
        "A $5 small pizza covers $\\pi r^2$ of surface, while a $10 large costs $10-$20.\n"
        "A $5+$10=$15 bundle gives $x^2$ and $$y^2$$."
    )
    got = maths.evaluate("""(sample) => {
        const m = window.MathText.protect(sample);
        const d = document.createElement('div');
        d.innerHTML = window.MathText.render(m.text, m.formulas);
        return {
            formulas: m.formulas,
            katex: d.querySelectorAll('.katex').length,
            display: d.querySelectorAll('.katex-display').length,
            keepsPrices: d.textContent.includes('A $5 small pizza')
                && d.textContent.includes('$10 large costs $10-$20.')
                && d.textContent.includes('$5+$10=$15 bundle'),
        };
    }""", sample)
    assert got["formulas"] == [
        {"tex": "\\pi r^2", "display": False, "source": "$\\pi r^2$"},
        {"tex": "x^2", "display": False, "source": "$x^2$"},
        {"tex": "y^2", "display": True, "source": "$$y^2$$"},
    ]
    assert got["katex"] == 3
    assert got["display"] == 1
    assert got["keepsPrices"] is True


def test_each_kind_of_formula_is_taken_out_in_order(maths: Page) -> None:
    """AC-398: all four delimiters, also over several lines, become placeholders."""
    text = "a \\(x+1\\) b \\[y\\] c $z$ d $$w$$\n$$\nq \\\\\nr\n$$\n\\(\ns\n\\)"
    got = maths.evaluate("t => window.MathText.protect(t)", text)
    assert got["text"] == "a \x020\x03 b \x021\x03 c \x022\x03 d \x023\x03\n\x024\x03\n\x025\x03"
    assert got["formulas"] == [
        {"tex": "x+1", "display": False, "source": "\\(x+1\\)"},
        {"tex": "y", "display": True, "source": "\\[y\\]"},
        {"tex": "z", "display": False, "source": "$z$"},
        {"tex": "w", "display": True, "source": "$$w$$"},
        {"tex": "\nq \\\\\nr\n", "display": True, "source": "$$\nq \\\\\nr\n$$"},
        {"tex": "\ns\n", "display": False, "source": "\\(\ns\n\\)"},
    ]


def test_katex_gets_the_raw_formula_once(maths: Page) -> None:
    """AC-398, AC-402: _ * < & reach KaTeX unchanged; a formula is typeset once."""
    sample = "see $a_1 * b < c \\& d$ and $$a_1 * b < c \\& d$$"
    got = maths.evaluate("""(sample) => {
        const calls = [];
        const real = window.katex.renderToString;
        window.katex.renderToString = (tex, options) => {
            calls.push([tex, options.displayMode]);
            return real(tex, options);
        };
        const m = window.MathText.protect(sample);
        const once = window.MathText.render('<p>' + m.text + '</p>', m.formulas);
        const twice = window.MathText.render('<p>' + m.text + '</p>', m.formulas);
        window.katex.renderToString = real;
        return {calls, once, same: once === twice};
    }""", sample)
    assert got["calls"] == [["a_1 * b < c \\& d", False], ["a_1 * b < c \\& d", True]]
    assert got["same"] is True
    once = got["once"]
    assert once.startswith("<p>see ") and once.endswith("</p>")
    assert 'class="katex"' in once and 'class="katex-display"' in once
    assert "\x02" not in once and "\x03" not in once


def test_a_broken_formula_shows_what_was_written(maths: Page) -> None:
    """AC-400: a formula KaTeX refuses, or any formula without KaTeX, shows its source."""
    broken_input = "x $\\frac{<b>}{$ y"
    got = maths.evaluate("""(brokenInput) => {
        const m = window.MathText.protect(brokenInput);
        const broken = window.MathText.render(m.text, m.formulas);
        const katex = window.katex;
        window.katex = undefined;
        const n = window.MathText.protect('$q^2$');
        const missing = window.MathText.render(n.text, n.formulas);
        window.katex = katex;
        return {broken, missing};
    }""", broken_input)
    assert got == {"broken": "x $\\frac{&lt;b&gt;}{$ y", "missing": "$q^2$"}


def test_a_formula_cannot_add_links_or_page_code(maths: Page) -> None:
    """AC-400: links, ids and tags written in a formula never become page elements."""
    hostile = (
        "$\\href{javascript:alert(1)}{x}$ $\\url{https://e.com}$ "
        "\\(\\htmlId{a}{b}\\) $<img src=x onerror=alert(1)>$"
    )
    bad = maths.evaluate("""(hostile) => {
        const m = window.MathText.protect(hostile);
        const d = document.createElement('div');
        d.innerHTML = window.MathText.render(m.text, m.formulas);
        return d.querySelectorAll('a, img, script, [id="a"], [onerror]').length;
    }""", hostile)
    assert bad == 0
