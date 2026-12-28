"""Maths and coloured code inside the reply formatter (AC-398..AC-402).

MD.renderThink is called directly. KaTeX, highlight.js, math.js and
code-colours.js are added to the page here, because index.html only loads them
in a later task. Zero time.sleep.
"""
import pytest
from playwright.sync_api import Page


@pytest.fixture
def rendered(page: Page, app_url: str) -> Page:
    page.goto(app_url)
    for path in ("vendor/katex/katex.min.js", "vendor/highlight/highlight.min.js",
                 "math.js", "code-colours.js"):
        page.add_script_tag(url=f"{app_url}/static/{path}")
    return page


def test_formulas_inside_lists_tables_and_bold(rendered: Page) -> None:
    """AC-398, AC-399: a | inside a formula keeps the table whole; prices stay text."""
    sample = "- item $x^2$\n\n| a | b |\n|---|---|\n| $|x|$ | 2 |\n\n**$y_1$** costs $5 and $10"
    facts = rendered.evaluate("""(sample) => {
        const d = document.createElement('div');
        d.innerHTML = window.MD.renderThink(sample);
        return {
            inList: d.querySelectorAll('li .katex').length,
            inCell: d.querySelectorAll('td .katex').length,
            cells: d.querySelectorAll('tbody td').length,
            inBold: d.querySelectorAll('strong .katex').length,
            all: d.querySelectorAll('.katex').length,
            text: d.querySelector('p').textContent.includes('costs $5 and $10'),
        };
    }""", sample)
    assert facts == {"inList": 1, "inCell": 1, "cells": 2, "inBold": 1, "all": 3, "text": True}


def test_display_maths_over_several_lines(rendered: Page) -> None:
    """AC-398: a $$ block over several lines, with & and <, is one display formula."""
    sample = "Before\n$$\n\\begin{aligned} a &= b < c \\\\ d &= e \\end{aligned}\n$$\nAfter \\(x_1\\)"
    facts = rendered.evaluate("""(sample) => {
        const d = document.createElement('div');
        d.innerHTML = window.MD.renderThink(sample);
        return {
            display: d.querySelectorAll('.katex-display').length,
            all: d.querySelectorAll('.katex').length,
            errors: d.querySelectorAll('.katex-error').length,
            text: d.textContent.startsWith('Before') && d.textContent.includes('After'),
        };
    }""", sample)
    assert facts == {"display": 1, "all": 2, "errors": 0, "text": True}


def test_code_blocks_are_coloured_and_keep_dollar_signs(rendered: Page) -> None:
    """AC-401, AC-399: a named language is coloured, an unknown one is plain, $ stays."""
    sample = '```python\nprice = "$5"  # $x$ < 2\n```\n\n```nosuchlang\nplain $y$\n```'
    facts = rendered.evaluate("""(sample) => {
        const d = document.createElement('div');
        d.innerHTML = window.MD.renderThink(sample);
        const codes = d.querySelectorAll('.code-block code');
        return {
            blocks: d.querySelectorAll('.code-block').length,
            buttons: d.querySelectorAll('.code-block .copy-btn').length,
            first: codes[0].textContent,
            second: codes[1].textContent,
            coloured: codes[0].querySelectorAll('.hljs-string, .hljs-comment').length,
            plain: codes[1].children.length,
            maths: d.querySelectorAll('.katex').length,
        };
    }""", sample)
    assert facts == {"blocks": 2, "buttons": 2, "first": 'price = "$5"  # $x$ < 2',
                     "second": "plain $y$", "coloured": 2, "plain": 0, "maths": 0}


def test_replies_still_show_when_the_helpers_are_absent(page: Page, app_url: str) -> None:
    """AC-400: without math.js and code-colours.js the formatter works as before."""
    page.goto(app_url)
    sample = "Cost $x$ here\n```python\nx = 1 < 2\n```"
    facts = page.evaluate("""(sample) => {
        const keep = [window.MathText, window.CodeColours];
        window.MathText = undefined;
        window.CodeColours = undefined;
        const d = document.createElement('div');
        d.innerHTML = window.MD.renderThink(sample);
        [window.MathText, window.CodeColours] = keep;
        return {text: d.textContent.includes('Cost $x$ here'),
                code: d.querySelector('.code-block code').innerHTML};
    }""", sample)
    assert facts == {"text": True, "code": "x = 1 &lt; 2"}


def test_thinking_text_is_left_as_it_is(rendered: Page) -> None:
    """AC-402: the model's thinking is not formatted; the answer after it is."""
    sample = "<think>maybe $a^2$ or `b`</think>So $c^2$."
    facts = rendered.evaluate("""(sample) => {
        const d = document.createElement('div');
        d.innerHTML = window.MD.renderThink(sample);
        return {think: d.querySelector('.think-content').textContent,
                inThink: d.querySelectorAll('.think-content .katex').length,
                all: d.querySelectorAll('.katex').length};
    }""", sample)
    assert facts == {"think": "maybe $a^2$ or `b`", "inThink": 0, "all": 1}
