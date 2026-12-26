"""Faults seven impatient, curious people ran into (2026-12-26)."""
import json
import re

import pytest
from playwright.sync_api import Page, expect

THREAD = re.compile(r".*/api/v1/threads/\d+$")
TEXT = {"name": "notes.txt", "mimeType": "text/plain", "buffer": b"hello"}
DONE = "event: done\ndata: {}\n\n"


def _token(text: str) -> str:
    return f"event: token\ndata: {json.dumps({'content': text})}\n\n"


@pytest.fixture
def reply(page: Page, app_url, hydrated):
    """Open the app; every question gets the reply set here."""
    said = {"text": "Fine."}
    page.route("**/api/v1/chat", lambda route: route.fulfill(
        content_type="text/event-stream", body=_token(said["text"]) + DONE))
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")
    return said


@pytest.fixture
def live(page: Page, reply):
    """Replies arrive piece by piece, as the test says them."""
    page.evaluate("""() => {
        const native = window.fetch.bind(window);
        window.fetch = (url, init) => {
            if (!String(url).endsWith('/api/v1/chat')) return native(url, init);
            return Promise.resolve(new Response(new ReadableStream({
                start(c) {
                    window.__say = (t) => c.enqueue(new TextEncoder().encode(t));
                    window.__end = () => c.close();
                    init.signal.addEventListener('abort', () => c.error(new DOMException('stopped', 'AbortError')));
                }
            }), {headers: {'Content-Type': 'text/event-stream'}}));
        };
    }""")

    class Live:
        def say(self, text: str) -> None:
            page.evaluate("t => window.__say(t)", _token(text))
            expect(page.get_by_test_id("msg-assistant")).to_contain_text(text.split()[-1])

        def end(self) -> None:
            page.evaluate("t => { window.__say(t); window.__end(); }", DONE)
            expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    return Live()


def _send(page: Page, text: str) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")


def _off_bottom(page: Page) -> float:
    return page.evaluate("""() => {
        const c = document.getElementById('chat-container');
        return c.scrollHeight - c.scrollTop - c.clientHeight;
    }""")


