"""Saving new files in a connected folder (AC-352..AC-360).

Surface gate (INV-4): src.main:app only. The LLM stub replays the tool-call
stream shape in captures/vortex-tool-calls.txt.
"""
import json
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug import Response

from src.main import app

CLIENT = TestClient(app)


def _chunk(delta: dict) -> str:
    return "data: " + json.dumps({"choices": [{"index": 0, "delta": delta}]}) + "\n\n"


def _call_stream(calls: list[tuple[str, dict]]) -> str:
    out = _chunk({"role": "assistant", "content": ""})
    for n, (name, args) in enumerate(calls):
        out += _chunk({"tool_calls": [
            {"index": n, "id": f"call_{n}", "type": "function", "function": {"name": name}}]})
        out += _chunk({"tool_calls": [{"index": n, "function": {"arguments": json.dumps(args)}}]})
    return out + "data: [DONE]\n\n"


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "house"
    root.mkdir()
    (root / "lease.txt").write_text("Monthly rent is 1840")
    return root


@pytest.fixture
def log(tmp_path):
    return tmp_path / "state" / "written-files.jsonl"


@pytest.fixture
def ask(monkeypatch, httpserver: HTTPServer, folder, log):
    """ask(turns) sends one question and returns (steps, requests to the model)."""
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("TESTCHAT_DATA", str(log.with_name("threads.json")))

    def send(turns: list, **more) -> tuple[list[str], list[dict]]:
        requests: list[dict] = []

        def reply(request) -> Response:
            requests.append(json.loads(request.data))
            turn = turns[min(len(requests), len(turns)) - 1]
            text = _chunk({"content": turn}) + "data: [DONE]\n\n" if isinstance(turn, str) else _call_stream(turn)
            return Response(text, content_type="text/event-stream")

        httpserver.clear()
        httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(reply)
        body = {"message": "Write it up", "model": "test-model", "folder": str(folder), "folder_write": True, **more}
        lines = CLIENT.post("/api/v1/chat", json=body).text.split("\n")
        steps = [json.loads(lines[n + 1].removeprefix("data: "))["label"]
                 for n, line in enumerate(lines) if line == "event: step"]
        return steps, requests

    return send


def _save(path: str, text: object = "Hello") -> tuple[str, dict]:
    return "save_file", {"path": path, "text": text}


def _files(folder) -> set[str]:
    return {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}


def _signature() -> list[str]:
    """Today's line; also yesterday's, for a run across midnight."""
    now = datetime.now()
    return [f"Written by test-model in Testchat, {d:%d %B %Y}" for d in (now, now - timedelta(days=1))]


def test_a_new_file_is_saved_and_the_model_told(folder, ask):
    """AC-352."""
    steps, requests = ask([[_save("notes/report.md", "# Rent\n\nIt is 1840.")], "Done."])
    assert steps == ["Saved to house/notes/report.md"]
    assert (folder / "notes" / "report.md").read_text().startswith("# Rent\n\nIt is 1840.\n")
    assert "Saved as notes/report.md" in requests[1]["messages"][-1]["content"]
    assert "save_file" in {t["function"]["name"] for t in requests[0]["tools"]}


@pytest.mark.parametrize("setting", [{"folder_write": False}, {"folder_write": None}])
def test_nothing_is_saved_until_the_user_allows_it(folder, ask, setting):
    """AC-353: also when the model tries a tool it was not offered."""
    before = _files(folder)
    if setting["folder_write"] is None:
        steps, requests = ask([[("list_files", {"path": ""})], "Done."], folder_write=False)
        assert "Read only" in requests[0]["messages"][-1]["content"]
    else:
        steps, requests = ask([[_save("report.md")], "Done."], **setting)
        assert steps == ["Could not save report.md: saving is off for this chat"]
    assert "save_file" not in {t["function"]["name"] for t in requests[0]["tools"]}
    assert _files(folder) == before


def test_an_existing_file_is_never_changed(folder, ask):
    """AC-354."""
    steps, requests = ask([[_save("lease.txt", "one"), _save("lease.txt", "two")], "Done."])
    assert steps == ["Saved to house/lease-2.txt", "Saved to house/lease-3.txt"]
    assert (folder / "lease.txt").read_text() == "Monthly rent is 1840"
    assert (folder / "lease-3.txt").read_text().startswith("two")
    assert "lease.txt was already there" in requests[1]["messages"][-1]["content"]


