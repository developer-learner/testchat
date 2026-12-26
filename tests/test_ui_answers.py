"""Several answers to one question: ask again, switch, compare."""
import json
import re

import pytest
from playwright.sync_api import Page, expect


def _reply(text: str, sources: bool = False) -> str:
    lead = 'event: sources\ndata: {"sources": [{"n": 1, "title": "One", "url": "https://example.org/one"}]}\n\n' if sources else ""
    return lead + f"event: token\ndata: {json.dumps({'content': text})}\n\nevent: done\ndata: {{}}\n\n"


ERROR = 'event: error\ndata: {"message": "Sorry, something went wrong. Please try again."}\n\n'


@pytest.fixture
def chat(page: Page, app_url, hydrated):
    """Open the app; every chat request is recorded and answered by `script`."""
    sent: list[dict] = []
    script: list[str] = []

    def answer(route) -> None:
        body = route.request.post_data_json
        sent.append(body)
        text = script.pop(0) if script else _reply(f"{body['model']} says {len(sent)}", bool(body.get("web")))
        route.fulfill(content_type="text/event-stream", body=text)

    page.route("**/api/v1/chat", answer)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")

    class Chat:
        requests = sent
        replies = script

        def send(self, text: str) -> None:
            page.get_by_test_id("message-input").fill(text)
            page.get_by_test_id("send-btn").click()
            expect(page.get_by_test_id("send-btn")).to_have_text("Send")

        def again(self, model: str, nth: int = -1) -> None:
            bubble = page.get_by_test_id("msg-assistant").nth(nth)
            bubble.hover()
            bubble.get_by_test_id("ask-again-btn").click()
            page.get_by_test_id("answer-menu-item").filter(has_text=re.compile(rf"^{model}")).click()
            expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    return Chat()


def _stored(page: Page) -> list[dict]:
    return page.evaluate("async () => (await (await fetch('/api/v1/threads')).json()).threads")


def _wait_stored(page: Page, check: str) -> None:
    page.evaluate("""async (check) => {
        const ok = new Function('t', 'return ' + check);
        for (let i = 0; i < 200; i++) {
            const d = await (await fetch('/api/v1/threads')).json();
            if (ok(d.threads)) return;
            await new Promise(r => setTimeout(r, 50));
        }
        throw new Error('never stored: ' + check);
    }""", check)


def test_ask_again_keeps_both_answers_and_switches(page: Page, chat):
    """AC-312."""
    chat.send("What is rain?")
    expect(page.get_by_test_id("answer-bar")).to_have_count(0)
    chat.again("alpha-model")
    replies = page.get_by_test_id("msg-assistant")
    expect(replies).to_have_count(1)
    expect(page.get_by_test_id("msg-user")).to_have_count(1)
    expect(replies).to_contain_text("alpha-model says 2")
    expect(page.get_by_test_id("answer-place")).to_have_text("2 of 2")
    page.get_by_test_id("answer-prev").click()
    expect(replies).to_contain_text("beta-model says 1")
    expect(page.get_by_test_id("answer-place")).to_have_text("1 of 2")
    expect(page.get_by_test_id("answer-prev")).to_be_disabled()


def test_same_question_and_history_go_out_and_the_picker_stays(page: Page, chat):
    """AC-312."""
    chat.send("first question")
    chat.send("second question")
    chat.again("alpha-model")
    before, again = chat.requests[1], chat.requests[2]
    assert again["message"] == "second question"
    assert again["history"] == before["history"]
    assert (before["model"], again["model"]) == ("beta-model", "alpha-model")
    assert page.get_by_test_id("model-select").input_value() == "beta-model"


def test_answers_and_choice_survive_reload(page: Page, chat, hydrated):
    """AC-316."""
    chat.send("keep me")
    chat.again("alpha-model")
    chat.again("beta-model")
    page.get_by_test_id("answer-prev").click()
    _wait_stored(page, "t[0].messages[1].pick === 1 && t[0].messages[1].others.length === 2")
    page.reload()
    hydrated()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("alpha-model says 2")
    expect(page.get_by_test_id("answer-place")).to_have_text("2 of 3")
    page.get_by_test_id("answer-prev").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("beta-model says 1")
    page.get_by_test_id("answer-next").click()
    page.get_by_test_id("answer-next").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("beta-model says 3")


def test_next_question_sees_only_the_answer_in_use(page: Page, chat):
    """AC-316."""
    chat.send("q1")
    chat.again("alpha-model")
    page.get_by_test_id("answer-prev").click()
    chat.send("q2")
    history = chat.requests[-1]["history"]
    assert [h["content"] for h in history] == ["q1", "beta-model says 1"]