# AC-332
def test_a_long_reply_is_followed_until_the_user_scrolls_up(page: Page, live) -> None:
    page.get_by_test_id("message-input").fill("tell me a lot")
    page.get_by_test_id("send-btn").click()
    page.wait_for_function("() => !!window.__say")
    live.say("\n\n".join(f"Paragraph {i}" for i in range(40)))
    for i in range(6):
        live.say(f"\n\n## Heading {i}\n\n- one\n- two\n- three{i}")
        assert _off_bottom(page) <= 2
    page.evaluate("() => { document.getElementById('chat-container').scrollTop -= 200; }")
    live.say("\n\n- more\n- and more\n- and above")
    assert _off_bottom(page) > 200
    page.evaluate("() => { const c = document.getElementById('chat-container'); c.scrollTop = c.scrollHeight; }")
    page.evaluate("() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
    live.say("\n\n- more\n- and more\n- and below")
    assert _off_bottom(page) <= 2
    live.end()
    page.wait_for_function("""() => {
        const c = document.getElementById('chat-container');
        return c.scrollHeight - c.scrollTop - c.clientHeight <= 2;
    }""")


# AC-333
def test_an_unsaved_message_is_saved_once_the_server_is_back(page: Page, reply, saved) -> None:
    page.route(THREAD, lambda route: route.abort())
    _send(page, "said in a tunnel")
    status = page.get_by_test_id("save-status")
    expect(status).to_have_text("not saved, trying again")
    page.unroute(THREAD)
    saved("said in a tunnel", messages=2)
    expect(status).to_have_text("")


# AC-333
def test_an_unsaved_message_survives_a_reload(page: Page, reply, saved) -> None:
    page.route(THREAD, lambda route: route.abort())
    _send(page, "said in a tunnel")
    expect(page.get_by_test_id("save-status")).to_have_text("not saved, trying again")
    page.reload()
    expect(page.get_by_test_id("msg-user")).to_contain_text("said in a tunnel")
    page.unroute(THREAD)
    saved("said in a tunnel", messages=2)
    expect(page.get_by_test_id("save-status")).to_have_text("")
    assert page.evaluate("localStorage.getItem('testchat-unsaved')") is None


@pytest.fixture
def second(page: Page, app_url, reply):
    """A second window that opens the same history."""
    other = page.context.new_page()
    other.route("**/api/v1/chat", lambda route: route.fulfill(
        content_type="text/event-stream", body=_token("Fine.") + DONE))

    def show() -> Page:
        other.goto(app_url)
        other.get_by_test_id("thread-item").first.wait_for()
        other.get_by_test_id("model-select").select_option("beta-model")
        return other
    yield show
    other.close()


def _asked(page: Page) -> dict[str, list[str]]:
    threads = page.evaluate("async () => (await (await fetch('/api/v1/threads')).json()).threads")
    return {t["title"]: [m["content"] for m in t["messages"] if m["role"] == "user"] for t in threads}


# AC-334
def test_new_chats_in_two_windows_are_both_kept(page: Page, reply, second, saved) -> None:
    _send(page, "before")
    saved("before", messages=2)
    other = second()
    page.get_by_test_id("new-thread-btn").click()
    _send(page, "from the first window")
    saved("from the first window", messages=2)
    other.get_by_test_id("new-thread-btn").click()
    _send(other, "from the second window")
    _send(other, "and one more")
    saved("from the second window", messages=4)
    expect(other.get_by_test_id("save-status")).to_have_text("")
    asked = _asked(page)
    assert asked["from the first window"] == ["from the first window"]
    assert asked["from the second window"] == ["from the second window", "and one more"]


# AC-334
def test_one_chat_written_in_two_windows_keeps_both_sides(page: Page, reply, second, saved) -> None:
    _send(page, "shared")
    saved("shared", messages=2)
    other = second()
    _send(page, "first side")
    saved("shared", messages=4)
    _send(other, "second side")
    saved("shared (2)", messages=4)
    asked = _asked(page)
    assert asked["shared"] == ["shared", "first side"]
    assert asked["shared (2)"] == ["shared", "second side"]
    expect(other.get_by_test_id("current-thread-title")).to_have_text("shared (2)")


# AC-335
def test_double_clicking_send_sends_once_and_gets_its_answer(page: Page, live) -> None:
    page.get_by_test_id("message-input").fill("double")
    page.get_by_test_id("send-btn").dblclick()
    page.wait_for_function("() => !!window.__say")
    expect(page.get_by_test_id("send-btn")).to_have_text("Stop")
    live.say("Fine.")
    live.end()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Fine.")
    expect(page.get_by_test_id("msg-user")).to_have_count(1)


# AC-336
def test_files_wait_with_their_chat(page: Page, reply, saved) -> None:
    _send(page, "first chat")
    saved("first chat", messages=2)
    page.get_by_test_id("attachment-input").set_input_files(TEXT)
    chip = page.get_by_test_id("attachment-preview")
    expect(chip).to_contain_text("notes.txt")
    page.get_by_test_id("new-thread-btn").click()
    expect(chip).to_have_count(0)
    page.get_by_test_id("thread-item").filter(has_text="first chat").click()
    expect(chip).to_contain_text("notes.txt")
    _send(page, "read it")
    expect(page.get_by_test_id("attachment-saved")).to_contain_text("notes.txt")
    expect(chip).to_have_count(0)


# AC-336
def test_an_upload_lands_in_the_chat_it_was_started_in(page: Page, reply, saved) -> None:
    _send(page, "first chat")
    saved("first chat", messages=2)
    held = []
    page.route("**/api/v1/attachments?*", lambda route: held.append(route))
    with page.expect_request("**/api/v1/attachments?*"):
        page.get_by_test_id("attachment-input").set_input_files(TEXT)
    while not held:   # announced a moment before it is held
        page.evaluate("0")
    page.get_by_test_id("new-thread-btn").click()
    with page.expect_response("**/api/v1/attachments?*"):
        held[0].continue_()
    expect(page.get_by_test_id("attachment-preview")).to_have_count(0)
    page.get_by_test_id("thread-item").filter(has_text="first chat").click()
    expect(page.get_by_test_id("attachment-preview")).to_contain_text("notes.txt")


# AC-337
def test_an_attached_file_is_readable_in_every_theme(page: Page, reply) -> None:
    page.get_by_test_id("attachment-input").set_input_files(TEXT)
    page.get_by_test_id("attachment-preview").wait_for()
    low = page.evaluate(r"""() => {
        const pen = Object.assign(document.createElement('canvas'), {width: 1, height: 1})
            .getContext('2d', {willReadFrequently: true});
        const light = (color) => {
            pen.clearRect(0, 0, 1, 1);
            pen.fillStyle = color;
            pen.fillRect(0, 0, 1, 1);
            const [r, g, b] = [...pen.getImageData(0, 0, 1, 1).data].map((v) => v / 255)
                .map((v) => v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
            return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        };
        const themes = new Set(['light']);
        for (const sheet of document.styleSheets) for (const rule of sheet.cssRules)
            for (const m of (rule.selectorText || '').matchAll(/data-theme="?([\w-]+)/g)) themes.add(m[1]);
        const chip = document.querySelector('[data-testid="attachment-preview"]');
        const low = {count: themes.size};
        for (const theme of themes) {
            document.documentElement.setAttribute('data-theme', theme);
            const style = getComputedStyle(chip);
            const [a, b] = [light(style.color), light(style.backgroundColor)].sort((x, y) => y - x);
            const contrast = (a + 0.05) / (b + 0.05);
            if (contrast < 4.5) low[theme] = contrast;
        }
        return low;
    }""")
    assert low.pop("count") >= 8
    assert low == {}


# AC-338
def test_a_table_is_shown_as_a_table(page: Page, reply) -> None:
    reply["text"] = ("Here:\n| Name | Cost |\n|:--|--:|\n| **Tea** | 2 |\n| a \\| b | `<b>x</b>` |\n| short |\n\n"
                     "After it.\n\nNot | a table")
    _send(page, "table please")
    bubble = page.get_by_test_id("msg-assistant")
    table = bubble.get_by_test_id("reply-table")
    expect(table).to_have_count(1)
    assert table.evaluate("t => [...t.rows].map((r) => [...r.cells].map((c) => c.innerText))") == [
        ["Name", "Cost"], ["Tea", "2"], ["a | b", "<b>x</b>"], ["short", ""]]
    assert table.evaluate("t => t.rows[1].cells[0].innerHTML") == "<strong>Tea</strong>"
    assert table.evaluate("t => getComputedStyle(t.rows[1].cells[1]).textAlign") == "right"
    expect(bubble).to_contain_text("After it.")
    expect(bubble).to_contain_text("Not | a table")
    expect(bubble).not_to_contain_text("--")


# AC-336
def test_an_old_file_refusal_goes_when_a_good_file_is_attached(page: Page, reply) -> None:
    page.get_by_test_id("attachment-input").set_input_files(
        {"name": "old.zip", "mimeType": "application/zip", "buffer": b"PK"})
    expect(page.get_by_test_id("attachment-error")).not_to_be_empty()
    page.get_by_test_id("attachment-input").set_input_files(TEXT)
    expect(page.get_by_test_id("attachment-preview")).to_have_count(1)
    expect(page.get_by_test_id("attachment-error")).to_be_empty()


# AC-339
def test_new_chat_does_not_pile_up_empty_chats(page: Page, reply, saved) -> None:
    _send(page, "a real chat")
    saved("a real chat", messages=2)
    for _ in range(5):
        page.get_by_test_id("new-thread-btn").click()
    expect(page.get_by_test_id("thread-item")).to_have_count(2)
    expect(page.get_by_test_id("message-input")).to_be_focused()


# AC-340
def test_a_search_without_hits_says_so_and_new_chat_ends_it(page: Page, reply, saved) -> None:
    _send(page, "a real chat")
    saved("a real chat", messages=2)
    page.get_by_test_id("thread-search-input").fill("zzz")
    expect(page.get_by_test_id("no-hits")).to_have_text("No chats found")
    page.get_by_test_id("new-thread-btn").click()
    expect(page.get_by_test_id("thread-search-input")).to_have_value("")
    expect(page.get_by_test_id("thread-item")).to_have_count(2)
