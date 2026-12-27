"""Pictures drawn by a local picture model (AC-341..AC-351), server side.

The drawing command is a stand-in that writes a tiny PNG, notes how it was
called, and misbehaves when the prompt says so.
"""
import json
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

import src.api.status as status_mod
import src.services.llm as llm_mod
import src.services.pictures as pictures_mod
from src.main import app

COMMAND = f"""#!{sys.executable}
import base64, json, os, sys, time
args = sys.argv[1:]
prompt = next(a for a in args if a.startswith("--prompt="))[9:]
here = os.path.dirname(os.path.abspath(__file__))
def note(word):
    with open(os.path.join(here, "calls"), "a") as f:
        f.write(json.dumps([word, prompt, args, os.environ.get("HF_HUB_OFFLINE"), os.getpid()]) + "\\n")
note("start")
if "SLOW" in prompt:
    time.sleep(60)
if "SHORT" in prompt:
    time.sleep(0.4)
if "BROKEN" in prompt:
    sys.exit(3)
png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
if "NOFILE" not in prompt:
    with open(args[args.index("--output") + 1], "wb") as f:
        f.write(base64.b64decode(png))
note("end")
"""


@pytest.fixture
def mac(tmp_path, monkeypatch):
    """A Mac with both picture commands installed and plenty of free memory."""
    commands = tmp_path / "bin"
    commands.mkdir()
    for name in ("mflux-generate-z-image-turbo", "mflux-generate-qwen-2.1"):
        (commands / name).write_text(COMMAND)
        (commands / name).chmod(0o755)
    monkeypatch.setenv("MFLUX_BIN", str(commands))
    monkeypatch.setenv("IMAGE_MODELS", "z-image-turbo, qwen-image-2.1")
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "data" / "threads.json"))
    monkeypatch.setenv("LLM_ENDPOINT", "")
    monkeypatch.delenv("VORTEX_URL", raising=False)
    monkeypatch.setattr(status_mod, "_ram_totals", lambda: (20.0, 128.0))
    return tmp_path


@pytest.fixture
def client(mac):
    return TestClient(app)


def _calls(mac) -> list[list]:
    log = mac / "bin" / "calls"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def _files(mac) -> list[str]:
    folder = mac / "data" / "pictures"
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def _ask(client, message: str, model: str = "z-image-turbo", **more) -> list[tuple[str, dict]]:
    reply = client.post("/api/v1/chat", json={"message": message, "model": model, **more})
    assert reply.status_code == 200
    frames = [f.split("\n") for f in reply.text.strip().split("\n\n") if f]
    return [(f[0].removeprefix("event: "), json.loads(f[1].removeprefix("data: "))) for f in frames]


def test_models_are_listed_only_when_named_and_installed(client, mac, monkeypatch):
    """AC-341."""
    def listed() -> list[tuple]:
        return [(m["id"], m["source"], m["display_name"]) for m in client.get("/api/v1/models").json()["models"]]

    z, qwen = ("z-image-turbo", "image", "Z-Image Turbo"), ("qwen-image-2.1", "image", "Qwen-Image-2.1")
    assert listed() == [z, qwen]
    monkeypatch.setenv("IMAGE_MODELS", "qwen-image-2.1,unknown-model")
    assert listed() == [qwen]
    (mac / "bin" / "mflux-generate-qwen-2.1").unlink()
    assert listed() == []
    monkeypatch.delenv("IMAGE_MODELS")
    assert listed() == []


@pytest.mark.parametrize("model", ["z-image-turbo", "qwen-image-2.1"])
def test_a_message_becomes_a_picture(client, mac, model):
    """AC-342: drawn on this Mac from the message alone, then served."""
    events = _ask(client, "--a harbour, 'OPEN LATE'", model, web=True, folder="/nowhere")
    assert [name for name, _ in events] == ["picture", "done"]
    picture_id = events[0][1]["id"]
    assert _files(mac) == [f"{picture_id}.png"]
    started = _calls(mac)[0]
    assert started[1] == "--a harbour, 'OPEN LATE'"
    assert started[3] == "1", "the command may not go online"
    served = client.get(f"/api/v1/pictures/{picture_id}")
    assert served.headers["content-type"] == "image/png"
    assert served.content.startswith(b"\x89PNG")


