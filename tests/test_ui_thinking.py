"""The thinking button: what it shows, what it remembers, how it looks (AC-366 to AC-368)."""
import re

from playwright.sync_api import Page, expect

ON = re.compile(r"\bon\b")
CLEAR = "rgba(0, 0, 0, 0)"
THEMES = 10


def _send(page: Page, text: str) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()


# AC-366
def test_thinking_shows_while_it_arrives(page: Page, app_url: str, llm_stub: str) -> None:
    page.goto(app_url)
    toggle = page.get_by_test_id("think-toggle")
    _send(page, "SLOWPING")
    reply = page.get_by_test_id("msg-assistant").last
    musing = page.get_by_test_id("think-content").filter(has_text="musing")
    expect(musing).to_have_count(1)
    expect(reply).to_contain_text("thinking...")
    expect(musing).to_be_hidden()
    toggle.click()
    expect(musing).to_be_visible()
    expect(reply).to_contain_text("thinking...")
    toggle.click()
    expect(musing).to_be_hidden()
    toggle.click()
    page.request.get(f"{llm_stub}/release-slowping")
    expect(reply).to_contain_text("Hello there")
    expect(reply).not_to_contain_text("thinking...")
    expect(musing).to_be_visible()


# AC-367
def test_choice_survives_reload_and_new_chats(page: Page, app_url: str, saved) -> None:
    page.goto(app_url)
    toggle = page.get_by_test_id("think-toggle")
    pondering = page.get_by_test_id("think-content").filter(has_text="pondering deeply")
    _send(page, "first thinking message")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    toggle.click()
    expect(pondering).to_be_visible()
    saved(title="first thinking message", messages=2)
    page.reload()
    expect(pondering).to_be_visible()
    expect(toggle).to_have_class(ON)
    page.get_by_test_id("new-thread-btn").click()
    expect(page.get_by_test_id("msg-user")).to_have_count(0)
    _send(page, "second thinking message")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    expect(pondering).to_be_visible()
    toggle.click()
    expect(pondering).to_be_hidden()
    saved(title="second thinking message", messages=2)
    page.reload()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    expect(pondering).to_be_hidden()
    expect(toggle).not_to_have_class(ON)


# AC-368: the class alone is not enough, off once looked like on
def test_off_is_an_outline_and_on_is_filled_in_every_theme(page: Page, app_url: str) -> None:
    page.goto(app_url)
    toggle = page.get_by_test_id("think-toggle")
    away = page.get_by_test_id("message-input")
    seen = set()
    for _ in range(THEMES):
        seen.add(page.evaluate("document.documentElement.getAttribute('data-theme')"))
        expect(toggle).to_have_css("background-color", CLEAR)
        toggle.hover()
        expect(toggle).to_have_css("background-color", CLEAR)
        toggle.click()
        expect(toggle).not_to_have_css("background-color", CLEAR)
        away.hover()
        expect(toggle).not_to_have_css("background-color", CLEAR)
        toggle.click()
        away.hover()
        expect(toggle).to_have_css("background-color", CLEAR)
        page.get_by_test_id("theme-toggle").click()
    assert len(seen) == THEMES, f"every theme must be checked, saw {sorted(seen)}"
