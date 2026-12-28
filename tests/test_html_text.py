"""Unit test for shared HTML-to-text helper (AC-407).

Surface gate (INV-4): imports src.services.html_text:html_to_text only.
"""

from src.services.html_text import html_to_text


def test_html_to_text_strips_scripts_styles_images_and_keeps_unicode():
    """AC-407: strips script/style/head/iframe/img and preserves headings, entities, and Unicode."""
    sample = (
        "<html><head><title>HeadSecret</title>"
        "<style>.a { color: blue; }</style></head>"
        "<body>"
        "<script>alert('BAD-SCRIPT')</script>"
        "<noscript>NoScriptSecret</noscript>"
        "<template>TemplateSecret</template>"
        "<iframe>FrameSecret</iframe>"
        "<h2>Café Summary — தமிழ் &amp; العربية</h2>"
        "<p>First paragraph.</p>"
        "<img src=\"https://remote.invalid/track.png\" alt=\"https://remote.invalid/alt.png\">"
        "<table><tr><td>Row1Col1</td><td>Row1Col2</td></tr></table>"
        "</body></html>"
    )
    out = html_to_text(sample)
    assert "Café Summary — தமிழ் & العربية" in out, f"got:\n{out}"
    assert "First paragraph." in out
    assert "Row1Col1" in out and "Row1Col2" in out
    for forbidden in (
        "HeadSecret",
        "color: blue",
        "BAD-SCRIPT",
        "NoScriptSecret",
        "TemplateSecret",
        "FrameSecret",
        "remote.invalid",
        "<script",
        "<p>",
    ):
        assert forbidden not in out, f"forbidden {forbidden!r} leaked in:\n{out}"
