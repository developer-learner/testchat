"""The Matrix theme's decode effect leaves typeset maths alone (AC-404). Zero time.sleep."""
from playwright.sync_api import Page


def test_matrix_text_effect_leaves_formulas_alone(page: Page, app_url: str, hydrated) -> None:
    """AC-404: streaming text outside a formula scrambles; text inside .katex never does."""
    page.goto(app_url)
    hydrated()
    facts = page.evaluate("""() => new Promise((done) => {
        const root = document.documentElement;
        root.setAttribute('data-theme', 'matrix');
        root.setAttribute('data-rain-text', 'bright');
        const bubble = document.createElement('div');
        bubble.className = 'chat-bubble reply';
        bubble.innerHTML = '<div class="md"><p>plain words <span class="katex">'
            + '<span class="katex-html">xyz</span></span></p></div><span class="stream-cursor"></span>';
        document.getElementById('chat-container').appendChild(bubble);
        setTimeout(() => done({
            outside: bubble.querySelectorAll('.decode-glyph').length > 0,
            inside: bubble.querySelectorAll('.katex .decode-glyph, .katex .decode-done').length,
            formula: bubble.querySelector('.katex').textContent,
        }), 0);
    })""")
    assert facts == {"outside": True, "inside": 0, "formula": "xyz"}
