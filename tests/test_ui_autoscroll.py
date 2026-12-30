"""Browser regression tests for auto-scroll during streaming (AC-419).

Surface gate (INV-4 / D-58): locates DOM elements only through locked data-testids.
"""

import json

from playwright.sync_api import Page, expect


def _mock_tall_chat(page: Page) -> None:
    chunk = "\n\n".join(f"Paragraph {i}: streamed reply content for auto-scroll." for i in range(1, 50))
    sse_body = (
        f"event: token\ndata: {json.dumps({'content': chunk})}\n\n"
        f"event: token\ndata: {json.dumps({'content': '\n\n' + chunk})}\n\n"
        "event: done\ndata: {}\n\n"
    )
    page.route(
        "**/api/v1/chat",
        lambda route: route.fulfill(
            status=200,
            headers={"Content-Type": "text/event-stream"},
            body=sse_body,
        ),
    )


def test_ui_autoscroll_follows_tall_stream(page: Page, app_url, hydrated):
    """AC-419: tall streamed reply stays scrolled to bottom and exposes scrollToBottom."""
    _mock_tall_chat(page)
    page.goto(app_url)
    hydrated()

    page.get_by_test_id("message-input").fill("First tall story")
    page.get_by_test_id("send-btn").click()
    assistant = page.get_by_test_id("msg-assistant").last
    expect(assistant).to_contain_text("Paragraph 49:")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    metrics = assistant.evaluate(
        """el => {
            const c = el.parentElement;
            return {
                scrollTop: c.scrollTop,
                scrollHeight: c.scrollHeight,
                clientHeight: c.clientHeight,
                gap: c.scrollHeight - c.scrollTop - c.clientHeight,
            };
        }"""
    )
    assert metrics["scrollHeight"] > metrics["clientHeight"] + 200, f"expected scrollable container: {metrics}"
    assert metrics["gap"] <= 80, f"expected auto-scroll to stay at bottom, got {metrics}"

    has_helper = page.evaluate("() => Boolean(window.App && typeof window.App.scrollToBottom === 'function')")
    assert has_helper, "expected window.App.scrollToBottom to be exposed"


def test_ui_autoscroll_resets_follow_on_new_thread(page: Page, app_url, hydrated):
    """AC-419: manual scroll-up pauses auto-scroll; sending a new message re-engages bottom follow."""
    _mock_tall_chat(page)
    page.goto(app_url)
    hydrated()

    page.get_by_test_id("message-input").fill("First tall story")
    page.get_by_test_id("send-btn").click()
    assistant = page.get_by_test_id("msg-assistant").last
    expect(assistant).to_contain_text("Paragraph 49:")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    assistant.evaluate(
        "el => { el.parentElement.scrollTop = 0; el.parentElement.dispatchEvent(new Event('scroll')); }"
    )
    assert assistant.evaluate("el => el.parentElement.scrollTop") == 0

    page.get_by_test_id("message-input").fill("Second tall story")
    page.get_by_test_id("send-btn").click()
    assistant2 = page.get_by_test_id("msg-assistant").nth(1)
    expect(assistant2).to_contain_text("Paragraph 49:")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    gap = assistant2.evaluate(
        "el => el.parentElement.scrollHeight - el.parentElement.scrollTop - el.parentElement.clientHeight"
    )
    assert gap <= 80, f"expected auto-scroll to re-engage at bottom, got gap={gap}"
