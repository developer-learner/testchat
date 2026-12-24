"""Testchat client contract for the v53 Vortex identity extension."""

from fastapi.testclient import TestClient

from src.main import app
from src.services.llm import stream_reply
from src.services.models import router_models

KEY = "a" * 64
ROW = {
    "id": "same",
    "object": "model",
    "owned_by": "splash",
    "identity": KEY,
    "display_name": "Qwen",
    "quant": "Q8",
    "engine": "splash",
    "runtime": "splash",
}
HEAD = "X-Vortex-Model-Identity"
BODY = 'data: {"choices":[{"delta":{"content":"hello"}}]}\n\ndata: [DONE]\n\n'


def _setup(monkeypatch, httpserver, rows):
    url = httpserver.url_for("/").rstrip("/")
    monkeypatch.setenv("VORTEX_URL", url)
    monkeypatch.setenv("LLM_ENDPOINT", url + "/local/v1/chat/completions")
    httpserver.expect_request("/local/api/v1/models").respond_with_json({"models": []})
    httpserver.expect_request("/v1/models").respond_with_json(
        {"object": "list", "data": rows}
    )
    return url + "/v1/chat/completions"


def test_discover_descriptor(monkeypatch, httpserver):
    """AC-213."""
    _setup(monkeypatch, httpserver, [ROW, ROW, {"id": "old"}])
    assert router_models() == [
        {
            "id": "same",
            "source": "router",
            "identity": KEY,
            "display_name": "Qwen",
            "quant": "Q8",
            "engine": "splash",
            "runtime": "splash",
        },
        {"id": "old", "source": "router"},
    ]


def test_public_model_response(monkeypatch, httpserver):
    """AC-214."""
    _setup(monkeypatch, httpserver, [ROW])
    data = TestClient(app).get("/api/v1/models").json()
    (row,) = data["models"]
    assert row["source"] == "router"
    for k in ("identity", "display_name", "quant", "engine", "runtime"):
        assert row[k] == ROW[k]


def test_stream_sends_identity_header(monkeypatch, httpserver):
    """AC-215."""
    url = _setup(monkeypatch, httpserver, [ROW])
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        BODY, content_type="text/event-stream"
    )
    events = list(
        stream_reply("hi", endpoint_override=url, model="same", model_identity=KEY)
    )
    assert ("token", "hello") in events
    req = httpserver.log[-1][0]
    assert req.headers[HEAD] == KEY
    assert KEY not in req.get_data(as_text=True)


def test_chat_matching_pin(monkeypatch, httpserver):
    """AC-216."""
    _setup(monkeypatch, httpserver, [ROW])
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        BODY, content_type="text/event-stream"
    )
    response = TestClient(app).post(
        "/api/v1/chat", json={"message": "hi", "model": "same", "model_identity": KEY}
    )
    assert "hello" in response.text
    posts = [req for req, _ in httpserver.log if req.method == "POST"]
    assert len(posts) == 1
    assert posts[0].path == "/v1/chat/completions"
    assert posts[0].headers[HEAD] == KEY


def test_never_fall_back_or_send_stale_selection(monkeypatch, httpserver):
    """AC-217."""
    _setup(monkeypatch, httpserver, [ROW, {"id": "legacy"}])
    client = TestClient(app)
    for model, pin in [
        ("gone", KEY),
        ("same", "b" * 64),
        ("legacy", KEY),
        ("same", ""),
    ]:
        response = client.post(
            "/api/v1/chat",
            json={"message": "hello", "model": model, "model_identity": pin},
        )
        assert response.status_code == 409
        assert response.json()["detail"] == "model_changed"
    assert not [req for req, _ in httpserver.log if req.method == "POST"]


def test_changed_after_probe(monkeypatch, httpserver):
    """AC-218."""
    _setup(monkeypatch, httpserver, [ROW])
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_json(
        {"detail": "model_changed"}, status=409
    )
    response = TestClient(app).post(
        "/api/v1/chat", json={"message": "hi", "model": "same", "model_identity": KEY}
    )
    assert "event: error" in response.text
    assert "Model unavailable" in response.text
    assert "event: done" not in response.text
    assert len([req for req, _ in httpserver.log if req.method == "POST"]) == 1
