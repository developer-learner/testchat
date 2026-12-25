"""Date groups, continuing in a new chat, and unsent text kept per chat."""
import json
import re
import time
import urllib.request

import pytest
from playwright.sync_api import Page, expect

DAY = 86400


def _seed(app_url: str, threads: list[dict]) -> None:
    with urllib.request.urlopen(f"{app_url}/api/v1/threads", timeout=5) as r:
        revision = json.loads(r.read())["revision"]
    req = urllib.request.Request(
        f"{app_url}/api/v1/threads", method="PUT",
        data=json.dumps({"revision": revision, "threads": threads}).encode(),
        headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=5).close()


def _thread(n: int, title: str, ts: float) -> dict:
    return {"id": n, "title": title, "messages": [
        {"role": "user", "content": f"q{n}", "ts": ts},
        {"role": "assistant", "content": f"a{n}", "ts": ts, "model": "beta-model"}], "model": "beta-model"}


@pytest.fixture
def opened(page: Page, app_url, hydrated):
    def open_with(threads: list[dict]) -> None:
        if threads:
            _seed(app_url, threads)
        page.goto(app_url)
        hydrated()
    return open_with


def _send(page: Page, text: str) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").last).to_contain_text("Hello there")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")


def _list(page: Page) -> list[str]:
    return page.evaluate("""() => Array.from(
        document.querySelectorAll('[data-testid="thread-group"], [data-testid="thread-item"]'),
        e => (e.dataset.testid === 'thread-group' ? '# ' : '') + e.textContent)""")


def test_chats_sit_under_their_dates(page: Page, opened):
    """AC-321."""
    noon = time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1))
    now = time.time()
    opened([_thread(1, "undated", 0), _thread(2, "long ago", 1577880000), _thread(3, "days ago", noon - 4 * DAY),
            _thread(4, "yesterday b", noon - DAY), _thread(5, "yesterday a", noon - DAY + 60), _thread(6, "now", now)])
    assert _list(page) == ["# Today", "now", "# Yesterday", "yesterday a", "yesterday b", "# Last 7 days", "days ago",
                           "# January 2020", "long ago", "# Older", "undated"]
    page.get_by_test_id("thread-search-input").fill("long ago")
    assert _list(page) == ["# January 2020", "long ago"]


def test_sending_in_an_old_chat_moves_it_under_today(page: Page, opened):
    """AC-321."""
    now = time.time()
    opened([_thread(1, "old one", 1577880000), _thread(2, "now", now)])
    page.get_by_test_id("thread-item").nth(1).click()
    page.get_by_test_id("model-select").select_option("beta-model")
    _send(page, "back again")
    assert _list(page) == ["# Today", "old one", "now"]


def test_continue_in_a_new_chat_copies_up_to_that_reply(page: Page, opened, saved, hydrated):
    """AC-320."""
    opened([])
    page.get_by_test_id("model-select").select_option("beta-model")
    _send(page, "first")
    _send(page, "second")
    first = page.get_by_test_id("msg-assistant").first
    first.hover()
    first.get_by_test_id("branch-btn").click()
    expect(page.get_by_test_id("msg-user")).to_have_text(["first"])
    expect(page.get_by_test_id("current-thread-title")).to_have_text("↳ first")
    assert page.get_by_test_id("model-select").input_value() == "beta-model"
    _send(page, "side question")
    saved("↳ first", messages=4, chats=2)
    page.reload()
    hydrated()
    expect(page.get_by_test_id("msg-user")).to_have_text(["first", "side question"])
    page.get_by_test_id("thread-item").nth(1).click()
    expect(page.get_by_test_id("msg-user")).to_have_text(["first", "second"])


