"""Pending attachment chips are readable and removable by sight (AC-247)."""
from playwright.sync_api import Page, expect

FIRST = {"name": "orchard.txt", "mimeType": "text/plain", "buffer": b"Kestrel-593"}
SECOND = {"name": "meadow.txt", "mimeType": "text/plain", "buffer": b"Wren-118"}


def test_preview_chips_and_remove_are_visible(page: Page, app_url):
    """AC-247."""
    page.goto(app_url)
    page.get_by_test_id("attachment-input").set_input_files([FIRST, SECOND])
    chips = page.get_by_test_id("attachment-preview")
    expect(chips).to_have_count(2)
    for i in range(2):
        remove = chips.nth(i).get_by_test_id("attachment-remove")
        box = remove.bounding_box()
        assert box["width"] >= 12 and box["height"] >= 12
        assert remove.inner_text().strip()
    first, second = chips.nth(0).bounding_box(), chips.nth(1).bounding_box()
    if abs(first["y"] - second["y"]) < first["height"] / 2:
        assert second["x"] - (first["x"] + first["width"]) >= 4
    else:
        assert second["y"] >= first["y"] + first["height"] - 1
