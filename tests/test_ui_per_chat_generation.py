"""Per-chat generation state, cancellation, and token speed (AC-425..AC-429)."""
import re

from playwright.sync_api import Page, expect


def _open(page: Page, app_url: str, hydrated) -> None:
    page.goto(app_url)
    hydrated()


def test_switch_away_shows_send_and_allows_independent_send(page: Page, app_url, hydrated):
    """AC-425."""
    _open(page, app_url, hydrated)
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("alpha slow")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Stop")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick1")

    # Switch to a new chat while chat 1 is still generating.
    page.get_by_test_id("new-thread-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    expect(page.get_by_test_id("send-btn")).to_be_enabled()
    expect(page.get_by_test_id("status-strip")).not_to_contain_text("tok/s")

    # Send independently in chat 2 using a fast model.
    page.get_by_test_id("model-select").select_option("beta-model")
    page.get_by_test_id("message-input").fill("beta fast")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    # Switching back to chat 1 shows Stop and its live stream (or completed ticks).
    page.get_by_test_id("thread-item").nth(1).click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send", timeout=10000)
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick19")


def test_stop_cancels_only_active_chat_generation(page: Page, app_url, hydrated):
    """AC-426."""
    _open(page, app_url, hydrated)
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("first stream")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick1")

    page.get_by_test_id("new-thread-btn").click()
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("second stream")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick1")
    expect(page.get_by_test_id("send-btn")).to_have_text("Stop")

    # Stop only the active chat (second stream).
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    stopped_text = page.get_by_test_id("msg-assistant").inner_text()
    assert "tick19" not in stopped_text

    # First stream must continue undisturbed and finish all ticks.
    page.get_by_test_id("thread-item").nth(1).click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick19", timeout=10000)
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")


def test_token_speed_is_isolated_per_chat(page: Page, app_url, hydrated):
    """AC-427."""
    _open(page, app_url, hydrated)
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("speed check")
    page.get_by_test_id("send-btn").click()
    strip = page.get_by_test_id("status-strip")
    expect(strip).to_contain_text(re.compile(r"\b\d+ tok/s\b"), timeout=5000)

    # New idle chat shows blank token speed even while chat 1 ticks and finishes.
    page.get_by_test_id("new-thread-btn").click()
    expect(strip).not_to_contain_text("tok/s")
    page.wait_for_function("() => Object.keys(window.TC.streams || {}).length === 0", timeout=10000)
    expect(strip).not_to_contain_text("tok/s")

    # Switching back to chat 1 shows its recorded average speed.
    page.get_by_test_id("thread-item").nth(1).click()
    expect(strip).to_contain_text(re.compile(r"\bavg \d+\.\d+ tok/s\b"))

    # Switching back to chat 2 keeps it blank.
    page.get_by_test_id("thread-item").nth(0).click()
    expect(strip).not_to_contain_text("tok/s")


def test_simultaneous_generation_completes_independently(page: Page, app_url, hydrated, saved):
    """AC-428."""
    _open(page, app_url, hydrated)
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("concurrent one")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick1")

    page.get_by_test_id("new-thread-btn").click()
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("concurrent two")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick1")

    # Wait for both concurrent streams to finish.
    page.wait_for_function("() => Object.keys(window.TC.streams || {}).length === 0", timeout=12000)
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    expect(page.get_by_test_id("msg-user")).to_have_count(1)
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick19")

    # Verify chat 1 completed cleanly with its own reply and survived persistence.
    page.get_by_test_id("thread-item").nth(1).click()
    expect(page.get_by_test_id("msg-user")).to_have_count(1)
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick19")
    saved("concurrent one", 2, 2)
    saved("concurrent two", 2, 2)


def test_per_chat_guards_and_delete_isolation(page: Page, app_url, hydrated):
    """AC-429."""
    _open(page, app_url, hydrated)
    page.get_by_test_id("model-select").select_option("beta-model")
    page.get_by_test_id("message-input").fill("idle chat question")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    # Start a slow stream in a second chat.
    page.get_by_test_id("new-thread-btn").click()
    page.get_by_test_id("model-select").select_option("slow-model")
    page.get_by_test_id("message-input").fill("busy chat question")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick1")

    # Switch to idle chat 1: Ask again and Edit must work despite chat 2 generating.
    page.get_by_test_id("thread-item").nth(1).click()
    page.get_by_test_id("msg-assistant").hover()
    page.get_by_test_id("ask-again-btn").click()
    expect(page.get_by_test_id("answer-menu")).to_be_visible()
    page.keyboard.press("Escape")

    page.get_by_test_id("msg-user").hover()
    page.get_by_test_id("msg-edit-btn").click()
    expect(page.get_by_test_id("msg-edit-input")).to_be_visible()
    page.keyboard.press("Escape")

    # Switch back to busy chat 2: Edit must remain guarded while chat 2 streams.
    page.get_by_test_id("thread-item").nth(0).click()
    page.get_by_test_id("msg-user").hover()
    page.get_by_test_id("msg-edit-btn").click()
    expect(page.get_by_test_id("msg-edit-input")).to_have_count(0)

    # Deleting busy chat 2 aborts its stream and returns cleanly to chat 1.
    page.get_by_test_id("thread-item").nth(0).hover()
    page.get_by_test_id("thread-item").nth(0).get_by_test_id("thread-delete-btn").click()
    page.get_by_test_id("delete-confirm").click()
    expect(page.get_by_test_id("thread-item")).to_have_count(1)
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    page.wait_for_function("() => Object.keys(window.TC.streams || {}).length === 0", timeout=5000)
