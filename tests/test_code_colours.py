"""Code colouring (AC-401): window.CodeColours on its own.

The page is the app's own. highlight.js and code-colours.js are added to it
here, because index.html only loads them in a later task. Zero time.sleep.
"""
import pytest
from playwright.sync_api import Page


@pytest.fixture
def code(page: Page, app_url: str) -> Page:
    page.goto(app_url)
    page.add_script_tag(url=f"{app_url}/static/vendor/highlight/highlight.min.js")
    page.add_script_tag(url=f"{app_url}/static/code-colours.js")
    return page


def test_known_languages_are_coloured(code: Page) -> None:
    """AC-401: a known language or alias is coloured, and the text is escaped once."""
    got = code.evaluate(r"""() => [
        window.CodeColours.paint('def f(x):\n    return x &lt; 1 and &quot;a&quot;', 'python'),
        window.CodeColours.paint('def f(x):\n    return x &lt; 1 and &quot;a&quot;', 'Py extra words'),
    ]""")
    assert got[0] == got[1]
    assert '<span class="hljs-keyword">def</span>' in got[0]
    assert "&lt;" in got[0] and "&amp;lt;" not in got[0]
    assert '<span class="hljs-string">&quot;a&quot;</span>' in got[0]


def test_unknown_or_odd_language_names_leave_code_plain(code: Page) -> None:
    """AC-401, AC-400: unknown, empty or hostile names, or no highlight.js: plain code."""
    plain = "a &lt; b &amp;&amp; c"
    got = code.evaluate("""p => [
        window.CodeColours.paint(p, 'nosuchlang'),
        window.CodeColours.paint(p, '&quot; onmouseover=&quot;alert(1)'),
        window.CodeColours.paint(p, ''),
        (() => {
            const h = window.hljs;
            window.hljs = undefined;
            try { return window.CodeColours.paint(p, 'python'); } finally { window.hljs = h; }
        })(),
    ]""", plain)
    assert got == [plain] * 4