def test_earlier_question_keeps_what_came_after(page: Page, chat):
    """AC-312."""
    chat.send("q1")
    chat.send("q2")
    chat.again("alpha-model", nth=0)
    assert chat.requests[-1]["message"] == "q1" and chat.requests[-1]["history"] == []
    replies = page.get_by_test_id("msg-assistant")
    expect(replies).to_have_count(2)
    expect(replies.nth(0)).to_contain_text("alpha-model says 3")
    expect(replies.nth(1)).to_contain_text("beta-model says 2")


def test_failed_repeat_keeps_the_answer_and_says_why(page: Page, chat):
    """AC-315."""
    chat.send("q1")
    chat.replies.append(ERROR)
    chat.again("alpha-model")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("beta-model says 1")
    expect(page.get_by_test_id("msg-error")).to_contain_text("something went wrong")
    expect(page.get_by_test_id("answer-bar")).to_have_count(0)


def test_unanswered_question_can_get_its_answer(page: Page, chat, hydrated):
    """AC-319."""
    chat.replies.append(ERROR)
    chat.send("lost question")
    expect(page.get_by_test_id("unanswered")).to_be_visible()
    _wait_stored(page, "t[0].messages.length === 1")
    page.reload()
    hydrated()
    page.get_by_test_id("unanswered").get_by_test_id("ask-again-btn").click()
    page.get_by_test_id("answer-menu-item").filter(has_text=re.compile("^alpha-model")).click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("alpha-model says 2")
    expect(page.get_by_test_id("unanswered")).to_have_count(0)
    expect(page.get_by_test_id("msg-user")).to_have_count(1)
    _wait_stored(page, "t[0].messages.length === 2 && t[0].messages[1].role === 'assistant'")


def test_all_others_answer_in_turn(page: Page, chat):
    """AC-314."""
    chat.send("q1")
    page.get_by_test_id("msg-assistant").hover()
    page.get_by_test_id("ask-again-btn").click()
    page.get_by_test_id("answer-menu-item").filter(has_text="All 2 others").click()
    expect(page.get_by_test_id("answer-place")).to_have_text("3 of 3")
    assert [r["model"] for r in chat.requests] == ["beta-model", "alpha-model", "slow-model"]


def test_a_failure_ends_the_round(page: Page, chat):
    """AC-314."""
    chat.send("q1")
    chat.replies.append(ERROR)
    page.get_by_test_id("msg-assistant").hover()
    page.get_by_test_id("ask-again-btn").click()
    page.get_by_test_id("answer-menu-item").filter(has_text="All 2 others").click()
    expect(page.get_by_test_id("msg-error")).to_be_visible()
    chat.send("next")
    assert [r["message"] for r in chat.requests] == ["q1", "q1", "next"]


def test_compare_shows_every_answer_and_uses_the_chosen_one(page: Page, chat):
    """AC-317."""
    chat.send("Which one?")
    chat.again("alpha-model")
    page.get_by_test_id("compare-btn").click()
    columns = page.get_by_test_id("compare-column")
    expect(columns).to_have_count(2)
    expect(page.get_by_test_id("compare-modal")).to_contain_text("Which one?")
    expect(columns.nth(0)).to_contain_text("beta-model says 1")
    expect(columns.nth(1).get_by_test_id("compare-use")).to_be_disabled()
    columns.nth(0).get_by_test_id("compare-use").click()
    expect(page.get_by_test_id("compare-modal")).to_be_hidden()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("beta-model says 1")
    page.get_by_test_id("compare-btn").click()
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("compare-modal")).to_be_hidden()
    page.get_by_test_id("compare-btn").click()
    page.get_by_test_id("compare-close").click()
    expect(page.get_by_test_id("compare-modal")).to_be_hidden()


def test_web_question_searches_again_and_sources_follow_the_answer(page: Page, chat):
    """AC-313."""
    page.get_by_test_id("web-toggle").click()
    chat.send("look it up")
    chat.again("alpha-model")
    assert chat.requests[1]["web"] is True
    expect(page.get_by_test_id("source-link")).to_have_count(1)
    # An armed web button belongs to the next question, not to a repeat.
    chat.send("plain")
    page.get_by_test_id("web-toggle").click()
    chat.again("alpha-model")
    assert "web" not in chat.requests[-1]
    expect(page.get_by_test_id("web-toggle")).to_have_class(re.compile("active"))


