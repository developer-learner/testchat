"""The meter for files, pasting, and larger files in the page (AC-376..AC-379)."""
import io
import json
import os

import pytest
from PIL import Image
from playwright.sync_api import Page, expect


def _text(name: str, size: int) -> dict:
    return {"name": name, "mimeType": "text/plain", "buffer": (b"word " * size)[:size]}


def _photo(side: int = 40) -> bytes:
    out = io.BytesIO()
    Image.frombytes("RGB", (side, side), os.urandom(side * side * 3)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def ready(page: Page, app_url, hydrated):
    """Open the app; alpha-model holds 100,000 tokens and beta-model 20,000."""
    page.route("**/api/v1/context-sizes", lambda r: r.fulfill(json={"sizes": {"alpha-model": 100000, "beta-model": 20000}}))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("alpha-model")
    return page


def _paste(page: Page, text: str, files: list) -> bool:
    """Paste into the message box; True when the page took it over."""
    return page.get_by_test_id("message-input").evaluate("""(el, [text, files]) => {
        const dt = new DataTransfer();
        if (text) dt.setData('text/plain', text);
        files.forEach(([name, type, bytes]) => dt.items.add(new File([new Uint8Array(bytes)], name, { type })));
        return !el.dispatchEvent(new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt }));
    }""", [text, files])


def test_meter_shows_the_share_and_follows_the_model(ready: Page):
    """AC-376."""
    meter = ready.get_by_test_id("file-room")
    expect(meter).to_be_hidden()
    ready.get_by_test_id("attachment-input").set_input_files(_text("a.log", 60000))
    expect(meter).to_have_text("Files use 24% of this chat’s room for files")
    ready.get_by_test_id("model-select").select_option("beta-model")
    expect(meter).to_contain_text("The files need 120% ")
    ready.get_by_test_id("attachment-remove").click()
    expect(meter).to_be_hidden()


def test_too_much_text_is_stopped_before_sending(ready: Page):
    """AC-377."""
    sent = []
    ready.on("request", lambda r: sent.append(r.url) if r.url.endswith("/api/v1/chat") else None)
    ready.get_by_test_id("attachment-input").set_input_files(_text("a.log", 400000))
    expect(ready.get_by_test_id("file-room")).to_contain_text("Remove one, start a new chat, or connect their folder instead")
    ready.get_by_test_id("message-input").fill("read it")
    ready.get_by_test_id("send-btn").click()
    expect(ready.get_by_test_id("attachment-error")).to_contain_text("room for files")
    expect(ready.get_by_test_id("message-input")).to_have_value("read it")
    expect(ready.get_by_test_id("attachment-preview")).to_have_count(1)
    assert not sent


def test_pasted_screenshot_is_attached(ready: Page):
    """AC-378."""
    assert _paste(ready, "", [["image.png", "image/png", list(_photo())]])
    chip = ready.get_by_test_id("attachment-preview")
    expect(chip).to_contain_text("Pasted ")
    expect(chip).to_contain_text(".png")
    expect(ready.get_by_test_id("attachment-thumb")).to_be_visible()


def test_copied_text_with_a_picture_of_it_stays_text(ready: Page):
    """AC-378."""
    assert not _paste(ready, "Q1 revenue 40", [["image.png", "image/png", list(_photo())]])
    assert not _paste(ready, "just words", [])
    expect(ready.get_by_test_id("attachment-preview")).to_have_count(0)


def test_big_picture_is_sent_shown_and_kept(ready: Page, app_url, last_chat_request, saved, hydrated):
    """AC-379."""
    ready.get_by_test_id("attachment-input").set_input_files({"name": "wall.png", "mimeType": "image/png", "buffer": _photo(700)})
    loaded = "el => el.complete ? el.naturalWidth : new Promise(done => { el.onload = () => done(el.naturalWidth); })"
    assert ready.get_by_test_id("attachment-thumb").evaluate(loaded) == 700
    ready.get_by_test_id("message-input").fill("what is on the wall")
    ready.get_by_test_id("send-btn").click()
    expect(ready.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    assert json.dumps(last_chat_request()).count("data:image/") == 1
    saved("what is on the wall", 2)
    ready.goto(app_url)
    hydrated()
    expect(ready.get_by_test_id("attachment-saved")).to_contain_text("wall.png")
    ready.get_by_test_id("message-input").fill("and now")
    ready.get_by_test_id("send-btn").click()
    expect(ready.get_by_test_id("msg-assistant")).to_have_count(2)
    assert json.dumps(last_chat_request()).count("data:image/") == 1
