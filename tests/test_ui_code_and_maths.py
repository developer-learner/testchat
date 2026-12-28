"""Maths and coloured code in the running app (AC-398..AC-404).

Element location: testids, then facts read inside the located bubble.
Synchronization: Playwright auto-waiting via expect(). Zero time.sleep.
Every request outside the app is refused and recorded: it must all work offline.
"""
import json
import re
import urllib.request

import pytest
from playwright.sync_api import Page, expect

DONE = "event: done\ndata: {}\n\n"
REPLY = ("The area is $\\pi r^2$, not $5 or $10.\n\n"
         "$$\n\\sum_{k=1}^{n} k = \\frac{n(n+1)}{2}\n$$\n\n"
         "```python\ndef area(r):\n    return 3.14 * r ** 2  # $x$\n```")


def _token(text: str) -> str:
    return f"event: token\ndata: {json.dumps({'content': text})}\n\n"


def _send(page: Page, text: str) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")


MATHS = """b => ({
    all: b.querySelectorAll('.katex').length,
    display: b.querySelectorAll('.katex-display').length,
    coloured: b.querySelectorAll('.code-block .hljs-keyword').length > 0,
})"""


@pytest.fixture
def chat(page: Page, app_url: str, hydrated) -> dict:
    """Open the app offline; every question gets chat["text"] as its reply."""
    said: dict = {"text": REPLY, "outside": []}

    def guard(route) -> None:
        if route.request.url.startswith(app_url):
            route.continue_()
        else:
            said["outside"].append(route.request.url)
            route.abort()

    page.route("**/*", guard)
    page.route("**/api/v1/chat", lambda route: route.fulfill(
        content_type="text/event-stream", body=_token(said["text"]) + DONE))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")
    return said


def test_a_reply_shows_maths_and_coloured_code_offline(page: Page, chat: dict) -> None:
    """AC-398, AC-401, AC-402, AC-403: typeset, coloured, KaTeX fonts local, copy is the original."""
    _send(page, "area?")
    bubble = page.get_by_test_id("msg-assistant")
    expect(bubble).to_contain_text("not $5 or $10.")
    facts = bubble.evaluate("""async (b) => {
        const faces = await document.fonts.load('16px KaTeX_Main');
        const keyword = b.querySelector('.code-block .hljs-keyword');
        const code = b.querySelector('.code-block code');
        return {
            all: b.querySelectorAll('.katex').length,
            display: b.querySelectorAll('.katex-display').length,
            font: faces.length > 0,
            coloured: !!keyword && getComputedStyle(keyword).color !== getComputedStyle(code).color,
            raw: b.dataset.raw,
        };
    }""")
    assert facts == {"all": 2, "display": 1, "font": True, "coloured": True, "raw": REPLY}
    assert chat["outside"] == []


def test_saved_chats_reload_answers_and_compare_look_the_same(
    page: Page, app_url: str, chat: dict, hydrated, saved
) -> None:
    """AC-402: reload, "Ask again" and compare show the same; saved text is unchanged; search finds it."""
    _send(page, "sum?")
    bubble = page.get_by_test_id("msg-assistant")
    bubble.get_by_test_id("ask-again-btn").click()
    page.get_by_test_id("answer-menu-item").filter(has_text=re.compile(r"^alpha-model")).click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    expect(page.get_by_test_id("answer-place")).to_have_text("2 of 2")
    assert bubble.evaluate(MATHS) == {"all": 2, "display": 1, "coloured": True}

    saved("sum?", messages=2)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("thread-item").filter(has_text="sum?").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    assert page.get_by_test_id("msg-assistant").evaluate(MATHS) == {"all": 2, "display": 1, "coloured": True}

    with urllib.request.urlopen(f"{app_url}/api/v1/threads", timeout=5) as resp:
        threads = json.loads(resp.read())["threads"]
    reply = next(t for t in threads if t["title"].startswith("sum?"))["messages"][1]
    assert reply["content"] == REPLY
    assert [a["content"] for a in reply["others"]] == [REPLY]

    page.get_by_test_id("compare-btn").click()
    expect(page.get_by_test_id("compare-column")).to_have_count(2)
    assert page.get_by_test_id("compare-modal").evaluate(MATHS) == {"all": 4, "display": 2, "coloured": True}
    page.get_by_test_id("compare-close").click()

    page.get_by_test_id("thread-search-input").fill("frac")
    expect(page.get_by_test_id("thread-item").filter(has_text="sum?")).to_have_count(1)
    assert chat["outside"] == []


def test_half_arrived_formulas_and_code_show_their_text(page: Page, chat: dict) -> None:
    """AC-402: while streaming, an unfinished formula or code block shows its text without error."""
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.evaluate("""() => {
        const native = window.fetch.bind(window);
        window.fetch = (url, init) => {
            if (!String(url).endsWith('/api/v1/chat')) return native(url, init);
            return Promise.resolve(new Response(new ReadableStream({
                start(c) {
                    window.__say = (t) => c.enqueue(new TextEncoder().encode(t));
                    window.__end = () => c.close();
                }
            }), {headers: {'Content-Type': 'text/event-stream'}}));
        };
    }""")
    page.get_by_test_id("message-input").fill("stream it")
    page.get_by_test_id("send-btn").click()
    bubble = page.get_by_test_id("msg-assistant")
    page.evaluate("t => window.__say(t)", _token("Area $$\\frac{a"))
    expect(bubble).to_contain_text("Area $$\\frac{a")
    page.evaluate("t => window.__say(t)", _token("}{b}$$ then\n```python\nx = 1"))
    expect(bubble).to_contain_text("then")
    assert bubble.evaluate("""b => ({
        display: b.querySelectorAll('.katex-display').length,
        code: b.querySelector('.code-block code').textContent,
    })""") == {"display": 1, "code": "x = 1"}
    page.evaluate("t => { window.__say(t); window.__end(); }", _token("\n```\n") + DONE)
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    assert bubble.evaluate("b => b.querySelectorAll('.katex-display').length") == 1
    assert errors == []
    assert chat["outside"] == []


def test_wide_formulas_and_code_scroll_inside_the_bubble_on_a_phone(page: Page, chat: dict) -> None:
    """AC-404: at 390 pixels wide, wide maths and code scroll in their own box."""
    page.set_viewport_size({"width": 390, "height": 760})
    before = page.evaluate("() => document.documentElement.scrollWidth")
    chat["text"] = ("$$" + " + ".join(f"x_{{{i}}}" for i in range(60)) + "$$\n\n```python\ny = "
                    + " + ".join(f"value_{i}" for i in range(40)) + "\n```")
    _send(page, "wide")
    bubble = page.get_by_test_id("msg-assistant")
    expect(bubble).to_have_count(1)
    facts = bubble.evaluate("""(b, before) => {
        const maths = b.querySelector('.katex-display');
        const pre = b.querySelector('.code-block pre');
        return {
            mathsScrolls: ['auto', 'scroll'].includes(getComputedStyle(maths).overflowX)
                && maths.scrollWidth > maths.clientWidth,
            codeScrolls: ['auto', 'scroll'].includes(getComputedStyle(pre).overflowX)
                && pre.scrollWidth > pre.clientWidth,
            bubbleFits: b.scrollWidth <= b.clientWidth + 1,
            noWider: document.documentElement.scrollWidth <= before,
        };
    }""", before)
    assert facts == {"mathsScrolls": True, "codeScrolls": True, "bubbleFits": True, "noWider": True}
