"""Attachment upload, rejections, web search, and remembered pages for EPUB & MOBI (AC-415..AC-417).

Surface gate (INV-4): imports src.main:app, src.services.attachments:extract_file,
and src.services.web_pages:keep only.
"""

from base64 import b64encode
from io import BytesIO
import json
import struct
import zipfile

from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from src.main import app
from src.services.attachments import extract_file
from src.services.web_pages import keep

CLIENT = TestClient(app)


def _sample_epub(body: str, *, drm: bool = False) -> bytes:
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
        zf.writestr("OEBPS/c1.xhtml", f"<html><body><h1>Prologue</h1><p>{body}</p></body></html>")
        if drm:
            zf.writestr("META-INF/rights.xml", b"<rights/>")
    return buf.getvalue()


def _sample_mobi(body: str, *, encryption: int = 0) -> bytes:
    raw_html = f"<html><body><h1>Chapter 1</h1><p>{body}</p></body></html>".encode("utf-8")
    rec_size = 4096
    recs = [raw_html[i : i + rec_size] for i in range(0, len(raw_html), rec_size)] or [b" "]
    palmdoc = struct.pack(">HHIHHHH", 1, 0, len(raw_html), len(recs), rec_size, encryption, 0)
    title = b"Sample"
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
    pdb[0:6] = b"Sample"
    pdb[60:68] = b"BOOKMOBI"
    struct.pack_into(">H", pdb, 76, len(records))
    offset = 78 + 8 * len(records) + 2
    entries = bytearray()
    for i, rec in enumerate(records):
        entries += struct.pack(">IB3s", offset, 0, i.to_bytes(3, "big"))
        offset += len(rec)
    return bytes(pdb) + bytes(entries) + b"\x00\x00" + b"".join(records)


def test_books_attachment_upload_and_rejections():
    """AC-415..AC-417: valid EPUB & MOBI upload cleanly; DRM and damaged books return 422."""
    epub_raw = _sample_epub("Lantern-417 guides the ship.")
    rec_e = extract_file("voyage.epub", epub_raw)
    assert rec_e["name"] == "voyage.epub"
    assert rec_e["size"] == len(epub_raw)
    assert rec_e["data"] == b64encode(epub_raw).decode()
    assert "Lantern-417" in str(rec_e["text"])

    mobi_raw = _sample_mobi("Compass-812 points north.")
    rec_m = extract_file("atlas.mobi", mobi_raw)
    assert rec_m["name"] == "atlas.mobi"
    assert rec_m["size"] == len(mobi_raw)
    assert "Compass-812" in str(rec_m["text"])

    up_e = CLIENT.post("/api/v1/attachments", params={"name": "voyage.epub"}, content=epub_raw)
    assert up_e.status_code == 200 and "Lantern-417" in up_e.json()["text"]
    up_m = CLIENT.post("/api/v1/attachments", params={"name": "atlas.mobi"}, content=mobi_raw)
    assert up_m.status_code == 200 and "Compass-812" in up_m.json()["text"]

    for name, bad in [
        ("locked.epub", _sample_epub("Secret", drm=True)),
        ("locked.mobi", _sample_mobi("Secret", encryption=2)),
        ("broken.epub", b"not-a-zip"),
        ("broken.mobi", b"not-a-mobi"),
    ]:
        res = CLIENT.post("/api/v1/attachments", params={"name": name}, content=bad)
        assert res.status_code == 422, f"{name}: expected 422, got {res.status_code} {res.text}"
        assert res.json().get("detail")


def test_books_attachment_with_web_search_and_remembered_pages(
    monkeypatch, httpserver: HTTPServer, tmp_path
):
    """AC-417: attached EPUB works alongside web search and remembered web pages."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))

    search_queries: list[str] = []
    answer_prompts: list[str] = []

    def on_search(request) -> Response:
        q = json.loads(request.data)["query"]
        search_queries.append(q)
        return Response(
            json.dumps(
                {
                    "query": q,
                    "results": [
                        {
                            "url": "https://example.org/review",
                            "title": "Book Review",
                            "content": "web-critic-score-9",
                            "raw_content": None,
                        }
                    ],
                }
            ),
            content_type="application/json",
        )

    def on_llm(request) -> Response:
        sent = json.loads(request.data)
        last = str(sent["messages"][-1]["content"])
        if "SEARCH:" in last:
            reply = "SEARCH: novel review score"
        else:
            answer_prompts.append(last)
            reply = "Noted."
        chunk = {"choices": [{"delta": {"content": reply}}]}
        return Response(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", content_type="text/event-stream")

    httpserver.expect_request("/search", method="POST").respond_with_handler(on_search)
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(on_llm)

    up = CLIENT.post(
        "/api/v1/attachments",
        params={"name": "novel.epub"},
        content=_sample_epub("Secret plot key Obsidian-605."),
    )
    assert up.status_code == 200
    doc = {"name": up.json()["name"], "text": up.json()["text"]}

    r1 = CLIENT.post(
        "/api/v1/chat",
        json={"message": "Compare this novel with online reviews", "web": True, "documents": [doc]},
    )
    assert r1.status_code == 200
    assert search_queries and all("Obsidian-605" not in q for q in search_queries)
    assert "Obsidian-605" in answer_prompts[-1] and "web-critic-score-9" in answer_prompts[-1]

    pages_id = keep(
        [
            {
                "title": "Author Bio",
                "url": "https://example.org/author",
                "content": "remembered-bio-year-1998",
            }
        ]
    )
    r2 = CLIENT.post(
        "/api/v1/chat",
        json={
            "message": "Link the plot key to the author bio",
            "web": False,
            "documents": [doc],
            "pages": [pages_id],
        },
    )
    assert r2.status_code == 200
    assert "Obsidian-605" in answer_prompts[-1] and "remembered-bio-year-1998" in answer_prompts[-1]
