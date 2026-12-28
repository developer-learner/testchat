"""Connected-folder reading, search, error reporting, and remembered pages for EPUB & MOBI (AC-415..AC-417).

Surface gate (INV-4): imports src.main:app, src.services.folder_tools, and
src.services.web_pages:keep only.
"""

from io import BytesIO
import json
import struct
import zipfile

from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from src.main import app
import src.services.folder_tools as folder_tools
from src.services.web_pages import keep

CLIENT = TestClient(app)


def _make_epub(body: str, *, drm: bool = False) -> bytes:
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
        zf.writestr("OEBPS/c1.xhtml", f"<html><body><h1>Chapter 1</h1><p>{body}</p></body></html>")
        if drm:
            zf.writestr("META-INF/rights.xml", b"<rights/>")
    return buf.getvalue()


def _make_mobi(body: str, *, encryption: int = 0) -> bytes:
    raw_html = f"<html><body><h1>Chapter 1</h1><p>{body}</p></body></html>".encode("utf-8")
    rec_size = 4096
    recs = [raw_html[i : i + rec_size] for i in range(0, len(raw_html), rec_size)] or [b" "]
    palmdoc = struct.pack(">HHIHHHH", 1, 0, len(raw_html), len(recs), rec_size, encryption, 0)
    title = b"Library"
    hdr = bytearray(232)
    struct.pack_into(">4sIIIII", hdr, 0, b"MOBI", 232, 2, 65001, 1, 6)
    for off in range(24, 232, 4):
        struct.pack_into(">I", hdr, off, 0xFFFFFFFF)
    struct.pack_into(">II", hdr, 68, 248, len(title))
    struct.pack_into(">I", hdr, 64, 1 + len(recs))
    struct.pack_into(">I", hdr, 92, 1 + len(recs))
    struct.pack_into(">I", hdr, 112, 0)
    struct.pack_into(">H", hdr, 226, 0)
    records = [palmdoc + bytes(hdr) + title + b"\x00\x00", *recs]
    pdb = bytearray(78)
    pdb[0:7] = b"Library"
    pdb[60:68] = b"BOOKMOBI"
    struct.pack_into(">H", pdb, 76, len(records))
    offset = 78 + 8 * len(records) + 2
    entries = bytearray()
    for i, rec in enumerate(records):
        entries += struct.pack(">IB3s", offset, 0, i.to_bytes(3, "big"))
        offset += len(rec)
    return bytes(pdb) + bytes(entries) + b"\x00\x00" + b"".join(records)


def test_folder_lists_searches_reads_books_and_reports_damaged_or_drm(tmp_path):
    """AC-415..AC-417: connected folder lists, searches, reads EPUB & MOBI, and reports DRM/corrupt cleanly."""
    root = tmp_path / "library"
    (root / "books").mkdir(parents=True)
    (root / "books" / "guide.epub").write_bytes(_make_epub("EPUB marker Velvet-219 — தமிழ்"))
    (root / "books" / "field.mobi").write_bytes(_make_mobi("MOBI marker Cedar-341 — العربية"))
    (root / "books" / "locked.epub").write_bytes(_make_epub("Locked", drm=True))
    (root / "books" / "locked.mobi").write_bytes(_make_mobi("Locked", encryption=2))
    (root / "books" / "broken.epub").write_bytes(b"corrupt")

    listed = folder_tools.run(root, "list_files", {"path": ""}, True).text
    assert "books/guide.epub" in listed and "books/field.mobi" in listed

    assert "books/guide.epub" in folder_tools.run(root, "search", {"text": "Velvet-219"}, True).text
    assert "books/field.mobi" in folder_tools.run(root, "search", {"text": "Cedar-341"}, True).text

    read_e = folder_tools.run(root, "read_file", {"path": "books/guide.epub"}, True)
    assert read_e.step == "Read books/guide.epub"
    assert "Velvet-219" in read_e.text and "தமிழ்" in read_e.text

    read_m = folder_tools.run(root, "read_file", {"path": "books/field.mobi"}, True)
    assert read_m.step == "Read books/field.mobi"
    assert "Cedar-341" in read_m.text and "العربية" in read_m.text

    for bad_path in ("books/locked.epub", "books/locked.mobi", "books/broken.epub"):
        res = folder_tools.run(root, "read_file", {"path": bad_path}, True)
        assert "could not" in res.text.lower(), f"{bad_path}: expected error message, got {res.text!r}"


def test_folder_books_work_with_remembered_pages(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-417: connected folder with EPUB works alongside remembered web pages."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")

    root = tmp_path / "shelf"
    root.mkdir()
    (root / "history.epub").write_bytes(_make_epub("Treaty code Jasper-911 signed in May."))

    pages_id = keep(
        [
            {
                "title": "Chronicle",
                "url": "https://example.org/chronicle",
                "content": "remembered-era-1848",
            }
        ]
    )
    seen: list[list[dict]] = []

    def on_llm(request) -> Response:
        sent = json.loads(request.data)
        seen.append(sent["messages"])
        if len(seen) == 1:
            chunk = {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_book",
                                    "type": "function",
                                    "function": {
                                        "name": "read_file",
                                        "arguments": json.dumps({"path": "history.epub", "start": 0}),
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        else:
            chunk = {"choices": [{"delta": {"content": "Confirmed."}}]}
        return Response(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", content_type="text/event-stream")

    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(on_llm)

    resp = CLIENT.post(
        "/api/v1/chat",
        json={
            "message": "Check the book against the chronicle.",
            "web": False,
            "folder": str(root),
            "pages": [pages_id],
        },
    )
    assert resp.status_code == 200
    assert len(seen) == 2
    assert "remembered-era-1848" in json.dumps(seen[0])
    assert "Jasper-911" in json.dumps(seen[1])
