"""Images in the composer and conversation (Attachments M2, AC-255..AC-257).

The app under test lists every stub model in VISION_MODELS (conftest).
"""
import base64
import io

from PIL import Image
from playwright.sync_api import Page, expect


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (60, 40), "blue").save(out, "PNG")
    return out.getvalue()


PHOTO = {"name": "photo.png", "mimeType": "image/png", "buffer": _png()}
NOTE = {"name": "note.txt", "mimeType": "text/plain", "buffer": b"Kestrel-593"}


def _send(page, text, n):
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").nth(n - 1)).to_contain_text("Hello there")


def _image_urls(request: dict) -> list:
    content = request["messages"][-1]["content"]
    if not isinstance(content, list):
        return []
    return [p["image_url"]["url"] for p in content if p.get("type") == "image_url"]


def test_image_preview_and_send(page: Page, app_url, last_chat_request):
    """AC-255."""
    page.goto(app_url)
    accept = page.get_by_test_id("attachment-input").get_attribute("accept")
    assert all(ext in accept for ext in (".png", ".jpg", ".jpeg", ".webp", ".pdf"))
    page.get_by_test_id("attachment-input").set_input_files([PHOTO, NOTE])
    chips = page.get_by_test_id("attachment-preview")
    expect(chips).to_have_count(2)
    thumb = chips.nth(0).get_by_test_id("attachment-thumb")
    expect(thumb).to_be_visible()
    assert thumb.evaluate("img => img.complete && img.naturalWidth") == 60
    expect(chips.nth(1).get_by_test_id("attachment-thumb")).to_have_count(0)
    _send(page, "What colour is it?", 1)
    request = last_chat_request()
    urls = _image_urls(request)
    assert len(urls) == 1 and urls[0].startswith("data:image/png;base64,")
    text = request["messages"][-1]["content"][0]["text"]
    assert "Kestrel-593" in text and "What colour is it?" in text
    assert base64.b64encode(_png()).decode() not in str(request["messages"][:-1])


def test_image_kept_for_follow_ups(page: Page, app_url, last_chat_request, saved):
    """AC-256."""
    page.goto(app_url)
    page.get_by_test_id("attachment-input").set_input_files(PHOTO)
    expect(page.get_by_test_id("attachment-preview")).to_have_count(1)
    _send(page, "Describe it", 1)
    _send(page, "And the size?", 2)
    assert len(_image_urls(last_chat_request())) == 1
    saved("Describe it", messages=4)
    page.reload()
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("photo.png")
    _send(page, "Once more", 3)
    assert len(_image_urls(last_chat_request())) == 1


def test_images_and_documents_split(page: Page, app_url):
    """AC-257."""
    page.goto(app_url)
    result = page.evaluate("""async () => {
        const api = await import('/static/attachments.js');
        const doc = {name:'a.md', size:1, data:'QQ==', text:'A'};
        const pic = {name:'p.png', size:1, data:'QQ==', text:'', kind:'image', media_type:'image/png'};
        const scan = {name:'s.pdf', size:1, data:'QQ==', text:'', kind:'scan', media_type:'application/pdf'};
        const msgs = [{role:'user', attachments:[doc, pic]}, {role:'assistant', content:'ok'}];
        return [api.documentsFor(msgs, [scan]), api.imagesFor(msgs, [scan])];
    }""")
    assert result[0] == [{"name": "a.md", "text": "A"}]
    assert result[1] == [
        {"name": "p.png", "media_type": "image/png", "data": "QQ=="},
        {"name": "s.pdf", "media_type": "application/pdf", "data": "QQ=="},
    ]
