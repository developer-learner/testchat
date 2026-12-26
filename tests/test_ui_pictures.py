"""Pictures in the chat page (AC-341..AC-350), with stand-in drawing commands."""
import contextlib
import os
import socket
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

REPO_ROOT = Path(__file__).resolve().parent.parent

COMMAND = f"""#!{sys.executable}
import base64, os, signal, sys
args = sys.argv[1:]
prompt = next(a for a in args if a.startswith("--prompt="))[9:]
if "SLOW" in prompt:
    open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "slow-" + str(os.getpid())), "w").close()
    signal.alarm(60)
    signal.pause()
if "BROKEN" in prompt:
    sys.exit(3)
png = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
with open(args[args.index("--output") + 1], "wb") as f:
    f.write(base64.b64decode(png))
"""


def _wait_until_up(proc: subprocess.Popen, url: str) -> None:
    for _ in range(100):
        try:
            urllib.request.urlopen(url, timeout=1).close()
            return
        except OSError:
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=0.1)
    raise RuntimeError("the app never became ready")


@pytest.fixture(scope="module")
def app_data_path():
    return Path(tempfile.mkdtemp(prefix="testchat-pictures-")) / "threads.json"


@pytest.fixture(scope="module")
def commands():
    folder = Path(tempfile.mkdtemp(prefix="testchat-mflux-"))
    for name in ("mflux-generate-z-image-turbo", "mflux-generate-qwen-2.1"):
        (folder / name).write_text(COMMAND)
        (folder / name).chmod(0o755)
    return folder


