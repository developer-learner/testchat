"""Regression oracles for the 2026-09-23 direct fixes (AC-205, AC-206).

The fixes landed directly (D-132) without tests, because tests can only enter
through a freeze (INV-1). These pin them: a chat request's blocking pre-stream
checks must not stall the server, and a chunk without choices must not end a
reply. (AC-207, the script-model RAM readout, is retired with the local loader
in v129.)
"""
import json
import threading
import time

from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer

import src.services.llm as llm_mod
import src.services.models as models_mod
from src.main import app
from src.services.llm import stream_reply


# AC-205 — other requests keep being served while a chat waits on its checks.
# v129: the pre-stream check is the router (Vortex) readiness probe; the
# script-model loaded-check it used to exercise is retired with the loader.
def test_chat_precheck_does_not_stall_other_requests(monkeypatch) -> None:
    entered = threading.Event()
    release = threading.Event()

    def slow_router_check(model_id: str) -> bool:
        entered.set()
        release.wait(timeout=10)
        return False

    def fake_stream_reply(message, history=(), endpoint_override=None, model=None):
        yield ("token", "ok")
        yield ("done",)

    monkeypatch.setattr(models_mod, "is_router_configured", lambda: True)
    monkeypatch.setattr(models_mod, "is_router_model", slow_router_check)
    monkeypatch.setattr(llm_mod, "stream_reply", fake_stream_reply)

    with TestClient(app) as client:
        chat_result: dict[str, int] = {}

        def send_chat() -> None:
            response = client.post(
                "/api/v1/chat", json={"message": "hi", "model": "some-router-model"}
            )
            chat_result["status"] = response.status_code

        worker = threading.Thread(target=send_chat)
        worker.start()
        assert entered.wait(timeout=10), "chat never reached its pre-stream check"

        started = time.monotonic()
        settings = client.get("/api/v1/settings")
        elapsed = time.monotonic() - started

        release.set()
        worker.join(timeout=10)

    assert settings.status_code == 200
    assert elapsed < 2.0, f"settings waited {elapsed:.2f}s behind a blocked chat check"
    assert chat_result["status"] == 200



# AC-206 — a chunk with no choices is skipped; the reply completes.
def test_stream_skips_a_chunk_without_choices(monkeypatch, httpserver: HTTPServer) -> None:
    body = (
        f'data: {json.dumps({"choices": [{"delta": {"content": "Hello"}}]})}\n\n'
        f'data: {json.dumps({"choices": [], "usage": {"total_tokens": 3}})}\n\n'
        f'data: {json.dumps({"choices": [{"delta": {"content": " world"}}]})}\n\n'
        "data: [DONE]\n\n"
    )
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_data(
        body, content_type="text/event-stream"
    )
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")

    items = list(stream_reply("hi", []))

    tokens = "".join(item[1] for item in items if item[0] == "token")
    assert tokens == "Hello world"
    assert not [item for item in items if item[0] == "error"]
    assert items[-1][0] == "done"


