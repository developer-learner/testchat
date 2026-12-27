"""Letting a chat save new files, and seeing what was saved (AC-361..AC-364).

The Mac window cannot open in the test browser, so its answer is routed.
Chat replies are routed too, so each test controls what was saved.
"""
import json

import pytest
from playwright.sync_api import Page, expect

SAVED = "Saved to house/report.md"


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n"


@pytest.fixture
def chat(page: Page):
    """Answer with chat.steps, then chat.end; collect the request bodies."""
    class Chat:
        sent: list[dict] = []
        steps: list[str] = [SAVED]
        end = _event("token", {"content": "Here it is."}) + _event("done", {})

    state = Chat()
    state.sent = []

    def reply(route) -> None:
        state.sent.append(route.request.post_data_json)
        steps = "".join(_event("step", {"label": s}) for s in state.steps)
        route.fulfill(content_type="text/event-stream", body=steps + state.end)

    page.route("**/api/v1/chat", reply)
    return state


@pytest.fixture
def pick(page: Page, app_url, hydrated):
    """Open the app; pick(folder) connects it as the Mac window would."""
    answer: dict = {}
    page.route("**/api/v1/folders/pick", lambda r: r.fulfill(json=answer))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")

    def press(folder: str) -> None:
        answer.update(folder={"path": folder}, files=[])
        page.get_by_test_id("attach-btn").click()
        expect(page.get_by_test_id("folder-chip")).to_contain_text(folder.split("/")[-1])

    return press


def _send(page: Page, text: str) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()


def _may_save(page: Page, allowed: bool) -> None:
    switch = page.get_by_test_id("folder-write")
    expect(switch).to_have_accessible_name("Let the model save new files")
    expect(switch).to_have_attribute("aria-pressed", str(allowed).lower())


def _stored(page: Page, text: str):
    return page.expect_response(
        lambda r: "/api/v1/threads/" in r.url and r.request.method == "PUT"
        and text in (r.request.post_data or "") and r.ok
    )


def test_a_chat_starts_read_only_and_remembers_the_permission(page: Page, pick, hydrated, chat):
    """AC-361."""
    pick("/Users/me/house")
    switch = page.get_by_test_id("folder-write")
    _may_save(page, False)
    _send(page, "First")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Here it is.")
    assert not chat.sent[0]["folder_write"]

    with _stored(page, '"folder_write":true'):
        switch.click()
    _may_save(page, True)
    page.reload()
    hydrated()
    _may_save(page, True)
    page.get_by_test_id("model-select").select_option("beta-model")
    _send(page, "Second")
    expect(page.get_by_test_id("msg-assistant")).to_have_count(2)
    assert chat.sent[1]["folder_write"] is True
    assert isinstance(chat.sent[1]["chat"], int)

    switch.click()
    _may_save(page, False)


def test_the_permission_is_for_one_folder_in_one_chat(page: Page, pick, chat):
    """AC-362."""
    pick("/Users/me/house")
    switch = page.get_by_test_id("folder-write")
    switch.click()
    _may_save(page, True)
    pick("/Users/me/house")
    _may_save(page, True)
    pick("/Users/me/work")
    _may_save(page, False)

    switch.click()
    _send(page, "First chat")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Here it is.")
    page.get_by_test_id("new-thread-btn").click()
    pick("/Users/me/work")
    _may_save(page, False)

    switch.click()
    page.get_by_test_id("folder-remove").click()
    pick("/Users/me/work")
    _may_save(page, False)


def test_the_folder_tag_stands_out_while_the_model_may_save(page: Page, pick):
    """AC-365."""
    pick("/Users/me/house")
    chip = page.get_by_test_id("folder-chip")
    switch = page.get_by_test_id("folder-write")

    def look() -> list[str]:
        return chip.evaluate("(e) => { const s = getComputedStyle(e); return [s.borderColor, s.backgroundColor]; }")

    tag, icon, remove = (
        page.get_by_test_id(i).bounding_box() for i in ("folder-chip", "folder-write", "folder-remove"))
    assert icon["x"] + icon["width"] < tag["x"] + tag["width"] / 2 < remove["x"]
    read_only = look()
    switch.click()
    _may_save(page, True)
    assert all(now != before for now, before in zip(look(), read_only, strict=True))
    switch.click()
    _may_save(page, False)
    assert look() == read_only


def test_saved_and_refused_files_are_shown_in_the_reply(page: Page, pick, hydrated, chat):
    """AC-363."""
    refused = "Could not save plan.docx: the name must end in one of .md .txt"
    chat.steps = ["Read lease.txt", SAVED, refused]
    pick("/Users/me/house")
    files = page.get_by_test_id("msg-file")
    with _stored(page, SAVED):
        _send(page, "Write a report")
        expect(files).to_have_count(2)
    page.reload()
    hydrated()
    expect(files).to_have_count(2)
    expect(files.nth(0)).to_be_visible()
    expect(files.nth(0)).to_contain_text(SAVED)
    expect(files.nth(1)).to_contain_text(refused)
    expect(page.get_by_test_id("msg-steps")).to_contain_text("Read lease.txt · 1 lookup")


def test_a_reply_that_only_saved_does_not_say_nothing_was_opened(page: Page, pick, chat):
    """AC-363."""
    pick("/Users/me/house")
    _send(page, "Write a report")
    expect(page.get_by_test_id("msg-file")).to_contain_text(SAVED)
    expect(page.get_by_test_id("msg-steps")).to_have_count(0)


def test_a_saved_file_is_still_shown_when_the_reply_fails(page: Page, pick, hydrated, chat):
    """AC-364."""
    chat.end = _event("error", {"message": "The model gave no answer."})
    pick("/Users/me/house")
    with _stored(page, SAVED):
        _send(page, "Write a report")
    expect(page.get_by_test_id("msg-error")).to_contain_text("The model gave no answer.")
    page.reload()
    hydrated()
    expect(page.get_by_test_id("msg-file")).to_contain_text(SAVED)


def test_a_saved_file_is_still_shown_when_the_user_stops(page: Page, pick, hydrated, chat):
    """AC-364."""
    pick("/Users/me/house")
    # A routed reply arrives whole, so the page is given one that stays open.
    page.evaluate("""(step) => {
      const real = window.fetch;
      window.fetch = function (url, options) {
        if (url !== '/api/v1/chat') return real(url, options);
        const body = new ReadableStream({ start(out) {
          out.enqueue(new TextEncoder().encode(step));
          options.signal.addEventListener('abort', () => out.error(new DOMException('stopped', 'AbortError')));
        } });
        return Promise.resolve(new Response(body, { status: 200 }));
      };
    }""", _event("step", {"label": SAVED}))
    _send(page, "Write a report")
    expect(page.get_by_test_id("msg-file")).to_contain_text(SAVED)
    with _stored(page, SAVED):
        page.get_by_test_id("send-btn").click()
    page.reload()
    hydrated()
    expect(page.get_by_test_id("msg-file")).to_contain_text(SAVED)
