"""Model selection is a per-conversation choice. The gateway can change."""

from playwright.sync_api import Page, expect

A = {
    "id": "chosen",
    "source": "router",
    "identity": "a" * 64,
    "display_name": "Qwen",
    "quant": "Q8",
    "engine": "splash",
    "runtime": "splash",
}
B = {**A, "id": "alternate", "display_name": "Other", "identity": "b" * 64}
C = {**A, "quant": "Q4", "identity": "c" * 64}


def _open(page, app_url, rows):
    page.route(
        "**/api/v1/models",
        lambda route: route.fulfill(
            json={"models": rows, "router": {"configured": True, "reachable": True}}
        ),
    )
    page.goto(app_url)
    select = page.get_by_test_id("model-select")
    expect(select).to_contain_text("Qwen")
    return select


def _refresh(page):
    page.evaluate("() => window.Catalog.refreshModels()")


def test_show_identity_and_require_choice(page: Page, app_url, hydrated):
    """AC-219."""
    select = _open(page, app_url, [A, B])
    hydrated()
    expect(select).to_contain_text("Q8")
    expect(select).to_contain_text("splash")
    expect(select).to_have_value("")
    expect(page.get_by_test_id("send-btn")).to_be_disabled()
    select.select_option("alternate")
    expect(select).to_have_value("alternate")


def test_disappears_and_returns(page: Page, app_url, hydrated):
    """AC-220."""
    rows = [A]
    select = _open(page, app_url, rows)
    hydrated()
    expect(select).to_have_value("chosen")
    rows[:] = [B]
    _refresh(page)
    expect(select).to_have_value("")
    expect(select).to_contain_text("unavailable")
    expect(page.get_by_test_id("send-btn")).to_be_disabled()
    page.reload()
    hydrated()
    expect(select).to_contain_text("Other")
    expect(select).to_have_value("")
    rows[:] = [B, A]
    _refresh(page)
    expect(select).to_have_value("chosen")


def test_same_name_new_variant_is_not_consent(page: Page, app_url, hydrated):
    """AC-221."""
    rows = [A]
    select = _open(page, app_url, rows)
    hydrated()
    expect(select).to_have_value("chosen")
    rows[:] = [C]
    page.reload()
    hydrated()
    expect(select).to_contain_text("Q4")
    expect(select).to_have_value("")
    expect(page.get_by_test_id("send-btn")).to_be_disabled()
    select.select_option("chosen")
    page.reload()
    hydrated()
    expect(select).to_have_value("chosen")


def test_switch_threads_restores_pin(page: Page, app_url, hydrated):
    """AC-222."""
    rows = [A, B]
    select = _open(page, app_url, rows)
    hydrated()
    select.select_option("chosen")
    page.get_by_test_id("new-thread-btn").click()
    expect(select).to_have_value("")
    select.select_option("alternate")
    rows[:] = [C, B]
    _refresh(page)
    expect(select).to_contain_text("Q4")
    expect(select).to_have_value("alternate")
    page.get_by_test_id("thread-item").nth(1).click()
    expect(select).to_have_value("")
    expect(select).to_contain_text("unavailable")
    page.get_by_test_id("thread-item").first.click()
    expect(select).to_have_value("alternate")


def test_send_exact_choice_and_pause_on_conflict(page: Page, app_url, hydrated):
    """AC-223."""
    rows = [A]
    calls = []

    def conflict(route):
        calls.append(route.request.post_data_json)
        rows[:] = [C]
        route.fulfill(status=409, json={"detail": "model_changed"})

    page.route("**/api/v1/chat", conflict)
    select = _open(page, app_url, rows)
    hydrated()
    expect(select).to_have_value("chosen")
    page.get_by_test_id("message-input").fill("hello")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-error").last).to_contain_text("Model unavailable")
    expect(select).to_have_value("")
    expect(page.get_by_test_id("send-btn")).to_be_disabled()
    assert len(calls) == 1 and calls[0]["model_identity"] == A["identity"]
    assert calls[0]["model"] == "chosen"
