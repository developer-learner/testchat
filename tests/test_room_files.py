"""Room for files: sizes, text formats, photos and kept originals (AC-369..AC-375).

Surface gate (INV-4): src.main:app and src.services.attachments:extract_file.
"""
import io
import json
import os
import time
from base64 import b64decode

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pytest_httpserver import HTTPServer

from src.main import app

CLIENT = TestClient(app)
MIB = 1024 * 1024


def _add(name: str, raw: bytes):
    return CLIENT.post("/api/v1/attachments", params={"name": name}, content=raw)


def _photo(fmt: str, turned: bool = False) -> bytes:
    out = io.BytesIO()
    exif = Image.Exif()
    if turned:
        exif[0x0112] = 6
    Image.new("RGB", (320, 200), "red").save(out, fmt, exif=exif)
    return out.getvalue()


def _big_photo() -> bytes:
    out = io.BytesIO()
    Image.frombytes("RGB", (800, 800), os.urandom(800 * 800 * 3)).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def chats(tmp_path, monkeypatch):
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    return tmp_path


def test_any_plain_text_is_read():
    """AC-369."""
    for name in ("a.log", "a.xml", "a.yaml", "a.toml", "a.tsv", "a.sql", "a.sh", "a.srt", "a.odd", "Makefile"):
        got = _add(name, "café 27".encode())
        assert got.status_code == 200, name
        assert got.json()["text"] == "café 27"


def test_older_text_encodings_are_read():
    """AC-370."""
    for raw in ("naïve “café” in Köln".encode("utf-16"), "naïve “café” in Köln".encode("cp1252"), "naïve “café” in Köln".encode("utf-8-sig")):
        assert _add("export.csv", raw).json()["text"] == "naïve “café” in Köln"


def test_files_that_are_not_text_are_refused():
    """AC-369."""
    for name, raw in (("a.log", b"\x00\x01\x02"), ("a.zip", b"PK"), ("a.pptx", b"PK"), ("book.epub", b"PK"), ("a.dat", b"\xfe\x81\xfd\x90")):
        refused = _add(name, raw)
        assert refused.status_code == 422, name
        assert refused.json()["detail"]


def test_iphone_photo_becomes_a_jpeg():
    """AC-371."""
    from src.services.attachments import extract_file

    # The library that reads these photos also writes them, once it is loaded.
    with pytest.raises(ValueError, match="HEIC"):
        extract_file("broken.heic", b"\x00\x00\x00\x18ftypheic")
    import pillow_heif
    pillow_heif.register_heif_opener()
    got = _add("IMG_1.HEIC", _photo("HEIF")).json()
    assert (got["name"], got["kind"], got["media_type"]) == ("IMG_1.jpg", "image", "image/jpeg")
    with Image.open(io.BytesIO(b64decode(got["data"]))) as shown:
        assert (shown.format, shown.size) == ("JPEG", (320, 200))
        assert shown.convert("RGB").getpixel((50, 50))[0] > 200


def test_long_text_and_big_files_are_taken():
    """AC-372."""
    got = _add("long.txt", b"word " * 48_000)
    assert got.status_code == 200
    assert len(got.json()["text"]) == 240_000
    too_long = _add("huge.txt", b"x" * 1_000_001)
    assert too_long.status_code == 422
    assert "folder" in too_long.json()["detail"]
    too_big = _add("big.bin", b"x" * (25 * MIB + 1))
    assert too_big.status_code == 413
    assert "25 MiB" in too_big.json()["detail"]


def test_big_original_is_kept_beside_the_chats(chats, monkeypatch, httpserver: HTTPServer):
    """AC-373."""
    raw = _big_photo()
    record = _add("wall.png", raw).json()
    assert record["size"] == len(raw) > MIB
    assert "data" not in record
    kept = CLIENT.get(f"/api/v1/files/{record['file']}")
    assert kept.content == raw
    assert kept.headers["content-type"] == "image/png"

    message = {"role": "user", "content": "See", "attachments": [record]}
    thread = {"id": 7, "title": "Wall", "messages": [message]}
    assert CLIENT.put("/api/v1/threads/7", json={"revision": 0, "thread": thread}).status_code == 200
    assert (chats / "threads.json").stat().st_size < 5000
    back = CLIENT.get("/api/v1/threads").json()["threads"][0]["messages"][0]
    assert back["attachments"] == [record]

    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("VISION_MODELS", "test-model")
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        'data: {"choices":[{"delta":{"content":"seen"}}]}\n\ndata: [DONE]\n\n', content_type="text/event-stream")
    image = {"name": "wall.png", "media_type": "image/png", "file": record["file"]}
    assert "seen" in CLIENT.post("/api/v1/chat", json={"message": "What is it?", "images": [image]}).text
    assert "data:image/" in json.dumps(httpserver.log[-1][0].get_json()["messages"][-1])


def test_a_kept_file_that_is_missing_or_unnamed_is_refused(chats):
    """AC-373."""
    assert CLIENT.get(f"/api/v1/files/{'0' * 32}").status_code == 404
    assert CLIENT.get(f"/api/v1/files/{'threads.json'}").status_code == 404
    for wrong in ({}, {"file": "../threads"}, {"file": "0" * 32, "data": "aGk="}):
        message = {"role": "user", "content": "x", "attachments": [{"name": "a.txt", "size": 2, "text": "hi", **wrong}]}
        body = {"revision": 0, "thread": {"id": 1, "title": "t", "messages": [message]}}
        assert CLIENT.put("/api/v1/threads/1", json=body).status_code == 422, wrong


def test_kept_files_no_chat_names_are_removed_after_a_week(chats):
    """AC-374."""
    used, unused, recent = (_add("w.png", _big_photo()).json() for _ in range(3))
    message = {"role": "user", "content": "x", "attachments": [used]}
    CLIENT.put("/api/v1/threads/1", json={"revision": 0, "thread": {"id": 1, "title": "t", "messages": [message]}})
    old = time.time() - 8 * 86400
    for record in (used, unused):
        os.utime(chats / "files" / record["file"], (old, old))
    _add("w.png", _big_photo())
    status = [CLIENT.get(f"/api/v1/files/{r['file']}").status_code for r in (used, unused, recent)]
    assert status == [200, 404, 200]


def test_pdf_with_some_pages_without_text_is_read(monkeypatch):
    """AC-375."""
    from tests.test_attachment_files import _pdf

    book = PdfWriter()
    for page in PdfReader(io.BytesIO(_pdf())).pages:
        book.add_page(page)
    book.add_blank_page(width=200, height=100)
    out = io.BytesIO()
    book.write(out)
    got = _add("book.pdf", out.getvalue())
    assert got.status_code == 200
    assert "Moon-829" in got.json()["text"]
    assert "Page 2 has no readable text" in got.json()["text"]


def test_ten_files_per_message(chats):
    """AC-372."""
    files = [{"name": f"{i}.txt", "size": 2, "text": "hi", "data": "aGk="} for i in range(11)]
    for count, status in ((10, 200), (11, 422)):
        message = {"role": "user", "content": "x", "attachments": files[:count]}
        body = {"revision": 0, "thread": {"id": 1, "title": "t", "messages": [message]}}
        assert CLIENT.put("/api/v1/threads/1", json=body).status_code == status
