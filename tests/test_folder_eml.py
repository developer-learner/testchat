"""Connected-folder .eml reading, search, error reporting, and remembered pages (AC-409, AC-410).

Surface gate (INV-4): imports src.main:app, src.services.folder_tools, and
src.services.web_pages:keep only.
"""

from email.message import EmailMessage
import json
from pathlib import Path

from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from src.main import app
import src.services.folder_tools as folder_tools
from src.services.web_pages import keep

CLIENT = TestClient(app)


def _write_sample_eml(path: Path) -> None:
    msg = EmailMessage()
    msg["From"] = "Meera <meera@example.org>"
    msg["To"] = "Team <team@example.org>"
    msg["Date"] = "Mon, 28 Dec 2026 08:00:00 +0530"
    msg["Subject"] = "Site inspection — தமிழ்"
    msg.set_content("Inspection token Saffron-618 passed.\n")
    msg.add_alternative(
        "<html><body><p>Inspection token Saffron-618 passed.</p>"
        "<p>DUPLICATE-HTML-ONLY</p></body></html>",
        subtype="html",
    )
    msg.add_attachment(
        b"BINARY-ATTACHMENT-SECRET",
        maintype="application",
        subtype="pdf",
        filename="site-plan.pdf",
    )
    path.write_bytes(msg.as_bytes())


def test_folder_lists_searches_and_reads_eml_and_reports_damaged(tmp_path):
    """AC-409, AC-410: folder list, search, and read_file handle .eml cleanly and report damaged ones."""
    root = tmp_path / "office"
    (root / "mail").mkdir(parents=True)
    _write_sample_eml(root / "mail" / "memo.eml")
    (root / "mail" / "broken.eml").write_bytes(b"\x00\x01corrupt-email")
    (root / "readme.txt").write_text("Plain note stays readable.\n")

    listed = folder_tools.run(root, "list_files", {"path": ""}, True).text
    assert "mail/memo.eml" in listed and "readme.txt" in listed

    hit = folder_tools.run(root, "search", {"text": "Saffron-618"}, True).text
    assert "mail/memo.eml" in hit, f"expected memo.eml in search hits, got:\n{hit}"

    no_dup = folder_tools.run(root, "search", {"text": "DUPLICATE-HTML-ONLY"}, True).text
    assert "mail/memo.eml" not in no_dup

    no_att = folder_tools.run(root, "search", {"text": "BINARY-ATTACHMENT-SECRET"}, True).text
    assert "mail/memo.eml" not in no_att

    read = folder_tools.run(root, "read_file", {"path": "mail/memo.eml"}, True)
    assert read.step == "Read mail/memo.eml"
    assert "From: Meera <meera@example.org>" in read.text
    assert "Subject: Site inspection — தமிழ்" in read.text
    assert read.text.count("Saffron-618") == 1
    assert "Attachments: site-plan.pdf" in read.text
    assert "BINARY-ATTACHMENT-SECRET" not in read.text

    broken = folder_tools.run(root, "read_file", {"path": "mail/broken.eml"}, True)
    assert "could not be opened" in broken.text.lower() or "could not" in broken.text.lower()


def test_folder_eml_works_with_remembered_pages(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-410: connected folder with .eml works together with remembered web pages."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")

    root = tmp_path / "archive"
    (root / "mail").mkdir(parents=True)
    _write_sample_eml(root / "mail" / "memo.eml")

    pages_id = keep(
        [
            {
                "title": "Safety Standard",
                "url": "https://example.org/safety",
                "content": "standard-code-884",
            }
        ]
    )

    seen_requests: list[list[dict]] = []

    def on_llm(request) -> Response:
        sent = json.loads(request.data)
        seen_requests.append(sent["messages"])
        if len(seen_requests) == 1:
            chunk = {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "type": "function",
                                    "function": {
                                        "name": "read_file",
                                        "arguments": json.dumps({"path": "mail/memo.eml", "start": 0}),
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        else:
            chunk = {"choices": [{"delta": {"content": "Both match."}}]}
        return Response(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", content_type="text/event-stream")

    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(on_llm)

    resp = CLIENT.post(
        "/api/v1/chat",
        json={
            "message": "Check the inspection email against the safety standard.",
            "web": False,
            "folder": str(root),
            "pages": [pages_id],
        },
    )
    assert resp.status_code == 200
    assert len(seen_requests) == 2
    first_prompt = json.dumps(seen_requests[0])
    second_payload = json.dumps(seen_requests[1])
    assert "standard-code-884" in first_prompt
    assert "Saffron-618" in second_payload and "site-plan.pdf" in second_payload
