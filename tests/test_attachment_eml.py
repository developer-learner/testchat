"""Attachment extraction, HTTP upload, web search, and remembered pages with .eml (AC-409, AC-410).

Surface gate (INV-4): imports src.main:app, src.services.attachments:extract_file,
and src.services.web_pages:keep only.
"""

from base64 import b64encode
from email.message import EmailMessage
import json

from fastapi.testclient import TestClient
import pytest
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from src.main import app
from src.services.attachments import extract_file
from src.services.web_pages import keep

CLIENT = TestClient(app)


def _sample_eml(subject: str, body: str, *, attachment: tuple[str, bytes] | None = None) -> bytes:
    msg = EmailMessage()
    msg["From"] = "Priya Nair <priya@example.org>"
    msg["To"] = "Ops <ops@example.org>"
    msg["Date"] = "Mon, 28 Dec 2026 10:15:00 +0530"
    msg["Subject"] = subject
    msg.set_content(body, charset="utf-8")
    if attachment is not None:
        fname, payload = attachment
        msg.add_attachment(payload, maintype="application", subtype="octet-stream", filename=fname)
    return msg.as_bytes()


def test_eml_attachment_upload_and_rejections():
    """AC-409, AC-410: extract_file and /api/v1/attachments accept valid .eml and reject bad ones."""
    raw = _sample_eml(
        "Dispatch 904",
        "Cargo reference Amber-904 cleared customs.",
        attachment=("manifest.bin", b"\x00\x01HIDDEN-MANIFEST"),
    )
    rec = extract_file("dispatch.eml", raw)
    assert rec["name"] == "dispatch.eml"
    assert rec["size"] == len(raw)
    assert rec["data"] == b64encode(raw).decode()
    assert "kind" not in rec and "media_type" not in rec
    text = str(rec["text"])
    assert "From: Priya Nair <priya@example.org>" in text
    assert "Subject: Dispatch 904" in text
    assert "Amber-904" in text
    assert "Attachments: manifest.bin" in text
    assert "HIDDEN-MANIFEST" not in text

    up = CLIENT.post("/api/v1/attachments", params={"name": "dispatch.eml"}, content=raw)
    assert up.status_code == 200, up.text
    assert "Amber-904" in up.json()["text"]

    for name, bad in [
        ("corrupt.eml", b"\x00\x01\x02not-an-email"),
        ("misnamed.eml", b"plain text without headers"),
        ("empty.eml", b""),
    ]:
        res = CLIENT.post("/api/v1/attachments", params={"name": name}, content=bad)
        assert res.status_code == 422, f"{name}: expected 422, got {res.status_code} {res.text}"
        assert res.json().get("detail")

    oversized = _sample_eml("Too big", "x" * 1_050_000)
    with pytest.raises(ValueError, match="more text|limit"):
        extract_file("huge.eml", oversized)


def test_eml_attachment_with_web_search_and_remembered_pages(
    monkeypatch, httpserver: HTTPServer, tmp_path
):
    """AC-410: attached .eml works alongside web search and remembered web pages."""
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
                            "url": "https://example.org/tariff",
                            "title": "Tariff Schedule",
                            "content": "web-tariff-band-7",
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
            reply = "SEARCH: tariff band schedule"
        else:
            answer_prompts.append(last)
            reply = "Checked."
        chunk = {"choices": [{"delta": {"content": reply}}]}
        return Response(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", content_type="text/event-stream")

    httpserver.expect_request("/search", method="POST").respond_with_handler(on_search)
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(on_llm)

    raw = _sample_eml("Quote 512", "Secret email reference Cedar-512.")
    up = CLIENT.post("/api/v1/attachments", params={"name": "quote.eml"}, content=raw)
    assert up.status_code == 200, up.text
    doc = {"name": up.json()["name"], "text": up.json()["text"]}

    # 1. Attached .eml + web search
    r1 = CLIENT.post(
        "/api/v1/chat",
        json={"message": "Compare quote to tariff", "web": True, "documents": [doc]},
    )
    assert r1.status_code == 200
    assert search_queries, "expected a web search call"
    assert all("Cedar-512" not in q for q in search_queries), f"email leaked into search: {search_queries}"
    assert "Cedar-512" in answer_prompts[-1] and "web-tariff-band-7" in answer_prompts[-1]

    # 2. Attached .eml + remembered web pages (web search off)
    pages_id = keep(
        [
            {
                "title": "Remembered Note",
                "url": "https://example.org/note",
                "content": "remembered-clause-309",
            }
        ]
    )
    r2 = CLIENT.post(
        "/api/v1/chat",
        json={
            "message": "Does the quote match the remembered clause?",
            "web": False,
            "documents": [doc],
            "pages": [pages_id],
        },
    )
    assert r2.status_code == 200
    assert "Cedar-512" in answer_prompts[-1]
    assert "remembered-clause-309" in answer_prompts[-1]
