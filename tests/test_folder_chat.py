"""Chat with a connected folder, alone and with neighbouring features (AC-275..AC-281).

Surface gate (INV-4): src.main:app only. The LLM stub replays the tool-call
stream shape in captures/vortex-tool-calls.txt; Tavily shares its server.
"""
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pytest_httpserver import HTTPServer
from werkzeug import Response

from src.main import app

CLIENT = TestClient(app)


def _chunk(delta: dict) -> str:
    return "data: " + json.dumps({"choices": [{"index": 0, "delta": delta}]}) + "\n\n"


def _call_stream(calls: list[tuple[str, dict]]) -> str:
    """Id and name first, then the arguments a few characters at a time."""
    out = _chunk({"role": "assistant", "content": ""})
    for n, (name, args) in enumerate(calls):
        text = json.dumps(args)
        out += _chunk({"tool_calls": [
            {"index": n, "id": f"call_{n}", "type": "function", "function": {"name": name}}]})
        for at in range(0, len(text), 5):
            out += _chunk({"tool_calls": [{"index": n, "function": {"arguments": text[at:at + 5]}}]})
    return out + "data: [DONE]\n\n"


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "house"
    root.mkdir()
    (root / "lease.txt").write_text("Monthly rent is 1840")
    (root / "notes.txt").write_text("Boiler visit on 14 March")
    Image.new("RGB", (300, 200), "red").save(root / "meter.png")
    return root


@pytest.fixture
def model(monkeypatch, httpserver: HTTPServer):
    """model(turns) scripts the replies; the return value collects requests."""
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("VISION_MODELS", "test-model")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))
    httpserver.expect_request("/search", method="POST").respond_with_json({
        "query": "q", "follow_up_questions": None, "answer": None, "images": [],
        "results": [{"url": "https://example.org/one", "title": "One",
                     "content": "first fact", "score": 0.9, "raw_content": None}],
        "response_time": 0.5, "request_id": "test",
    })

    def script(turns: list) -> list[dict]:
        requests: list[dict] = []

        def reply(request) -> Response:
            sent = json.loads(request.data)
            if "SEARCH:" in str(sent["messages"][-1]["content"]):  # asks what to search the web for
                return Response(_chunk({"content": "no idea"}) + "data: [DONE]\n\n", content_type="text/event-stream")
            requests.append(sent)
            turn = turns[min(len(requests), len(turns)) - 1]
            text = _chunk({"content": turn}) + "data: [DONE]\n\n" if isinstance(turn, str) else _call_stream(turn)
            return Response(text, content_type="text/event-stream")

        httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(reply)
        return requests

    return script


def _ask(message: str, **more) -> list[tuple[str, dict]]:
    body = CLIENT.post("/api/v1/chat", json={"message": message, "model": "test-model", **more}).text
    events = []
    for block in body.strip().split("\n\n"):
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


def test_model_looks_things_up_then_answers(folder, model):
    """AC-275, AC-276."""
    requests = model([
        [("search", {"text": "rent"}), ("read_file", {"path": "notes.txt"})],
        "It is 1840.",
    ])
    events = _ask("What is the rent?", folder=str(folder))
    assert events == [
        ("step", {"label": "Searched for “rent”"}),
        ("step", {"label": "Read notes.txt"}),
        ("token", {"content": "It is 1840."}),
        ("done", {}),
    ]
    assert {t["function"]["name"] for t in requests[0]["tools"]} == {"list_files", "search", "read_file"}
    assert "house" in requests[0]["messages"][-1]["content"]
    asked, first, second = requests[1]["messages"][-3:]
    assert [c["id"] for c in asked["tool_calls"]] == ["call_0", "call_1"]
    assert json.loads(asked["tool_calls"][1]["function"]["arguments"]) == {"path": "notes.txt"}
    assert first["tool_call_id"] == "call_0" and "lease.txt: Monthly rent is 1840" in first["content"]
    assert second["tool_call_id"] == "call_1" and "14 March" in second["content"]