def test_a_chat_model_is_not_asked(client, monkeypatch):
    """AC-342."""
    def refuse(*args, **kwargs):
        raise AssertionError("a chat model was asked")

    monkeypatch.setattr(llm_mod, "stream_reply", refuse)
    assert _ask(client, "a fox")[-1] == ("done", {})


@pytest.mark.parametrize("message", ["BROKEN", "NOFILE"])
def test_a_failed_drawing_says_so_and_leaves_nothing(client, mac, message):
    """AC-344."""
    assert _ask(client, message) == [
        ("error", {"message": "The picture could not be drawn. Please try again."})
    ]
    assert _files(mac) == []


@pytest.mark.parametrize(
    "model, name, needs, free",
    [("z-image-turbo", "Z-Image Turbo", 16, 9), ("qwen-image-2.1", "Qwen-Image-2.1", 26, 25)],
)
def test_too_little_memory_is_said_before_drawing(client, mac, monkeypatch, model, name, needs, free):
    """AC-344."""
    monkeypatch.setattr(status_mod, "_ram_totals", lambda: (128.0 - free, 128.0))
    ((event, data),) = _ask(client, "a fox", model)
    assert event == "error"
    assert data["message"] == (
        f"{name} needs about {needs} GB of free memory and {free} GB is free. "
        "Unload a model in Vortex and try again."
    )
    assert _calls(mac) == []


def test_unknown_memory_does_not_stop_a_drawing(client, monkeypatch):
    """AC-344: 0 means it could not be measured."""
    monkeypatch.setattr(status_mod, "_ram_totals", lambda: (0.0, 0.0))
    assert _ask(client, "a fox")[-1] == ("done", {})


def test_pictures_are_drawn_one_at_a_time(client, mac):
    """AC-345."""
    askers = [threading.Thread(target=_ask, args=(client, f"SHORT {n}")) for n in range(3)]
    for asker in askers:
        asker.start()
    for asker in askers:
        asker.join(timeout=30)
    assert [call[0] for call in _calls(mac)] == ["start", "end"] * 3
    assert len(_files(mac)) == 3


def test_stopping_ends_the_drawing(mac):
    """AC-343: also while waiting for another drawing."""
    began = time.monotonic()

    def stopped() -> bool:
        return bool(_calls(mac))

    waiting: list = []
    first = threading.Thread(
        target=lambda: waiting.append(pictures_mod.draw("SLOW one", "z-image-turbo", stopped, lambda: None))
    )
    first.start()
    second = pictures_mod.draw("SLOW two", "z-image-turbo", stopped, lambda: None)
    first.join(timeout=30)
    assert [second, *waiting] == [None, None]
    assert time.monotonic() - began < 20, "the command was left to finish"
    assert _files(mac) == []


def test_only_drawn_pictures_are_served(client, mac):
    """AC-351."""
    (mac / "data" / "pictures").mkdir(parents=True)
    (mac / "data" / "threads.json").write_text("{}")
    (mac / "data" / "pictures" / "notes.png").write_text("private")
    for name in ("notes", "..%2Fthreads.json", "0" * 32, "A" * 32):
        assert client.get(f"/api/v1/pictures/{name}").status_code == 404


def test_a_picture_is_saved_with_its_chat(client):
    """AC-342: on the reply and on its other answers; a bad name is refused."""
    def thread(name: str) -> dict:
        drawn = {"role": "assistant", "content": "[Picture: a fox]", "picture": name}
        drawn["others"] = [{"content": "[Picture: a fox]", "picture": "b" * 32}]
        messages = [{"role": "user", "content": "a fox"}, drawn]
        return {"revision": 0, "thread": {"id": 1, "title": "a fox", "messages": messages}}

    assert client.put("/api/v1/threads/1", json=thread("a" * 32)).status_code == 200
    kept = client.get("/api/v1/threads").json()["threads"][0]["messages"][1]
    assert kept["picture"] == "a" * 32
    assert kept["others"][0]["picture"] == "b" * 32
    assert client.put("/api/v1/threads/1", json=thread("../secret")).status_code == 422
