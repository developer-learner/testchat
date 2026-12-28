"""Convert HTML to plain text using only Python stdlib."""

from __future__ import annotations

import re
from html.parser import HTMLParser

_IGNORED_TAGS: frozenset[str] = frozenset(
    {"script", "style", "noscript", "head", "template", "iframe"}
)

_BLOCK_BREAK_TAGS: frozenset[str] = frozenset(
    {
        "p",
        "div",
        "br",
        "li",
        "tr",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "blockquote",
        "hr",
        "pre",
    }
)

_CELL_TAGS: frozenset[str] = frozenset({"td", "th"})

_VOID_BLOCK_TAGS: frozenset[str] = frozenset({"br", "hr"})


class _HtmlTextExtractor(HTMLParser):
    """Subclass of HTMLParser that extracts visible plain text from HTML."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._parts: list[str] = []
        self._ignored_depth: int = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _IGNORED_TAGS:
            self._ignored_depth += 1
            return
        if self._ignored_depth > 0:
            return
        if tag == "img":
            return
        if tag in _BLOCK_BREAK_TAGS:
            self._parts.append("\n")
        elif tag in _CELL_TAGS:
            self._parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORED_TAGS:
            self._ignored_depth = max(0, self._ignored_depth - 1)
            return
        if self._ignored_depth > 0:
            return
        if tag == "img":
            return
        if tag in _BLOCK_BREAK_TAGS and tag not in _VOID_BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignored_depth > 0:
            return
        self._parts.append(data)


def html_to_text(html: str) -> str:
    """Convert an HTML string to plain text.

    Strips script/style/noscript/head/template/iframe content, ignores img
    tags entirely, emits newlines for block-level elements and spaces for
    table cells, normalises line endings, collapses excessive blank lines,
    and strips leading/trailing whitespace.  All Unicode text is preserved.
    """
    extractor = _HtmlTextExtractor()
    extractor.feed(html)
    raw = "".join(extractor._parts)

    # Normalise CRLF and lone CR to LF.
    text = raw.replace("\r\n", "\n").replace("\r", "\n")

    # Collapse runs of three or more newlines down to two.
    text = re.sub(r"\n{3,}", "\n\n", text)

    # Strip leading and trailing whitespace.
    return text.strip()