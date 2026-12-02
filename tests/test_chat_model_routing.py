"""
Oracle for model-based routing on POST /api/v1/chat.
v129: the nemotron / script-model routing cases (M5 AC-9..AC-12) are retired
with the local loader; router routing lives in tests/test_router_route.py.
Observes ONLY contracts.entry_points (src.main:app, src.services.llm:stream_reply,
src.services.models:*) and contracts.routes (POST /api/v1/chat).
"""

import pytest
from fastapi.testclient import TestClient

from src.main import app
import src.services.llm as llm_mod


@pytest.fixture
def client():
    return TestClient(app)


def test_chat_routes_to_lmstudio_and_passes_model(client, monkeypatch):
    captured = {}

    def fake_stream_reply(message, history=(), endpoint_override=None, model=None):
        captured["endpoint_override"] = endpoint_override
        captured["model"] = model
        yield ("token", "hi")
        yield ("done",)

    monkeypatch.setattr(llm_mod, "stream_reply", fake_stream_reply)

    resp = client.post("/api/v1/chat", json={"message": "hello"})
    assert resp.status_code == 200
    assert captured["endpoint_override"] is None
    assert captured["model"] is None

    captured.clear()
    resp2 = client.post(
        "/api/v1/chat", json={"message": "hello", "model": "qwen/qwen3.6-27b"}
    )
    assert resp2.status_code == 200
    assert captured["endpoint_override"] is None
    assert captured["model"] == "qwen/qwen3.6-27b"


def test_chat_invalid_model_type_is_422(client):
    resp = client.post("/api/v1/chat", json={"message": "hello", "model": 123})
    assert resp.status_code == 422