def test_chat_without_a_folder_is_unchanged(model):
    """AC-277."""
    requests = model(["Hello."])
    assert _ask("Hi") == [("token", {"content": "Hello."}), ("done", {})]
    assert "tools" not in requests[0]
    assert requests[0]["messages"][-1] == {"role": "user", "content": "Hi"}


def test_folder_with_web_documents_and_history(folder, model, httpserver):
    """AC-278: without a query from the model, the typed question alone is searched."""
    requests = model([[("read_file", {"path": "lease.txt"})], "Done."])
    events = _ask(
        "Compare them", folder=str(folder), web=True,
        documents=[{"name": "plan.txt", "text": "Sky-92"}],
        history=[{"role": "user", "content": "earlier question"},
                 {"role": "assistant", "content": "earlier answer"}],
    )
    assert [name for name, _ in events] == ["sources", "step", "token", "done"]
    for sent in requests:
        text = str(sent["messages"])
        for part in ("earlier answer", "first fact", "Sky-92", "Compare them"):
            assert text.count(part) == 1, part
    assert "Monthly rent is 1840" in requests[1]["messages"][-1]["content"]
    searches = [e[0] for e in httpserver.log if e[0].path == "/search"]
    assert len(searches) == 1
    assert json.loads(searches[0].data)["query"] == "Compare them"


def test_picture_is_shown_to_the_model(folder, model):
    """AC-279."""
    requests = model([[("read_file", {"path": "meter.png"})], "Red."])
    _ask("What is in the picture?", folder=str(folder))
    answer, shown = requests[1]["messages"][-2:]
    assert answer["role"] == "tool" and shown["role"] == "user"
    assert "meter.png" in shown["content"][0]["text"]
    assert shown["content"][1]["image_url"]["url"].startswith("data:image/")


def test_missing_folder_is_reported_before_the_model(folder, model):
    """AC-280."""
    requests = model(["never"])
    gone = str(folder / "moved")
    assert _ask("Hi", folder=gone) == [("error", {"message": f"Folder not found: {gone}"})]
    assert requests == []


def test_endless_lookups_stop_with_a_message(folder, model):
    """AC-281."""
    (folder / "big.txt").write_text("x" * 400_000)
    requests = model([[("read_file", {"path": "big.txt"})]])
    events = _ask("Keep going", folder=str(folder))
    assert events[-1] == (
        "error", {"message": "This question needed too many files. Ask something narrower."})
    assert len(requests) <= 25
    assert len(str(requests[-1]["messages"])) < 200_000
    assert "Reading limit reached" in requests[-1]["messages"][-1]["content"]


def test_bad_arguments_are_returned_to_the_model(folder, model, httpserver):
    """AC-275: a malformed lookup is corrected, not fatal."""
    requests = model([[("read_file", {})], [("nonsense", {"path": "x"})], "Sorry."])
    events = _ask("Hi", folder=str(folder))
    assert events[-2:] == [("token", {"content": "Sorry."}), ("done", {})]
    assert "Could not do that" in requests[1]["messages"][-1]["content"]
    assert "no tool named nonsense" in requests[2]["messages"][-1]["content"]


def test_folder_and_steps_are_saved_with_the_chat(folder, monkeypatch, tmp_path):
    """AC-282."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    thread = {
        "id": 7, "title": "House", "model": "", "locked": False, "folder": str(folder),
        "messages": [{"role": "user", "content": "q", "ts": 1},
                     {"role": "assistant", "content": "a", "ts": 2, "model": "m", "steps": ["Read lease.txt"]}],
    }
    assert CLIENT.put("/api/v1/threads/7", json={"revision": 0, "thread": thread}).status_code == 200
    saved = CLIENT.get("/api/v1/threads").json()["threads"][0]
    assert saved["folder"] == str(folder)
    assert saved["messages"][1]["steps"] == ["Read lease.txt"]
