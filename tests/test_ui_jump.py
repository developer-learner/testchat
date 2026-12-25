"""Quick jump: find chats, themes and actions; save a chat as a file."""
import json
import time
import urllib.request

import pytest
from playwright.sync_api import Page, expect


@pytest.fixture
def three_chats(page: Page, app_url, hydrated):
    now = time.time()
    chats = [("Rivers of Peru", "the amazon", "It is <think>hmm</think>long."),
             ("Tax form", "deadline?", "In April, by the zebra crossing."),
             ("Zebra facts", "stripes?", "Black and white.")]
    threads = [{"id": i + 1, "title": t, "model": "beta-model", "messages": [
        {"role": "user", "content": q, "ts": now + i},
        {"role": "assistant", "content": a, "ts": now + i, "model": "beta-model"}]} for i, (t, q, a) in enumerate(chats)]
    with urllib.request.urlopen(f"{app_url}/api/v1/threads", timeout=5) as r:
        revision = json.loads(r.read())["revision"]
    req = urllib.request.Request(f"{app_url}/api/v1/threads", method="PUT",
                                 data=json.dumps({"revision": revision, "threads": threads}).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).close()
    page.goto(app_url)
    hydrated()


def _open(page: Page) -> None:
    page.keyboard.press("ControlOrMeta+k")
    expect(page.get_by_test_id("jump-input")).to_be_focused()


def test_finds_by_title_then_by_what_was_said(page: Page, three_chats):
    """AC-324."""
    _open(page)
    page.get_by_test_id("jump-input").fill("zebra")
    rows = page.get_by_test_id("jump-row")
    expect(rows).to_have_count(2)
    expect(rows.nth(0)).to_have_text("Zebra facts")
    expect(rows.nth(1)).to_contain_text("by the zebra crossing")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("jump-modal")).to_be_hidden()
    expect(page.get_by_test_id("current-thread-title")).to_have_text("Tax form")
    expect(page.get_by_test_id("message-input")).to_be_focused()


def test_button_escape_and_no_result(page: Page, three_chats):
    """AC-324."""
    page.get_by_test_id("jump-btn").click()
    page.get_by_test_id("jump-input").fill("nothing like this")
    expect(page.get_by_test_id("jump-row")).to_have_count(0)
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("jump-modal")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("jump-modal")).to_be_hidden()


def test_picks_a_theme_by_name(page: Page, three_chats):
    """AC-324."""
    _open(page)
    page.get_by_test_id("jump-input").fill("ember")
    page.keyboard.press("Enter")
    assert page.evaluate("document.documentElement.dataset.theme") == "ember"


def test_saves_the_chat_as_a_file(page: Page, three_chats):
    """AC-325."""
    page.get_by_test_id("thread-item").nth(2).click()
    _open(page)
    page.get_by_test_id("jump-input").fill("save this")
    with page.expect_download() as download:
        page.keyboard.press("Enter")
    assert download.value.suggested_filename == "Rivers of Peru.md"
    text = open(download.value.path(), encoding="utf-8").read()
    assert text.startswith("# Rivers of Peru\n\n## You · ")
    assert "the amazon" in text and "It is long." in text and "hmm" not in text


def test_does_not_open_over_another_dialog(page: Page, three_chats):
    """AC-324."""
    page.get_by_test_id("settings-toggle").click()
    expect(page.get_by_test_id("system-prompt-input")).to_be_visible()
    page.keyboard.press("ControlOrMeta+k")
    expect(page.get_by_test_id("jump-modal")).to_be_hidden()


def test_a_finishing_reply_leaves_the_cursor_where_it_is(page: Page, app_url, hydrated):
    """AC-326."""
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("tell me")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Stop")
    page.get_by_test_id("current-thread-title").click()
    page.keyboard.type("Half a ti")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send", timeout=10000)
    page.keyboard.type("tle")
    page.keyboard.press("Enter")
    expect(page.get_by_test_id("current-thread-title")).to_have_text("Half a title")
    # Nothing else in use: the message box is ready again.
    page.get_by_test_id("message-input").fill("and more")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Stop")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send", timeout=10000)
    expect(page.get_by_test_id("message-input")).to_be_focused()