def test_attached_file_goes_with_the_repeat(page: Page, chat):
    """AC-313."""
    page.get_by_test_id("attachment-input").set_input_files(
        {"name": "lease.txt", "mimeType": "text/plain", "buffer": b"Monthly rent is 1840"})
    expect(page.get_by_test_id("attachment-preview")).to_have_count(1)
    chat.send("How much?")
    # A file waiting for the next message is not part of the repeat, and stays.
    page.get_by_test_id("attachment-input").set_input_files(
        {"name": "next.txt", "mimeType": "text/plain", "buffer": b"other"})
    expect(page.get_by_test_id("attachment-preview")).to_have_count(1)
    page.get_by_test_id("message-input").fill("half typed")
    chat.again("alpha-model")
    assert [d["name"] for d in chat.requests[1]["documents"]] == ["lease.txt"]
    assert chat.requests[1]["documents"] == chat.requests[0]["documents"]
    expect(page.get_by_test_id("attachment-preview")).to_have_count(1)
    expect(page.get_by_test_id("message-input")).to_have_value("half typed")


def test_stop_and_switching_chats_during_a_repeat(page: Page, app_url, hydrated):
    """AC-315."""
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")
    page.get_by_test_id("message-input").fill("q1")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    page.get_by_test_id("msg-assistant").hover()
    page.get_by_test_id("ask-again-btn").click()
    page.get_by_test_id("answer-menu-item").filter(has_text=re.compile("^slow-model")).click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick2")
    page.get_by_test_id("new-thread-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(0)
    page.get_by_test_id("thread-item").nth(1).click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick5")
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("answer-place")).to_have_text("2 of 2")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("tick")
    page.get_by_test_id("answer-prev").click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")


def test_delete_says_how_many_answers_go(page: Page, chat):
    """AC-327."""
    chat.send("q1")
    chat.again("alpha-model")
    page.get_by_test_id("msg-assistant").hover()
    page.locator("[data-testid=msg-assistant] .b-del").click()
    expect(page.get_by_test_id("delete-confirm-modal")).to_contain_text("Delete this message pair and all 2 answers?")
    page.get_by_test_id("delete-confirm").click()
    expect(page.get_by_test_id("msg-user")).to_have_count(0)


def test_search_ignores_the_switcher(page: Page, chat):
    """AC-316."""
    chat.send("Compare rivers")
    chat.again("alpha-model")
    page.get_by_test_id("thread-search-input").fill("compare")
    expect(page.get_by_test_id("search-hit-count")).to_have_text("1/1")


def test_menu_shows_a_model_started_since_the_page_loaded(page: Page, chat):
    """AC-318."""
    chat.send("q1")
    model = {"identity": None, "display_name": None, "quant": None, "engine": None, "runtime": None, "source": "lmstudio"}
    ready = [{**model, "id": "fresh-model"}]
    page.route("**/api/v1/models", lambda r: r.fulfill(
        json={"models": ready, "router": {"configured": False, "reachable": False}}))
    page.get_by_test_id("msg-assistant").hover()
    page.get_by_test_id("ask-again-btn").click()
    items = page.get_by_test_id("answer-menu-item")
    expect(items).to_have_text(["fresh-model"])
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("answer-menu")).to_have_count(0)
    ready.clear()
    page.get_by_test_id("ask-again-btn").click()
    expect(page.get_by_test_id("answer-menu")).to_have_text("No model is ready. Start one in Vortex.")


def test_too_long_message_says_so_and_is_kept(page: Page, app_url, hydrated):
    """AC-330. Uses the real server, because the server sets the limit."""
    asked: list[str] = []
    page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/api/v1/chat") else None)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")
    box, send, note = (page.get_by_test_id(t) for t in ("message-input", "send-btn", "attachment-error"))
    too_long = "😀" + "a" * 32_000
    box.fill(too_long)
    send.click()
    expect(note).to_have_text(
        "This message is too long: 32,001 characters. The most is 32,000. Shorten it, or send it in parts.")
    expect(box).to_have_value(too_long)
    expect(page.get_by_test_id("msg-user")).to_have_count(0)
    assert asked == []

    longest = too_long[:-1]     # exactly the limit; the browser counts the emoji as two
    box.fill(longest)
    with page.expect_response("**/api/v1/chat") as answer:
        send.click()
    assert answer.value.status == 200
    expect(note).to_have_text("")
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("Hello there")
    expect(send).to_have_text("Send")

    page.get_by_test_id("msg-user").hover()
    page.get_by_test_id("msg-edit-btn").click()
    page.get_by_test_id("msg-edit-input").fill(too_long)
    page.get_by_test_id("msg-edit-send").click()
    expect(note).to_contain_text("32,001 characters")
    expect(page.get_by_test_id("msg-edit-input")).to_have_value(too_long)
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    assert len(asked) == 1
