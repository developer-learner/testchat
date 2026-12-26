"""Adding files or a folder with the + button (AC-284..AC-295).

The Mac window cannot open in the test browser, so its answer is routed.
Chat replies are routed too, so each test controls the lookups.
"""
import base64

import pytest
from playwright.sync_api import Page, expect

NOTE = {"name": "plan.txt", "data": base64.b64encode(b"Sky-92").decode()}


@pytest.fixture
def chat(page: Page):
    """Answer every chat request with one lookup; collect the request bodies."""
    sent: list[dict] = []

    def reply(route) -> None:
        body = route.request.post_data_json
        sent.append(body)
        looked = body.get("folder") and body["message"] != "Hello"
        steps = 'event: step\ndata: {"label": "Read lease.txt"}\n\n' if looked else ""
        route.fulfill(
            content_type="text/event-stream",
            body=steps + 'event: token\ndata: {"content": "It is 1840."}\n\nevent: done\ndata: {}\n\n',
        )

    page.route("**/api/v1/chat", reply)
    return sent


@pytest.fixture
def pick(page: Page, app_url, hydrated):
    """Open the app; pick(...) presses + and answers as the Mac window would."""
    answer: dict = {}
    page.route("**/api/v1/folders/pick", lambda r: r.fulfill(**answer))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")

    def press(folder: str = "", files: tuple = (), error: str = "") -> None:
        answer.clear()
        if error:
            answer.update(status=422, json={"detail": error})
        else:
            answer["json"] = {"folder": {"path": folder} if folder else None, "files": list(files)}
        with page.expect_response("**/api/v1/folders/pick"):
            page.get_by_test_id("attach-btn").click()
        expect(page.get_by_test_id("attach-btn")).to_be_enabled()

    return press


def _send(page: Page, text: str, n: int) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant").nth(n - 1)).to_contain_text("It is 1840.")


def test_connect_ask_reload_and_remove(page: Page, pick, hydrated, chat):
    """AC-284, AC-285, AC-286, AC-293."""
    chip = page.get_by_test_id("folder-chip")
    expect(chip).to_be_hidden()
    pick(folder="/Users/me/house")
    expect(chip).to_contain_text("house")

    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT"
        and "Read lease.txt" in (r.request.post_data or "") and r.ok
    ):
        _send(page, "What is the rent?", 1)
    assert chat[0]["folder"] == "/Users/me/house"
    steps = page.get_by_test_id("msg-steps")
    expect(steps).to_contain_text("Read lease.txt")

    page.reload()
    hydrated()
    expect(chip).to_contain_text("house")
    expect(steps).to_contain_text("Read lease.txt")

    page.get_by_test_id("folder-remove").click()
    expect(chip).to_be_hidden()
    _send(page, "And now?", 2)
    assert "folder" not in chat[1]
    expect(steps).to_have_count(1)


def test_folder_belongs_to_one_chat(page: Page, pick, chat):
    """AC-287."""
    chip = page.get_by_test_id("folder-chip")
    pick(folder="/Users/me/house")
    _send(page, "First chat", 1)
    page.get_by_test_id("new-thread-btn").click()
    expect(chip).to_be_hidden()
    page.get_by_test_id("thread-item").filter(has_text="First chat").click()
    expect(chip).to_contain_text("house")


def test_refusal_and_cancel_change_nothing(page: Page, pick):
    """AC-294, AC-295."""
    chip = page.get_by_test_id("folder-chip")
    problem = page.get_by_test_id("attachment-error")
    page.get_by_test_id("message-input").fill("my question")
    pick(folder="/Users/me/house")
    pick(error="No readable files in that folder.")
    expect(problem).to_have_text("No readable files in that folder.")
    expect(chip).to_contain_text("house")
    pick()
    expect(problem).to_have_text("")
    expect(chip).to_contain_text("house")
    expect(page.get_by_test_id("message-input")).to_have_value("my question")


def test_files_and_folder_from_one_window(page: Page, pick, chat):
    """AC-291."""
    pick(folder="/Users/me/house", files=(NOTE,))
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("plan.txt")
    expect(page.get_by_test_id("folder-chip")).to_contain_text("house")
    _send(page, "Compare them", 1)
    assert chat[0]["folder"] == "/Users/me/house"
    assert chat[0]["documents"] == [{"name": "plan.txt", "text": "Sky-92"}]
    expect(page.get_by_test_id("attachment-preview")).to_have_count(0)
    expect(page.get_by_test_id("folder-chip")).to_contain_text("house")