@pytest.fixture(scope="module")
def app_url(llm_stub, app_data_path, commands):
    """An app of its own: the shared one has no picture models."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {
        **os.environ,
        "LLM_ENDPOINT": f"{llm_stub}/v1/chat/completions",
        "PYTHONPATH": str(REPO_ROOT),
        "TESTCHAT_DATA": str(app_data_path),
        "TESTCHAT_SETTINGS": str(app_data_path.parent / "settings.json"),
        "IMAGE_MODELS": "z-image-turbo,qwen-image-2.1",
        "MFLUX_BIN": str(commands),
        "PATH": "",   # no memory readings, so a busy machine cannot refuse
    }
    command = [sys.executable, "-m", "uvicorn", "src.main:app", "--port", str(port), "--log-level", "critical"]
    proc = subprocess.Popen(command, cwd=REPO_ROOT, env=env, stderr=subprocess.DEVNULL)
    try:
        _wait_until_up(proc, f"http://127.0.0.1:{port}/")
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.fixture
def chat(page: Page, app_url, hydrated):
    page.goto(app_url)
    hydrated()
    return page


def _send(page: Page, text: str, model: str = "") -> None:
    if model:
        page.get_by_test_id("model-select").select_option(model)
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()


def _drawn(page: Page, n: int = 1) -> None:
    expect(page.get_by_test_id("reply-picture")).to_have_count(n)
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")


def test_a_picture_model_is_never_picked_for_the_user(page: Page, app_url, hydrated):
    """AC-341: the only ready chat model still is."""
    picture = {"id": "z-image-turbo", "source": "image", "display_name": "Z-Image Turbo"}
    words = {"id": "solo", "source": "router", "identity": "solo-1"}
    answer = {"models": [picture], "router": {"configured": True, "reachable": True}}
    page.route("**/api/v1/models", lambda r: r.fulfill(json=answer))
    page.goto(app_url)
    hydrated()
    select = page.get_by_test_id("model-select")
    expect(select).to_contain_text("Z-Image Turbo")
    expect(select).to_have_value("")
    answer["models"] = [picture, words]
    page.reload()
    hydrated()
    expect(select).to_have_value("solo")


def test_ask_see_enlarge_save_and_reload(chat: Page, hydrated, saved):
    """AC-342, AC-346."""
    _send(chat, "A red fox, in the snow!", "z-image-turbo")
    _drawn(chat)
    picture = chat.get_by_test_id("reply-picture")
    expect(picture).to_have_attribute("alt", "A red fox, in the snow!")
    expect(chat.get_by_test_id("msg-assistant")).not_to_contain_text("[Picture")
    saved(messages=2)
    chat.reload()
    hydrated()
    expect(picture).to_be_visible()
    view = chat.get_by_test_id("picture-view")
    expect(view).to_be_hidden()
    picture.click()
    expect(view).to_be_visible()
    chat.keyboard.press("Escape")
    expect(view).to_be_hidden()
    picture.click()
    view.click()
    expect(view).to_be_hidden()
    with chat.expect_download() as download:
        chat.get_by_test_id("picture-save").click()
    assert download.value.suggested_filename == "a-red-fox-in-the-snow.png"


def test_stop_ends_the_drawing(chat: Page, commands, app_data_path):
    """AC-343."""
    _send(chat, "SLOW harbour", "z-image-turbo")
    reply = chat.get_by_test_id("msg-assistant")
    expect(reply).to_have_text("Drawing… 2 s")
    chat.get_by_test_id("send-btn").click()
    expect(reply).to_have_count(0)
    expect(chat.get_by_test_id("unanswered")).to_be_visible()
    # The next picture is drawn at once: nothing is still at work.
    _send(chat, "A quiet lake")
    _drawn(chat)
    (pid,) = [int(p.name.removeprefix("slow-")) for p in commands.glob("slow-*")]
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_a_failure_says_why_and_can_be_asked_again(chat: Page):
    """AC-344, AC-348: with nothing drawn yet, picture models are offered."""
    _send(chat, "BROKEN bridge", "z-image-turbo")
    expect(chat.get_by_test_id("msg-assistant")).to_have_text("The picture could not be drawn. Please try again.")
    chat.get_by_test_id("ask-again-btn").click()
    expect(chat.get_by_test_id("answer-menu-item").first).to_contain_text("Z-Image Turbo")


def test_a_missing_picture_says_so(chat: Page, app_data_path, hydrated, saved):
    """AC-347."""
    _send(chat, "A lost map", "z-image-turbo")
    _drawn(chat)
    saved(messages=2)
    for file in (app_data_path.parent / "pictures").iterdir():
        file.unlink()
    chat.reload()
    hydrated()
    expect(chat.get_by_test_id("msg-assistant")).to_contain_text("This picture is no longer on this Mac.")
    expect(chat.get_by_test_id("picture-save")).to_have_count(0)


def test_draw_again_with_the_other_model_and_compare(chat: Page):
    """AC-348."""
    _send(chat, "A lighthouse", "z-image-turbo")
    _drawn(chat)
    first = chat.get_by_test_id("reply-picture").get_attribute("src")
    chat.get_by_test_id("ask-again-btn").click()
    offered = chat.get_by_test_id("answer-menu-item")
    expect(offered).to_have_count(2)
    expect(offered.nth(0)).to_contain_text("already answered")
    offered.nth(1).click()
    expect(chat.get_by_test_id("answer-place")).to_have_text("2 of 2")
    _drawn(chat)
    assert chat.get_by_test_id("reply-picture").get_attribute("src") != first
    chat.get_by_test_id("compare-btn").click()
    columns = chat.get_by_test_id("compare-column")
    expect(columns).to_have_count(2)
    for n in range(2):
        expect(columns.nth(n).get_by_test_id("reply-picture")).to_be_visible()
    chat.get_by_test_id("compare-close").click()
    chat.get_by_test_id("answer-prev").click()
    shown = chat.get_by_test_id("msg-assistant").get_by_test_id("reply-picture")
    expect(shown).to_have_attribute("src", first)


def test_words_are_asked_again_of_chat_models_only(chat: Page):
    """AC-348."""
    _send(chat, "Hi", "alpha-model")
    expect(chat.get_by_test_id("send-btn")).to_have_text("Send")
    chat.get_by_test_id("ask-again-btn").click()
    menu = chat.get_by_test_id("answer-menu")
    expect(menu).to_contain_text("beta-model")
    expect(menu).not_to_contain_text("Image")


def test_files_are_refused_by_a_picture_model(chat: Page):
    """AC-349."""
    chat.get_by_test_id("attachment-input").set_input_files(
        {"name": "plan.txt", "mimeType": "text/plain", "buffer": b"Sky-92"})
    expect(chat.get_by_test_id("attachment-preview")).to_contain_text("plan.txt")
    _send(chat, "Draw this", "z-image-turbo")
    expect(chat.get_by_test_id("attachment-error")).to_contain_text("A picture model cannot use files.")
    expect(chat.get_by_test_id("message-input")).to_have_value("Draw this")
    expect(chat.get_by_test_id("msg-user")).to_have_count(0)


def test_a_chat_model_is_told_what_was_drawn(chat: Page, last_chat_request):
    """AC-350."""
    _send(chat, "A green kite", "z-image-turbo")
    _drawn(chat)
    _send(chat, "What did I ask for?", "alpha-model")
    expect(chat.get_by_test_id("msg-assistant").nth(1)).to_contain_text("Hello there")
    sent = [(m["role"], m["content"]) for m in last_chat_request()["messages"]]
    assert sent[-3:] == [
        ("user", "A green kite"),
        ("assistant", "[Picture: A green kite]"),
        ("user", "What did I ask for?"),
    ]


def test_the_picture_is_served_to_the_page(chat: Page, app_url):
    """AC-342."""
    _send(chat, "A small door", "qwen-image-2.1")
    _drawn(chat)
    src = chat.get_by_test_id("reply-picture").get_attribute("src")
    with urllib.request.urlopen(app_url + src, timeout=5) as r:
        assert r.read(4) == b"\x89PNG"
