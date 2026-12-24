"""Saved attachment labels when the composer module is not loaded yet (AC-246)."""
from playwright.sync_api import Page, expect

ITEMS = [
    {"name": "prior.csv", "size": 3, "text": "a,b", "data": "YSxi"},
    {"name": "notes.txt", "size": 2, "text": "hi", "data": "aGk="},
]


def test_saved_labels_without_composer_module(page: Page, app_url):
    """AC-246."""
    message = {"role": "user", "content": "Saved question", "attachments": ITEMS}
    thread = {"id": 43, "title": "Prior", "messages": [message], "model": "alpha-model", "locked": True}
    assert page.request.put(app_url + "/api/v1/threads/43", data={"revision": 0, "thread": thread}).ok
    page.route("**/static/attachments.js", lambda route: route.abort())
    page.goto(app_url)
    labels = page.get_by_test_id("attachment-saved")
    expect(labels).to_have_count(2)
    expect(labels.nth(0)).to_have_text("prior.csv (3 bytes)")
    expect(labels.nth(1)).to_have_text("notes.txt (2 bytes)")
    first, second = labels.nth(0).bounding_box(), labels.nth(1).bounding_box()
    if abs(first["y"] - second["y"]) < first["height"] / 2:
        assert second["x"] - (first["x"] + first["width"]) >= 4
    else:
        assert second["y"] >= first["y"] + first["height"] - 1
