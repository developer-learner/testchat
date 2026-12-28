"""Browser test for .eml picker, preview, error, send, and reload (AC-411).

Surface gate (INV-4 / D-58): locates DOM elements only through locked data-testids.
"""

from email.message import EmailMessage

from playwright.sync_api import Page, expect


def _eml_bytes() -> bytes:
    msg = EmailMessage()
    msg["From"] = "Claire <claire@example.org>"
    msg["To"] = "You <you@example.org>"
    msg["Date"] = "Mon, 28 Dec 2026 11:00:00 +0530"
    msg["Subject"] = "Travel confirmation"
    msg.set_content(
        "<html><body><script>window.bad=1;</script>"
        "<p>Booking code Indigo-731 confirmed.</p></body></html>",
        subtype="html",
    )
    msg.add_attachment(
        b"SECRET-TICKET-BYTES",
        maintype="application",
        subtype="pdf",
        filename="boarding-pass.pdf",
    )
    return msg.as_bytes()


VALID_EML = {
    "name": "travel.eml",
    "mimeType": "message/rfc822",
    "buffer": _eml_bytes(),
}
BAD_EML = {
    "name": "broken.eml",
    "mimeType": "message/rfc822",
    "buffer": b"\x00\x01corrupt",
}


def test_eml_picker_preview_error_send_and_reload(
    page: Page, app_url, hydrated, last_chat_request
):
    """AC-411: picker accepts .eml, previews valid, rejects damaged, sends text, survives reload."""
    page.goto(app_url)
    hydrated()

    accept = page.get_by_test_id("attachment-input").get_attribute("accept") or ""
    exts = {part.strip() for part in accept.split(",")}
    assert ".eml" in exts, f"expected .eml in accept list, got: {sorted(exts)}"
    for later in (".epub", ".mobi", ".rtf", ".doc", ".xls"):
        assert later not in exts, f"out-of-scope extension {later} must not be added yet"

    box = page.get_by_test_id("message-input")
    box.fill("What is my booking code?")
    page.get_by_test_id("attachment-input").set_input_files(VALID_EML)
    chip = page.get_by_test_id("attachment-preview")
    expect(chip).to_have_count(1)
    expect(chip).to_contain_text("travel.eml")
    expect(chip.get_by_test_id("attachment-thumb")).to_have_count(0)

    page.get_by_test_id("attachment-input").set_input_files(BAD_EML)
    expect(page.get_by_test_id("attachment-error")).not_to_have_text("")
    expect(chip).to_have_count(1)
    expect(box).to_have_value("What is my booking code?")

    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url
        and r.request.method == "PUT"
        and "travel.eml" in (r.request.post_data or "")
        and "Hello there" in (r.request.post_data or "")
        and r.ok
    ):
        page.get_by_test_id("send-btn").click()
        expect(page.get_by_test_id("msg-assistant").first).to_contain_text("Hello there")

    sent = str(last_chat_request()["messages"])
    assert "Indigo-731" in sent
    assert "Travel confirmation" in sent
    assert "boarding-pass.pdf" in sent
    assert "window.bad" not in sent
    assert "SECRET-TICKET-BYTES" not in sent

    page.reload()
    hydrated()
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("travel.eml")
