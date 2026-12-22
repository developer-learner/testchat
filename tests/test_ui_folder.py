"""Connecting a folder to a chat in the browser (AC-283..AC-289).

Chat replies are routed in the page so each test controls the lookups; the
folder check runs against the real app and a real temporary folder.
"""
import json

import pytest
from playwright.sync_api import Page, expect


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "house"
    root.mkdir()
    (root / "lease.txt").write_text("Monthly rent is 1840")
    return root


@pytest.fixture
def chat(page: Page):
    """Answer every chat request with one lookup; collect the request bodies."""
    sent: list[dict] = []

    def reply(route) -> None:
        body = route.request.post_data_json
        sent.append(body)
        steps = 'event: step\ndata: {"label": "Read lease.txt"}\n\n' if body.get("folder") else ""
        route.fulfill(
            content_type="text/event-stream",
            body=steps + 'event: token\ndata: {"content": "It is 1840."}\n\nevent: done\ndata: {}\n\n',
        )

    page.route("**/api/v1/chat", reply)
    return sent


def _connect(page: Page, path: str) -> None:
    page.get_by_test_id("folder-btn").click()
    page.get_by_test_id("folder-path-input").fill(path)
    page.get_by_test_id("folder-connect").click()


def _send(page: Page, text: str, n: int) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").nth(n - 1)).to_contain_text("It is 1840.")


def _open(page: Page, app_url: str, hydrated) -> None:
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")


def test_connect_ask_reload_and_remove(page: Page, app_url, hydrated, chat, folder):
    """AC-283, AC-284, AC-285, AC-286."""
    _open(page, app_url, hydrated)
    button = page.get_by_test_id("folder-btn")
    expect(button).to_have_text("📁 Folder")
    _connect(page, str(folder))
    expect(page.get_by_test_id("folder-modal")).to_be_hidden()
    expect(button).to_have_text("📁 house")

    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT"
        and "Read lease.txt" in (r.request.post_data or "") and r.ok
    ):
        _send(page, "What is the rent?", 1)
    assert chat[0]["folder"] == str(folder.resolve())
    steps = page.get_by_test_id("msg-steps")
    expect(steps).to_contain_text("Read lease.txt")

    page.reload()
    hydrated()
    expect(button).to_have_text("📁 house")
    expect(steps).to_contain_text("Read lease.txt")

    button.click()
    page.get_by_test_id("folder-remove").click()
    expect(button).to_have_text("📁 Folder")
    _send(page, "And now?", 2)
    assert "folder" not in chat[1]
    expect(steps).to_have_count(1)


def test_folder_belongs_to_one_chat(page: Page, app_url, hydrated, chat, folder):
    """AC-287."""
    _open(page, app_url, hydrated)
    _connect(page, str(folder))
    button = page.get_by_test_id("folder-btn")
    expect(button).to_have_text("📁 house")
    _send(page, "First chat", 1)
    page.get_by_test_id("new-thread-btn").click()
    expect(button).to_have_text("📁 Folder")
    page.get_by_test_id("thread-item").filter(has_text="First chat").click()
    expect(button).to_have_text("📁 house")


def test_refusal_and_cancel_change_nothing(page: Page, app_url, hydrated, folder):
    """AC-288."""
    _open(page, app_url, hydrated)
    _connect(page, str(folder / "nowhere"))
    expect(page.get_by_test_id("folder-error")).to_contain_text("Folder not found")
    expect(page.get_by_test_id("folder-modal")).to_be_visible()
    page.get_by_test_id("folder-cancel").click()
    expect(page.get_by_test_id("folder-modal")).to_be_hidden()
    expect(page.get_by_test_id("folder-btn")).to_have_text("📁 Folder")


def test_browse_uses_the_chosen_folder(page: Page, app_url, hydrated, folder):
    """AC-289: cancelling the Mac dialog keeps the chat as it was."""
    answers = [None, str(folder)]
    page.route("**/api/v1/folders/choose", lambda r: r.fulfill(json={"path": answers.pop(0)}))
    _open(page, app_url, hydrated)
    page.get_by_test_id("folder-btn").click()
    with page.expect_response("**/api/v1/folders/choose"):
        page.get_by_test_id("folder-browse").click()
    expect(page.get_by_test_id("folder-modal")).to_be_visible()
    expect(page.get_by_test_id("folder-btn")).to_have_text("📁 Folder")
    page.get_by_test_id("folder-browse").click()
    expect(page.get_by_test_id("folder-btn")).to_have_text("📁 house")


def test_reply_without_lookups_says_so(page: Page, app_url, hydrated, folder):
    """AC-290."""
    page.route("**/api/v1/chat", lambda r: r.fulfill(
        content_type="text/event-stream",
        body='event: token\ndata: ' + json.dumps({"content": "It is 1840."}) + "\n\nevent: done\ndata: {}\n\n",
    ))
    _open(page, app_url, hydrated)
    _connect(page, str(folder))
    expect(page.get_by_test_id("folder-btn")).to_have_text("📁 house")
    _send(page, "Hello", 1)
    expect(page.get_by_test_id("msg-steps")).to_contain_text("No files were opened")
