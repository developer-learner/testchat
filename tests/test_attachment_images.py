"""Images and scanned PDFs as attachments (Attachments M2, AC-248..AC-254).

Surface gate (INV-4): src.main:app and src.services.attachments:extract_file
only. Images are generated in memory with Pillow; the LLM and Tavily stubs
share one pytest HTTPServer, as in test_attachment_integration.py.
"""
import base64
import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pytest_httpserver import HTTPServer

from src.main import app

CLIENT = TestClient(app)


def _image(fmt: str = "PNG", size=(320, 200), colour="red") -> bytes:
    image = Image.new("RGB", size, "white")
    ImageDraw.Draw(image).rectangle((10, 10, size[0] // 2, size[1] // 2), fill=colour)
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def _scan(pages: int = 2) -> bytes:
    sheets = [Image.open(io.BytesIO(_image(size=(400, 300)))).convert("RGB") for _ in range(pages)]
    out = io.BytesIO()
    sheets[0].save(out, "PDF", save_all=True, append_images=sheets[1:])
    return out.getvalue()


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def _setup(monkeypatch, httpserver: HTTPServer, vision: str = "test-model") -> None:
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("VISION_MODELS", vision)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))
    httpserver.expect_request("/search", method="POST").respond_with_json({
        "query": "q", "follow_up_questions": None, "answer": None, "images": [],
        "results": [{"url": "https://example.org/one", "title": "One",
                     "content": "first fact", "score": 0.9, "raw_content": None}],
        "response_time": 0.5, "request_id": "test",
    })
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        'data: {"choices":[{"delta":{"content":"seen"}}]}\n\ndata: [DONE]\n\n',
        content_type="text/event-stream",
    )


def _llm_calls(httpserver: HTTPServer) -> list:
    return [e for e in httpserver.log if e[0].path == "/v1/chat/completions"]


def _png_size(url: str) -> tuple[int, int]:
    assert url.startswith("data:image/png;base64,")
    with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
        assert image.format == "PNG"
        return image.size


def test_image_record():
    """AC-248."""
    from src.services.attachments import extract_file

    for name, fmt, media in [("photo.png", "PNG", "image/png"), ("shot.JPG", "JPEG", "image/jpeg"),
                             ("pic.jpeg", "JPEG", "image/jpeg"), ("art.webp", "WEBP", "image/webp")]:
        raw = _image(fmt)
        assert extract_file(name, raw) == dict(
            name=name, size=len(raw), data=_b64(raw), text="", kind="image", media_type=media
        )
    raw = _image()
    response = CLIENT.post("/api/v1/attachments", params={"name": "photo.png"}, content=raw)
    assert response.status_code == 200
    assert response.json()["kind"] == "image"


def test_scanned_pdf_record():
    """AC-249."""
    from src.services.attachments import extract_file

    raw = _scan(2)
    assert extract_file("scan.pdf", raw) == dict(
        name="scan.pdf", size=len(raw), data=_b64(raw), text="",
        kind="scan", media_type="application/pdf",
    )


def test_unusable_images_refused():
    """AC-250."""
    from src.services.attachments import extract_file

    blank = PdfWriter()
    blank.add_blank_page(width=200, height=100)
    blank_pdf = io.BytesIO()
    blank.write(blank_pdf)
    for name, raw in [
        ("fake.png", _image("JPEG")), ("broken.png", b"\x89PNG\r\n\x1a\nnope"),
        ("photo.heic", b"\x00\x00\x00\x18ftypheic"), ("blank.pdf", blank_pdf.getvalue()),
        ("long.pdf", _scan(21)), ("empty.jpg", b""),
    ]:
        with pytest.raises(ValueError, match=".+"):
            extract_file(name, raw)
    response = CLIENT.post("/api/v1/attachments", params={"name": "fake.png"}, content=_image("JPEG"))
    assert response.status_code == 422
    assert "does not match" in response.json()["detail"]