def test_reply_without_lookups_says_so(page: Page, pick, chat):
    """AC-290."""
    pick(folder="/Users/me/house")
    _send(page, "Hello", 1)
    expect(page.get_by_test_id("msg-steps")).to_contain_text("No files were opened")


def test_browser_picker_when_the_mac_window_is_unavailable(page: Page, app_url, hydrated):
    """AC-292."""
    page.route("**/api/v1/folders/pick", lambda r: r.fulfill(status=501, json={"detail": "no"}))
    page.goto(app_url)
    hydrated()
    with page.expect_file_chooser() as chooser:
        page.get_by_test_id("attach-btn").click()
    chooser.value.set_files({"name": "plan.txt", "mimeType": "text/plain", "buffer": b"Sky-92"})
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("plan.txt")


def test_folder_tag_sits_beside_the_message_box_when_there_is_room(page: Page, pick):
    """AC-293."""
    pick(folder="/Users/me/Household papers and insurance for this year")

    def boxes(width: int) -> tuple[dict, dict]:
        page.set_viewport_size({"width": width, "height": 720})
        return (page.get_by_test_id("folder-chip").bounding_box(),
                page.get_by_test_id("message-input").bounding_box())

    tag, box = boxes(1600)
    assert tag["x"] + tag["width"] <= box["x"]
    assert box["y"] <= tag["y"] + tag["height"] / 2 <= box["y"] + box["height"]
    tag, box = boxes(1000)
    assert tag["y"] + tag["height"] <= box["y"]


@pytest.fixture
def early(page: Page, app_url):
    """Open the app and press + while both the history and the window wait."""
    held: dict = {"history": [], "window": []}

    def history(route) -> None:
        if route.request.method == "GET":
            held["history"].append(route)
        else:
            route.continue_()

    page.route("**/api/v1/threads", history)
    page.route("**/api/v1/folders/pick", lambda route: held["window"].append(route))
    page.goto(app_url)
    with page.expect_request("**/api/v1/folders/pick"):
        page.get_by_test_id("attach-btn").click()
    # The request is announced a moment before the handler above holds it.
    while not (held["window"] and held["history"]):
        page.evaluate("0")

    def load_history() -> None:
        for route in held["history"]:
            route.continue_()
        expect(page.get_by_test_id("thread-item")).to_have_count(1)

    def choose_folder() -> None:
        held["window"][0].fulfill(json={"folder": {"path": "/Users/me/house"}, "files": []})
        expect(page.get_by_test_id("folder-chip")).to_contain_text("house")

    return load_history, choose_folder


@pytest.fixture(params=["no saved chats", "a saved chat"])
def saved(request, page: Page, app_url, _fresh_snapshot):
    if request.param == "a saved chat":
        thread = {"id": 42, "title": "Prior", "messages": [{"role": "user", "content": "Saved question"}],
                  "model": "beta-model", "locked": False}
        reply = page.request.put(app_url + "/api/v1/threads/42", data={"revision": 0, "thread": thread})
        assert reply.ok


@pytest.mark.parametrize("chosen_first", [True, False])
def test_folder_picked_while_the_page_loads_is_connected(
    page: Page, saved, early, hydrated, chat, chosen_first
):
    """AC-304: chosen before the history arrives, or + pressed before and chosen after."""
    load_history, choose_folder = early
    chip = page.get_by_test_id("folder-chip")
    with page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT"
        and "/Users/me/house" in (r.request.post_data or "") and r.ok
    ):
        if chosen_first:
            choose_folder()
            load_history()
        else:
            load_history()
            choose_folder()
    expect(chip).to_contain_text("house")
    page.get_by_test_id("model-select").select_option("beta-model")
    _send(page, "What is the rent?", 1)
    assert chat[0]["folder"] == "/Users/me/house"
    page.unroute("**/api/v1/threads")
    page.reload()
    hydrated()
    expect(chip).to_contain_text("house")


def test_folder_removed_while_the_page_loads_stays_removed(page: Page, early):
    """AC-304."""
    load_history, choose_folder = early
    choose_folder()
    page.get_by_test_id("folder-remove").click()
    expect(page.get_by_test_id("folder-chip")).to_be_hidden()
    load_history()
    expect(page.get_by_test_id("folder-chip")).to_be_hidden()
