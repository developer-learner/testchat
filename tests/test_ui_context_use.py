"""The context readout in the status line (AC-299..AC-301, AC-306..AC-308), and long chats (AC-329).

Chat replies are routed, so each test chooses the counts the browser is sent.
The long-chat test uses the real server, because the server sets the limit.
"""
import json
import re
import urllib.request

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


@pytest.fixture
def sized(page: Page):
    """beta-model has a known limit, alpha-model has none. Use before ask."""
    page.route("**/api/v1/context-sizes", lambda r: r.fulfill(json={"sizes": {"beta-model": 131072}}))


def test_new_chat_starts_at_zero(page: Page, sized, ask):
    """AC-306: the limit is the picked model's, and a reply brings the real count."""
    page.set_viewport_size({"width": 1400, "height": 800})
    _shows(page, "Context 0/131K (0%)")
    page.get_by_test_id("model-select").select_option("alpha-model")
    _shows(page, "")
    page.get_by_test_id("model-select").select_option("beta-model")
    _shows(page, "Context 0/131K (0%)")
    ask(12000, 131072)
    _shows(page, "Context 12K/131K (9%)")
    page.set_viewport_size({"width": 820, "height": 800})
    page.get_by_test_id("new-thread-btn").click()
    page.get_by_test_id("model-select").select_option("beta-model")
    _shows(page, "Context 0%")


def test_uncounted_chat_shows_only_the_limit(page: Page, sized, ask, hydrated):
    """AC-307: a chat saved without a count is never shown as empty."""
    page.set_viewport_size({"width": 1400, "height": 800})
    ask(None)
    _shows(page, "Context –/131K")
    expect(page.get_by_test_id("context-use")).to_have_attribute("title", re.compile("Not counted yet"))
    page.reload()
    hydrated()
    _shows(page, "Context –/131K")
    page.set_viewport_size({"width": 820, "height": 800})
    _shows(page, "Context –")
    page.set_viewport_size({"width": 1400, "height": 800})
    ask(12000, 131072)
    _shows(page, "Context 12K/131K (9%)")


def test_failed_first_reply_is_not_shown_as_empty(page: Page, sized, ask):
    """AC-307."""
    page.set_viewport_size({"width": 1400, "height": 800})
    _shows(page, "Context 0/131K (0%)")
    page.route("**/api/v1/chat", lambda r: r.fulfill(
        content_type="text/event-stream", body='event: error\ndata: {"message": "No answer."}\n\n'))
    page.get_by_test_id("message-input").fill("What is the rent?")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_text("No answer.")
    _shows(page, "Context –/131K")


def test_picker_does_not_wait_for_the_sizes(page: Page, app_url, hydrated):
    """AC-308: with the sizes never answered the models are listed and usable."""
    page.route("**/api/v1/context-sizes", lambda r: None)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")
    expect(page.get_by_test_id("send-btn")).to_be_enabled()
    _shows(page, "")


@pytest.mark.parametrize("stored, sent, first", [
    (100, 100, "m0"),    # everything fits
    (102, 100, "m2"),    # the oldest question and answer are left out
    (101, 99, "m2"),     # the last question has no answer: still start with a question
])
def test_long_chat_goes_on_with_its_latest_messages(page: Page, app_url, hydrated, stored, sent, first):
    """AC-329."""
    page.set_viewport_size({"width": 1400, "height": 800})
    messages = [{"role": "assistant" if i % 2 else "user", "content": f"m{i}", "ts": 1} for i in range(stored)]
    with urllib.request.urlopen(f"{app_url}/api/v1/threads", timeout=5) as r:
        revision = json.loads(r.read())["revision"]
    chat = {"id": 1, "title": "long", "messages": messages, "model": "beta-model"}
    urllib.request.urlopen(urllib.request.Request(
        f"{app_url}/api/v1/threads", method="PUT", data=json.dumps({"revision": revision, "threads": [chat]}).encode(),
        headers={"Content-Type": "application/json"}), timeout=5).close()
    page.goto(app_url)
    hydrated()
    readout = page.get_by_test_id("context-use")
    note = re.compile("last 100 messages")
    (expect(readout).to_have_text if stored > 100 else expect(readout).not_to_have_text)(note)
    page.get_by_test_id("message-input").fill("one more")
    with page.expect_response("**/api/v1/chat") as answer:
        page.get_by_test_id("send-btn").click()
    assert answer.value.status == 200
    history = answer.value.request.post_data_json["history"]
    assert [m["content"] for m in history] == [f"m{i}" for i in range(stored - sent, stored)]
    assert (history[0]["role"], history[0]["content"]) == ("user", first)
    expect(page.get_by_test_id("msg-assistant").last).to_contain_text("Hello there")
    expect(page.get_by_test_id("msg-user")).to_have_count((stored + 1) // 2 + 1)
    expect(readout).to_have_text(note)
    expect(readout).to_have_attribute("title", re.compile("only its 100 most recent messages"))
