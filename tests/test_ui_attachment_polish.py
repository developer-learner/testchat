"""Attachment labels and errors in the running app (AC-243, AC-244, AC-245)."""
from playwright.sync_api import Page, expect

FIRST = {"name": "orchard.txt", "mimeType": "text/plain", "buffer": b"Kestrel-593"}
SECOND = {"name": "meadow.txt", "mimeType": "text/plain", "buffer": b"Wren-118"}


def _send(page, text, n=1):
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").nth(n - 1)).to_contain_text("Hello there")


def test_label_same_before_and_after_reload(page: Page, app_url):
    """AC-243."""
    page.goto(app_url)
    page.get_by_test_id("attachment-input").set_input_files(FIRST)
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("orchard.txt")
    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT"
        and "Kestrel-593" in (r.request.post_data or "") and "Hello there" in (r.request.post_data or "") and r.ok
    ):
        _send(page, "read it")
    live = page.get_by_test_id("attachment-saved").inner_text()
    assert "orchard.txt" in live
    page.reload()
    expect(page.get_by_test_id("attachment-saved")).to_have_text(live)


def test_labels_are_visually_separate(page: Page, app_url):
    """AC-244."""
    page.goto(app_url)
    page.get_by_test_id("attachment-input").set_input_files([FIRST, SECOND])
    expect(page.get_by_test_id("attachment-preview")).to_have_count(2)
    _send(page, "read both")
    labels = page.get_by_test_id("attachment-saved")
    expect(labels).to_have_count(2)
    first, second = labels.nth(0).bounding_box(), labels.nth(1).bounding_box()
    same_line = abs(first["y"] - second["y"]) < first["height"] / 2
    if same_line:
        assert second["x"] - (first["x"] + first["width"]) >= 4
    else:
        assert second["y"] >= first["y"] + first["height"] - 1


def test_send_clears_attachment_error(page: Page, app_url):
    """AC-245."""
    page.goto(app_url)
    page.get_by_test_id("attachment-input").set_input_files(dict(FIRST, name="tool.exe"))
    expect(page.get_by_test_id("attachment-error")).to_contain_text("Unsupported")
    _send(page, "plain question")
    expect(page.get_by_test_id("attachment-error")).to_have_text("")
