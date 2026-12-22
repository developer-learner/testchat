"""The context readout in the status line (AC-299..AC-301).

Chat replies are routed, so each test chooses the counts the browser is sent.
"""
import json
import re

import pytest
from playwright.sync_api import Page, expect


@pytest.fixture
def ask(page: Page, app_url, hydrated):
    """Open the app; ask(used, max) sends a question whose reply reports them."""
    page.route("**/api/v1/status", lambda r: r.fulfill(
        json={"ram_used_gb": 64.0, "ram_total_gb": 128.0, "web_configured": False}))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")

    def send(used: int | None, limit: int | None = None) -> None:
        room = json.dumps({"used": used, "max": limit})
        usage = "" if used is None else f"event: usage\ndata: {room}\n\n"
        page.unroute("**/api/v1/chat")
        page.route("**/api/v1/chat", lambda r: r.fulfill(
            content_type="text/event-stream",
            body='event: token\ndata: {"content": "It is 1840."}\n\n' + usage + "event: done\ndata: {}\n\n"))
        n = page.get_by_test_id("msg-assistant").count()
        page.get_by_test_id("message-input").fill("What is the rent?")
        with page.expect_response(
            lambda r: "/api/v1/threads" in r.url and r.request.method == "PUT"
            and (r.request.post_data or "").count("It is 1840.") == n + 1 and r.ok
        ):
            page.get_by_test_id("send-btn").click()
            expect(page.get_by_test_id("msg-assistant")).to_have_count(n + 1)

    return send


def _shows(page: Page, text: str) -> None:
    expect(page.get_by_test_id("context-use")).to_have_text(text, use_inner_text=True)


def test_shows_used_size_and_share_after_ram(page: Page, ask):
    """AC-299."""
    page.set_viewport_size({"width": 1400, "height": 800})
    _shows(page, "")
    ask(12000, 131072)
    _shows(page, "Context 12K/131K (9%)")
    readout = page.get_by_test_id("context-use")
    expect(readout).to_have_attribute("title", re.compile(r"12,000 of 131,072"))
    assert "RAM" in readout.evaluate("el => el.previousElementSibling.textContent")
    ask(49, 131072)
    _shows(page, "Context 49/131K (<1%)")


def test_narrow_window_shows_only_the_share(page: Page, ask):
    """AC-299."""
    page.set_viewport_size({"width": 820, "height": 800})
    ask(12000, 131072)
    _shows(page, "Context 9%")


def test_unknown_size_shows_only_the_count(page: Page, ask):
    """AC-299."""
    ask(3067)
    _shows(page, "Context 3.1K")


def test_colour_warns_as_the_context_fills(page: Page, ask):
    """AC-300: just below and at each limit."""
    colours = []
    for used in (799, 800, 949, 950):
        ask(used, 1000)
        expect(page.get_by_test_id("context-use")).to_have_attribute("title", re.compile(f"^{used} of 1,000"))
        colours.append(page.get_by_test_id("context-use").evaluate("el => getComputedStyle(el).color"))
    normal, amber, still_amber, red = colours
    assert amber == still_amber
    assert len({normal, amber, red}) == 3


def test_count_belongs_to_the_chat_and_survives_reload(page: Page, ask, hydrated):
    """AC-301: a reply without counts leaves the earlier ones in place."""
    page.set_viewport_size({"width": 1400, "height": 800})
    ask(12000, 131072)
    ask(None)
    _shows(page, "Context 12K/131K (9%)")
    page.reload()
    hydrated()
    _shows(page, "Context 12K/131K (9%)")
    page.get_by_test_id("new-thread-btn").click()
    _shows(page, "")
    page.get_by_test_id("thread-item").last.click()
    _shows(page, "Context 12K/131K (9%)")
