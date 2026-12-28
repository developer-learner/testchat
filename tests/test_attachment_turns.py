"""Message ownership and input to the inference endpoint."""
from fastapi.testclient import TestClient

from src.main import app

CLIENT = TestClient(app)
DOC = {"name": "plan.txt", "size": 6, "data": "U2t5LTky", "text": "Sky-92"}
USER = {"role": "user", "content": "Read this", "attachments": [DOC]}
THREAD = {"id": 41, "title": "Plan", "messages": [USER], "model": "alpha-model", "locked": True}


def test_store_original_and_text(tmp_path, monkeypatch):
    """AC-230."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    save = CLIENT.put("/api/v1/threads/41", json={"revision": 0, "thread": THREAD})
    assert save.status_code == 200
    row = CLIENT.get("/api/v1/threads").json()["threads"][0]["messages"][0]
    assert row["content"] == "Read this"
    assert row["attachments"] == [DOC]


def test_bad_record_preserves_history(tmp_path, monkeypatch):
    """AC-231."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    initial = CLIENT.put("/api/v1/threads", json={"revision": 0, "threads": [THREAD]})
    assert initial.status_code == 200
    bad = dict(THREAD, messages=[dict(USER, attachments=[dict(DOC, size=99)])])
    response = CLIENT.put("/api/v1/threads", json={"revision": 1, "threads": [bad]})
    assert response.status_code == 422
    saved = CLIENT.get("/api/v1/threads").json()
    assert saved["revision"] == 1
    assert saved["threads"][0]["messages"][0]["attachments"] == [DOC]


def test_document_in_user_turn_only(monkeypatch, httpserver):
    """AC-232."""
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        'data: {"choices":[{"delta":{"content":"accepted"}}]}\n\ndata: [DONE]\n\n',
        content_type="text/event-stream",
    )
    result = CLIENT.post("/api/v1/chat", json={
        "message": "What colour?", "documents": [{"name": DOC["name"], "text": DOC["text"]}]
    })
    assert "accepted" in result.text
    messages = httpserver.log[-1][0].get_json()["messages"]
    final = messages[-1]
    assert final["role"] == "user"
    assert all(x in final["content"] for x in ("What colour?", "Sky-92", "plan.txt"))
    assert "Sky-92" not in str(messages[:-1])
    assert DOC["data"] not in str(messages)


def test_budget_rejects_before_inference(monkeypatch, httpserver):
    """AC-233."""
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    items = [{"name": "a.txt", "text": "x" * 500_001}] * 2
    response = CLIENT.post("/api/v1/chat", json={"message": "read", "documents": items})
    assert response.status_code == 422
    assert not httpserver.log


def test_page_loads_composer():
    """AC-239."""
    html = CLIENT.get("/")
    assert html.status_code == 200
    assert '/static/attachments.js' in html.text
    assert 'data-testid="attachment-input"' in html.text
    assert 'data-testid="attach-btn"' in html.text