def test_unsent_text_stays_with_its_chat(page: Page, opened, hydrated):
    """AC-322."""
    now = time.time()
    opened([_thread(1, "one", now - 10), _thread(2, "two", now)])
    box = page.get_by_test_id("message-input")
    box.fill("for two\nsecond line")
    page.get_by_test_id("thread-item").nth(1).click()
    expect(box).to_have_value("")
    expect(page.get_by_test_id("thread-item").nth(0)).to_have_class(re.compile("has-draft"))
    expect(page.get_by_test_id("thread-item").nth(1)).not_to_have_class(re.compile("has-draft"))
    box.fill("for one")
    page.get_by_test_id("thread-item").nth(0).click()
    expect(box).to_have_value("for two\nsecond line")
    page.reload()
    hydrated()
    expect(box).to_have_value("for two\nsecond line")
    page.get_by_test_id("thread-item").nth(1).click()
    expect(box).to_have_value("for one")


def test_sent_text_does_not_come_back(page: Page, opened, hydrated, saved):
    """AC-322."""
    opened([])
    page.get_by_test_id("model-select").select_option("beta-model")
    _send(page, "gone")
    saved("gone", messages=2)
    page.reload()
    hydrated()
    expect(page.get_by_test_id("message-input")).to_have_value("")


def test_deleting_a_chat_drops_its_text(page: Page, opened):
    """AC-322."""
    now = time.time()
    opened([_thread(1, "one", now - 10), _thread(2, "two", now)])
    page.get_by_test_id("message-input").fill("bye")
    row = page.get_by_test_id("thread-item").nth(0)
    row.hover()
    row.get_by_test_id("thread-delete-btn").click()
    page.get_by_test_id("delete-confirm").click()
    expect(page.get_by_test_id("message-input")).to_have_value("")
    assert page.evaluate("localStorage.getItem('testchat-drafts')") == "{}"


def test_text_typed_before_the_chats_load_is_kept(page: Page, app_url, hydrated):
    """AC-323."""
    _seed(app_url, [_thread(1, "one", time.time())])
    page.add_init_script("""const real = window.fetch; window.fetch = (u, o) =>
        u === '/api/v1/threads' && !o ? new Promise(r => setTimeout(() => r(real(u, o)), 700)) : real(u, o);""")
    page.goto(app_url)
    page.get_by_test_id("message-input").fill("early bird")
    hydrated()
    expect(page.get_by_test_id("message-input")).to_have_value("early bird")


def test_a_copied_chat_says_so_and_leads_back(page: Page, opened, hydrated, saved):
    """AC-320."""
    opened([])
    page.get_by_test_id("model-select").select_option("beta-model")
    _send(page, "first")
    expect(page.get_by_test_id("copy-line")).to_have_count(0)
    page.get_by_test_id("msg-assistant").hover()
    page.get_by_test_id("branch-btn").click()
    line = page.get_by_test_id("copy-line")
    expect(line).to_contain_text("copied up to here from \u201cfirst\u201d")
    _send(page, "side question")
    saved("\u21b3 first", messages=4, chats=2)
    page.reload()
    hydrated()
    # Still after the copied part, before what was said since.
    order = page.evaluate("""() => Array.from(document.querySelectorAll(
        '[data-testid="msg-user"], [data-testid="msg-assistant"], [data-testid="copy-line"]'), e => e.dataset.testid)""")
    assert order == ["msg-user", "msg-assistant", "copy-line", "msg-user", "msg-assistant"]
    page.get_by_test_id("msg-assistant").last.hover()
    page.get_by_test_id("branch-btn").last.click()
    expect(line).to_have_count(1)
    expect(line).to_contain_text("from \u201c\u21b3 first\u201d")
    page.get_by_test_id("copy-back").click()
    page.get_by_test_id("copy-back").click()
    expect(page.get_by_test_id("current-thread-title")).to_have_text("first")
    expect(line).to_have_count(0)
    # With the original gone there is nowhere to go back to.
    row = page.get_by_test_id("thread-item").nth(2)
    expect(row).to_have_attribute("data-active", "true")
    row.hover()
    row.get_by_test_id("thread-delete-btn").click()
    page.get_by_test_id("delete-confirm").click()
    page.get_by_test_id("thread-item").nth(1).click()
    expect(line).to_be_visible()
    expect(page.get_by_test_id("copy-back")).to_have_count(0)
