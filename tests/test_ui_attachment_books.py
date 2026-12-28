"""Browser test for EPUB & MOBI picker, preview, DRM/error handling, send, and reload (AC-418).

Surface gate (INV-4 / D-58): locates DOM elements only through locked data-testids.
"""

from io import BytesIO
import zipfile

from playwright.sync_api import Page, expect


def _epub_bytes(*, drm: bool = False) -> bytes:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" '
            'media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        zf.writestr(
            "OEBPS/content.opf",
            '<?xml version="1.0"?>'
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            '<manifest><item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="c1"/></spine></package>',
        )
        zf.writestr(
            "OEBPS/c1.xhtml",
            "<html><body><script>window.bad=1;</script>"
            "<h1>Chapter One</h1><p>Key phrase Topaz-529.</p></body></html>",
        )
        if drm:
            zf.writestr("META-INF/rights.xml", b"<rights/>")
    return buf.getvalue()


VALID_EPUB = {
    "name": "story.epub",
    "mimeType": "application/epub+zip",
    "buffer": _epub_bytes(),
}
DRM_EPUB = {
    "name": "locked.epub",
    "mimeType": "application/epub+zip",
    "buffer": _epub_bytes(drm=True),
}


def test_books_picker_preview_error_send_and_reload(
    page: Page, app_url, hydrated, last_chat_request
):
    """AC-418: picker accepts .epub/.mobi, previews valid, rejects DRM, sends text, survives reload."""
    page.goto(app_url)
    hydrated()

    accept = page.get_by_test_id("attachment-input").get_attribute("accept") or ""
    exts = {part.strip() for part in accept.split(",")}
    assert ".epub" in exts and ".mobi" in exts, f"expected .epub and .mobi in accept, got: {sorted(exts)}"
    for excluded in (".doc", ".xls", ".rtf", ".ppt", ".pptx", ".msg"):
        assert excluded not in exts, f"out-of-scope extension {excluded} must not be added"

    box = page.get_by_test_id("message-input")
    box.fill("What is the key phrase?")
    page.get_by_test_id("attachment-input").set_input_files(VALID_EPUB)
    chip = page.get_by_test_id("attachment-preview")
    expect(chip).to_have_count(1)
    expect(chip).to_contain_text("story.epub")
    expect(chip.get_by_test_id("attachment-thumb")).to_have_count(0)

    page.get_by_test_id("attachment-input").set_input_files(DRM_EPUB)
    expect(page.get_by_test_id("attachment-error")).not_to_have_text("")
    expect(chip).to_have_count(1)
    expect(box).to_have_value("What is the key phrase?")

    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url
        and r.request.method == "PUT"
        and "story.epub" in (r.request.post_data or "")
        and "Hello there" in (r.request.post_data or "")
        and r.ok
    ):
        page.get_by_test_id("send-btn").click()
        expect(page.get_by_test_id("msg-assistant").first).to_contain_text("Hello there")

    sent = str(last_chat_request()["messages"])
    assert "Topaz-529" in sent and "Chapter One" in sent
    assert "window.bad" not in sent

    page.reload()
    hydrated()
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("story.epub")