def test_nothing_is_saved_outside_the_folder(folder, ask):
    """AC-355."""
    (folder / "linkdir").symlink_to(folder.parent, target_is_directory=True)
    (folder / "link.txt").symlink_to(folder.parent / "elsewhere.txt")
    outside = {p.name for p in folder.parent.iterdir()}
    names = ["../out.md", str(folder.parent / "out.md"), "linkdir/out.md", "link.txt"]
    steps, _ = ask([[_save(n) for n in names], "Done."])
    assert len(steps) == 4 and all(s.startswith("Could not save") for s in steps)
    assert {p.name for p in folder.parent.iterdir()} - {"state"} == outside
    assert _files(folder) == {"lease.txt"}


@pytest.mark.parametrize("name", [
    ".hidden.md", ".git/notes.md", "passwords.txt", "run.command", "report.docx", "noending", "", "a\u0000b.md",
])
def test_unsafe_and_unusable_names_are_refused_with_a_reason(folder, ask, name):
    """AC-355."""
    steps, requests = ask([[_save(name)], "Done."])
    assert len(steps) == 1 and steps[0].startswith("Could not save") and ": " in steps[0]
    assert "Not saved: " in requests[1]["messages"][-1]["content"]
    assert _files(folder) == {"lease.txt"}


def test_empty_and_huge_files_are_refused(folder, ask):
    """AC-356."""
    steps, _ = ask([[_save("a.md", "  "), _save("b.md", None), _save("c.txt", "x" * 1_000_001)], "Done."])
    assert [s.split(": ")[1] for s in steps] == [
        "the file would be empty", "the file would be empty", "the file is over 1 MB"]
    assert _files(folder) == {"lease.txt"}


def test_at_most_twenty_files_for_one_question(folder, ask):
    """AC-356."""
    steps, _ = ask([[_save(f"n{n}.txt") for n in range(22)], "Done."])
    assert sum(s.startswith("Saved to") for s in steps) == 20
    assert "20 files is the most" in steps[-1]
    assert len(_files(folder)) == 21


def test_notes_and_pages_name_the_model(folder, ask):
    """AC-357."""
    ask([[_save("a.md"), _save("b.txt"), _save("c.html", "<p>Hi</p>")], "Done."])
    for name in ("a.md", "b.txt", "c.html"):
        last = (folder / name).read_text().rstrip().split("\n")[-1]
        assert any(line in last for line in _signature()), name
    assert last.startswith("<!--") and last.endswith("-->")


def test_data_and_code_are_saved_exactly(folder, ask):
    """AC-357: an extra line would break them. A model may send JSON as an object."""
    ask([[_save("a.csv", "x,y\n1,2"), _save("b.py", "print(1)\n"), _save("c.json", {"rent": 1840})], "Done."])
    assert (folder / "a.csv").read_text() == "x,y\n1,2"
    assert (folder / "b.py").read_text() == "print(1)\n"
    assert json.loads((folder / "c.json").read_text()) == {"rent": 1840}


def test_every_saved_file_is_in_the_record(folder, ask, log):
    """AC-358."""
    ask([[_save("a.csv"), _save("../no.md")], "Done."], chat=7)
    ask([[_save("a.csv")], "Done."], chat=8)
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [(r["file"], r["chat"]) for r in rows] == [
        (str(folder / "a.csv"), 7), (str(folder / "a-2.csv"), 8)]
    assert rows[0]["model"] == "test-model" and rows[0]["question"] == "Write it up"
    assert abs(datetime.now().astimezone() - datetime.fromisoformat(rows[0]["time"])) < timedelta(minutes=5)


def test_a_file_that_cannot_be_recorded_is_not_kept(folder, ask, log):
    """AC-359."""
    log.mkdir(parents=True)
    steps, _ = ask([[_save("report.md")], "Done."])
    assert steps == ["Could not save report.md: Is a directory"]
    assert _files(folder) == {"lease.txt"}


def test_a_report_can_be_saved_after_much_reading(folder, ask):
    """AC-360."""
    (folder / "big.txt").write_text("x" * 400_000)
    read = [("read_file", {"path": "big.txt", "start": n * 12_000}) for n in range(14)]
    steps, requests = ask([read, [_save("report.md")], "Done."])
    assert "Reading limit reached" in requests[1]["messages"][-1]["content"]
    assert steps[-1] == "Saved to house/report.md"


def test_the_permission_is_kept_with_the_chat(folder, monkeypatch, tmp_path):
    """AC-361."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    thread = {"id": 7, "title": "House", "messages": [], "folder": str(folder), "folder_write": True}
    assert CLIENT.put("/api/v1/threads/7", json={"revision": 0, "thread": thread}).status_code == 200
    assert CLIENT.get("/api/v1/threads").json()["threads"][0]["folder_write"] is True
