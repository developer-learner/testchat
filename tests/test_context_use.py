"""How much of the model's context a chat uses, from server to browser (AC-296..AC-298, AC-305).

Surface gate (INV-4): src.main:app only. One stub plays Vortex: ready models,
the catalog that holds each model's context size, and the chat stream, whose
token counts arrive in a trailing chunk without choices.
"""
import json

import pytest
from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug import Response

from src.main import app

CLIENT = TestClient(app)
COUNTS = {"prompt_tokens": 3000, "completion_tokens": 67}


def _data(payload: dict) -> str:
    return "data: " + json.dumps(payload) + "\n\n"


def _delta(delta: dict) -> str:
    return _data({"choices": [{"index": 0, "delta": delta}]})


def _answer(*counts: dict) -> str:
    """One reply, with a trailing chunk for each set of counts."""
    return _delta({"content": "Seven."}) + "".join(
        _data({"choices": [], "usage": c}) for c in counts) + "data: [DONE]\n\n"


@pytest.fixture
def vortex(monkeypatch, httpserver: HTTPServer):
    """vortex(replies, catalog) scripts the server; returns the chat requests."""
    monkeypatch.setenv("VORTEX_URL", httpserver.url_for("/").rstrip("/"))
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))
    httpserver.expect_request("/v1/models").respond_with_json(
        {"object": "list", "data": [{"id": "big-model", "object": "model"}]})
    httpserver.expect_request("/search", method="POST").respond_with_json({
        "query": "q", "follow_up_questions": None, "answer": None, "images": [],
        "results": [{"url": "https://example.org/one", "title": "One",
                     "content": "first fact", "score": 0.9, "raw_content": None}],
        "response_time": 0.5, "request_id": "test",
    })

    def script(replies: list[str], catalog: dict | None = None) -> list[dict]:
        requests: list[dict] = []

        def reply(request) -> Response:
            sent = json.loads(request.data)
            if "SEARCH:" in str(sent["messages"][-1]["content"]):  # asks what to search the web for
                return Response(_answer({"prompt_tokens": 9, "completion_tokens": 1}), content_type="text/event-stream")
            requests.append(sent)
            return Response(replies[len(requests) - 1], content_type="text/event-stream")

        httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(reply)
        if catalog is not None:
            httpserver.expect_request("/api/catalog").respond_with_json(catalog)
        return requests

    return script


def _catalog(size: int | None) -> dict:
    return {"entries": [{"public_id": "other-model", "ctx_size": 4096},
                        {"public_id": "big-model", "ctx_size": size}]}


def _ask(**more) -> list[tuple[str, dict]]:
    body = CLIENT.post("/api/v1/chat", json={"message": "When?", "model": "big-model", **more}).text
    events = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def test_reply_reports_context_used_and_size(vortex):
    """AC-296: a server may repeat its counts; the last ones hold."""
    requests = vortex([_answer({"prompt_tokens": 3000, "completion_tokens": 1}, COUNTS)], _catalog(131072))
    assert _ask() == [
        ("token", {"content": "Seven."}),
        ("usage", {"used": 3067, "max": 131072}),
        ("done", {}),
    ]
    assert requests[0]["stream_options"] == {"include_usage": True}


@pytest.mark.parametrize("catalog", [None, _catalog(None), {"entries": []}, {"unexpected": 1}])
def test_unknown_context_size_still_reports_the_count(vortex, catalog):
    """AC-297."""
    vortex([_answer(COUNTS)], catalog)
    assert _ask() == [
        ("token", {"content": "Seven."}),
        ("usage", {"used": 3067, "max": None}),
        ("done", {}),
    ]


def test_model_outside_vortex_has_no_known_size(vortex):
    """AC-297."""
    vortex([_answer(COUNTS)], _catalog(131072))
    assert ("usage", {"used": 3067, "max": None}) in _ask(model="local-model")


@pytest.mark.parametrize("counts", [(), ({"prompt_tokens": 3000},)])
def test_reply_without_counts_reports_nothing(vortex, counts):
    """AC-297."""
    vortex([_answer(*counts)], _catalog(131072))
    assert _ask() == [("token", {"content": "Seven."}), ("done", {})]


def test_count_with_folder_web_documents_and_history(vortex, tmp_path):
    """AC-298: one lookup, then the answer; each request reports its own counts."""
    (tmp_path / "lease.txt").write_text("Monthly rent is 1840")
    call = {"index": 0, "id": "call_0", "type": "function",
            "function": {"name": "read_file", "arguments": '{"path": "lease.txt"}'}}
    lookup = _delta({"tool_calls": [call]}) + _data(
        {"choices": [], "usage": {"prompt_tokens": 500, "completion_tokens": 6}}) + "data: [DONE]\n\n"
    requests = vortex([lookup, _answer(COUNTS)], _catalog(131072))
    events = _ask(
        folder=str(tmp_path), web=True, documents=[{"name": "plan.txt", "text": "Sky-92"}],
        history=[{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"}])
    assert len(requests) == 2
    assert [name for name, _ in events if name in ("sources", "step", "token", "done")] == [
        "sources", "step", "token", "done"]
    assert [data for name, data in events if name == "usage"][-1] == {"used": 3067, "max": 131072}


def test_count_with_web_search_and_documents(vortex):
    """AC-298."""
    vortex([_answer(COUNTS)], _catalog(131072))
    events = _ask(web=True, documents=[{"name": "plan.txt", "text": "Sky-92"}])
    assert [name for name, _ in events] == ["sources", "token", "usage", "done"]
    assert events[2][1] == {"used": 3067, "max": 131072}


def _sizes() -> dict:
    reply = CLIENT.get("/api/v1/context-sizes")
    assert reply.status_code == 200
    return reply.json()


def test_sizes_list_only_models_with_a_known_size(vortex):
    """AC-305."""
    vortex([], {"entries": [{"public_id": "big-model", "ctx_size": 131072},
                            {"public_id": "unsized-model", "ctx_size": None},
                            {"public_id": "zero-model", "ctx_size": 0},
                            {"public_id": "bare-model"}]})
    assert _sizes() == {"sizes": {"big-model": 131072}}


@pytest.mark.parametrize("catalog", [None, {"unexpected": 1}])
def test_sizes_are_empty_when_vortex_cannot_say(vortex, catalog):
    """AC-305."""
    vortex([], catalog)
    assert _sizes() == {"sizes": {}}


def test_sizes_are_empty_without_vortex(monkeypatch):
    """AC-305."""
    monkeypatch.setenv("VORTEX_URL", "")
    assert _sizes() == {"sizes": {}}
