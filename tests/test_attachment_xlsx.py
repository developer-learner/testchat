"""XLSX workbook extraction, upload rejections, and web-search chat (M3, AC-258..AC-261)."""

from base64 import b64encode
from io import BytesIO
import json
import zipfile

from fastapi.testclient import TestClient
from openpyxl import Workbook
import pytest
from pytest_httpserver import HTTPServer

from src.main import app
from src.services.attachments import extract_file

CLIENT = TestClient(app)


def _make_xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = Workbook()
    first = True
    for title, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=title)
        first = False
        ws.title = title
        for row in rows:
            ws.append(row)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def test_xlsx_sheets_and_cells():
    """AC-258."""
    raw = _make_xlsx(
        {
            "Revenue": [
                ["Quarter", "Amount", None],
                ["Q1", 1250, None],
                ["Q2", 1750, None],
                ["Total", "=SUM(B2:B3)", None],
                [None, None, None],
            ],
            "EmptySheet": [[None, None]],
            "Notes": [["Owner", "தமிழ்-Ada"]],
        }
    )
    result = extract_file("budget.xlsx", raw)
    assert result["name"] == "budget.xlsx"
    assert result["size"] == len(raw)
    assert result["data"] == b64encode(raw).decode()
    assert "kind" not in result and "media_type" not in result
    text = str(result["text"])
    assert "Sheet: Revenue\nQuarter\tAmount\nQ1\t1250\nQ2\t1750\nTotal\t=SUM(B2:B3)" in text
    assert "EmptySheet" not in text
    assert "Sheet: Notes\nOwner\tதமிழ்-Ada" in text


def test_xlsx_upload_and_rejections():
    """AC-258, AC-259."""
    raw = _make_xlsx({"Stock": [["Item", "Qty"], ["Apples", 10]]})
    ok = CLIENT.post("/api/v1/attachments", params={"name": "stock.xlsx"}, content=raw)
    assert ok.status_code == 200
    assert "Sheet: Stock\nItem\tQty\nApples\t10" in ok.json()["text"]

    xls = CLIENT.post(
        "/api/v1/attachments",
        params={"name": "legacy.xls"},
        content=b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64,
    )
    assert xls.status_code == 422
    assert "Unsupported" in xls.json()["detail"]

    bad = CLIENT.post("/api/v1/attachments", params={"name": "bad.xlsx"}, content=b"not-a-zip")
    assert bad.status_code == 422
    assert bad.json()["detail"]

    with pytest.raises(ValueError, match="Encrypted|binary"):
        extract_file("encrypted.xlsx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64)

    empty_raw = _make_xlsx({"Blank": [[None, None]]})
    with pytest.raises(ValueError, match="No extractable text"):
        extract_file("empty.xlsx", empty_raw)

    traversal = BytesIO()
    with zipfile.ZipFile(traversal, "w") as zf:
        zf.writestr("../evil.xml", "<x/>")
    with pytest.raises(ValueError, match="Suspicious path"):
        extract_file("evil.xlsx", traversal.getvalue())

    enc_zip = BytesIO()
    with zipfile.ZipFile(enc_zip, "w") as zf:
        zf.writestr("xl/workbook.xml", "<workbook/>")
    enc_bytes = bytearray(enc_zip.getvalue())
    enc_bytes[enc_bytes.index(b"PK\x01\x02") + 8] |= 1
    with pytest.raises(ValueError, match="Encrypted"):
        extract_file("flag-enc.xlsx", bytes(enc_bytes))

    many_zip = BytesIO()
    with zipfile.ZipFile(many_zip, "w") as zf:
        for i in range(513):
            zf.writestr(f"f{i}.xml", "x")
    with pytest.raises(ValueError, match="too many entries"):
        extract_file("many.xlsx", many_zip.getvalue())

    huge_raw = _make_xlsx({"Big": [["x" * 1000] for _ in range(1001)]})
    with pytest.raises(ValueError, match="more text than"):
        extract_file("huge.xlsx", huge_raw)


def test_xlsx_chat_with_web_search(monkeypatch, httpserver: HTTPServer):
    """AC-261."""
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))
    httpserver.expect_request("/search", method="POST").respond_with_json(
        {
            "query": "q",
            "follow_up_questions": None,
            "answer": None,
            "images": [],
            "results": [
                {
                    "url": "https://example.org/rate",
                    "title": "Rate",
                    "content": "benchmark-rate-5",
                    "score": 0.9,
                    "raw_content": None,
                }
            ],
            "response_time": 0.4,
            "request_id": "test",
        }
    )
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n',
        content_type="text/event-stream",
    )

    raw = _make_xlsx({"Ledger": [["Code", "Total"], ["Cobalt-714", 880]]})
    upload = CLIENT.post("/api/v1/attachments", params={"name": "ledger.xlsx"}, content=raw)
    assert upload.status_code == 200
    rec = upload.json()

    chat_client = TestClient(app, raise_server_exceptions=False)
    chat_client.post(
        "/api/v1/chat",
        json={
            "message": "Compare ledger to benchmark?",
            "web": True,
            "documents": [{"name": rec["name"], "text": rec["text"]}],
        },
    )
    llm_calls = [e for e in httpserver.log if e[0].path == "/v1/chat/completions"]
    assert llm_calls
    messages = json.loads(llm_calls[-1][0].data)["messages"]
    final = messages[-1]["content"]
    assert final.count("Cobalt-714") == 1
    assert "ledger.xlsx" in final and "benchmark-rate-5" in final
    searches = [e for e in httpserver.log if e[0].path == "/search"]
    assert json.loads(searches[-1][0].data)["query"] == "Compare ledger to benchmark?"