def test_saved_image_record(tmp_path, monkeypatch):
    """AC-251."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    raw = _image()
    image = {"name": "photo.png", "size": len(raw), "data": _b64(raw), "text": "",
             "kind": "image", "media_type": "image/png"}
    doc = {"name": "plan.txt", "size": 6, "data": "U2t5LTky", "text": "Sky-92"}
    user = {"role": "user", "content": "Look", "attachments": [image, doc]}
    thread = {"id": 7, "title": "Pics", "messages": [user], "model": "alpha-model", "locked": True}
    saved = CLIENT.put("/api/v1/threads/7", json={"revision": 0, "thread": thread})
    assert saved.status_code == 200
    row = CLIENT.get("/api/v1/threads").json()["threads"][0]["messages"][0]
    assert row["attachments"] == [image, doc]
    revision = CLIENT.get("/api/v1/threads").json()["revision"]
    for bad in [dict(image, text="caption"), dict(image, media_type="text/plain"),
                dict(doc, text="", kind=None), dict(doc, media_type="image/png")]:
        broken = dict(thread, messages=[dict(user, attachments=[bad])])
        response = CLIENT.put("/api/v1/threads/7", json={"revision": revision, "thread": broken})
        assert response.status_code == 422
    assert CLIENT.get("/api/v1/threads").json()["threads"][0]["messages"][0]["attachments"] == [image, doc]


def test_images_reach_vision_model(monkeypatch, httpserver):
    """AC-252."""
    _setup(monkeypatch, httpserver)
    raw = _image()
    result = CLIENT.post("/api/v1/chat", json={
        "message": "What shape?", "web": True,
        "history": [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "ok"}],
        "documents": [{"name": "plan.txt", "text": "Sky-92"}],
        "images": [{"name": "photo.png", "media_type": "image/png", "data": _b64(raw)}],
    })
    assert "seen" in result.text
    messages = json.loads(_llm_calls(httpserver)[-1][0].data)["messages"]
    assert [m["content"] for m in messages[:-1]] == ["earlier", "ok"]
    parts = messages[-1]["content"]
    assert isinstance(parts, list)
    assert parts[0]["type"] == "text"
    assert all(x in parts[0]["text"] for x in ("What shape?", "Sky-92", "first fact"))
    assert parts[1] == {"type": "text", "text": "[Image: photo.png]"}
    assert parts[2]["type"] == "image_url"
    assert _png_size(parts[2]["image_url"]["url"]) == (320, 200)
    assert len(parts) == 3
    searches = [e for e in httpserver.log if e[0].path == "/search"]
    assert json.loads(searches[-1][0].data)["query"] == "What shape?"


def test_scan_pages_and_resizing(monkeypatch, httpserver):
    """AC-253."""
    _setup(monkeypatch, httpserver)
    big = _image("JPEG", size=(3200, 2000))
    CLIENT.post("/api/v1/chat", json={"message": "Read these", "images": [
        {"name": "scan.pdf", "media_type": "application/pdf", "data": _b64(_scan(2))},
        {"name": "big.jpg", "media_type": "image/jpeg", "data": _b64(big)},
    ]})
    parts = json.loads(_llm_calls(httpserver)[-1][0].data)["messages"][-1]["content"]
    labels = [p["text"] for p in parts[1:] if p["type"] == "text"]
    assert labels == ["[Image: scan.pdf page 1]", "[Image: scan.pdf page 2]", "[Image: big.jpg]"]
    sizes = [_png_size(p["image_url"]["url"]) for p in parts if p["type"] == "image_url"]
    assert len(sizes) == 3
    assert all(max(s) <= 1600 for s in sizes)
    assert sizes[2] == (1600, 1000)


def test_refusals_before_inference(monkeypatch, httpserver):
    """AC-254."""
    _setup(monkeypatch, httpserver, vision="other-model")
    one = {"name": "photo.png", "media_type": "image/png", "data": _b64(_image())}
    refused = CLIENT.post("/api/v1/chat", json={"message": "What?", "web": True, "images": [one]})
    assert "event: error" in refused.text and "can't read images" in refused.text
    monkeypatch.setenv("VISION_MODELS", "test-model")
    too_many = CLIENT.post("/api/v1/chat", json={"message": "What?", "images": [one] * 21})
    assert "event: error" in too_many.text and "limit is 20" in too_many.text
    garbled = CLIENT.post("/api/v1/chat", json={"message": "What?", "images": [dict(one, data="%%%")]})
    assert "event: error" in garbled.text
    assert not _llm_calls(httpserver)
    assert not [e for e in httpserver.log if e[0].path == "/search"]
