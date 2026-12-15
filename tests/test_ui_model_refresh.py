"""Opening the model picker refreshes /api/v1/models (AC-263)."""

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


def test_opening_model_picker_refreshes_models(page: Page, app_url: str, hydrated) -> None:
    """AC-263."""
    rows = [A]
    fetches = []

    def handle_models(route):
        fetches.append(list(rows))
        route.fulfill(
            json={"models": list(rows), "router": {"configured": True, "reachable": True}}
        )

    page.route("**/api/v1/models", handle_models)
    page.goto(app_url)
    hydrated()

    select = page.get_by_test_id("model-select")
    expect(select).to_be_enabled()
    expect(select).to_have_value("chosen")
    expect(select).not_to_contain_text("Other")

    # A new model becomes ready in Vortex; opening the dropdown fetches it.
    before_click = len(fetches)
    rows[:] = [A, B]
    select.click()
    expect(select).to_contain_text("Other")
    expect(select).to_have_value("chosen")
    assert len(fetches) == before_click + 1

    # The newly discovered model is immediately selectable.
    select.select_option("alternate")
    expect(select).to_have_value("alternate")

    # Clicking again while already focused still refreshes and reflects removals.
    rows[:] = [A]
    select.click()
    expect(select).not_to_contain_text("Other")
    expect(select).to_have_value("")
    expect(select).to_contain_text("unavailable")
