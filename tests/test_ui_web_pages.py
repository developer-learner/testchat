"""Browser tests for remembering fetched web pages across follow-ups (AC-390, AC-393, AC-396).

Element location: contracts.ui testids ONLY. Synchronization: Playwright
auto-waiting via expect() ONLY. Zero time.sleep.
"""
import json
import re
import urllib.request

from playwright.sync_api import Page, expect


def _send(page: Page, text: str, count: int) -> None:
    page.get_by_test_id("message-input").fill(text)
    page.get_by_test_id("send-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(count)
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")


def _last_llm_prompt(llm_stub: str) -> str:
    with urllib.request.urlopen(f"{llm_stub}/last-chat-request", timeout=5) as resp:
        data = json.loads(resp.read())
    return str(data["messages"][-1]["content"])


def test_followup_and_reload_send_remembered_pages_to_model(
    page: Page, app_url: str, llm_stub: str, hydrated, saved
) -> None:
    """AC-390, AC-393, AC-396: follow-up and post-reload turns receive remembered pages."""
    sent: list[dict] = []
    page.on(
        "request",
        lambda r: sent.append(r.post_data_json)
        if r.method == "POST" and r.url.endswith("/api/v1/chat")
        else None,
    )
    page.goto(app_url)
    hydrated()

    page.get_by_test_id("web-toggle").click()
    _send(page, "check news", 1)
    expect(page.get_by_test_id("msg-sources")).to_have_count(1)

    _send(page, "quote source one", 2)
    expect(page.get_by_test_id("msg-sources")).to_have_count(1)
    assert "web" not in sent[-1]
    assert len(sent[-1].get("pages", [])) == 1
    assert re.fullmatch(r"[0-9a-f]{32}", sent[-1]["pages"][0])
    prompt_after = _last_llm_prompt(llm_stub)
    assert "first fact" in prompt_after and "second fact" in prompt_after
    assert prompt_after.rstrip().endswith("quote source one")

    saved("check news", messages=4)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("thread-item").filter(has_text="check news").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(2)

    _send(page, "still remember after reload", 3)
    assert len(sent[-1].get("pages", [])) == 1
    prompt_reloaded = _last_llm_prompt(llm_stub)
    assert "first fact" in prompt_reloaded and "second fact" in prompt_reloaded
    assert prompt_reloaded.rstrip().endswith("still remember after reload")


def test_edit_and_branch_only_remember_pages_up_to_that_point(
    page: Page, app_url: str, llm_stub: str, hydrated
) -> None:
    """AC-396: editing an earlier question or branching carries only pages fetched before that point."""
    sent: list[dict] = []
    page.on(
        "request",
        lambda r: sent.append(r.post_data_json)
        if r.method == "POST" and r.url.endswith("/api/v1/chat")
        else None,
    )
    page.goto(app_url)
    hydrated()

    _send(page, "turn before search", 1)
    page.get_by_test_id("web-toggle").click()
    _send(page, "turn with search", 2)
    _send(page, "turn after search", 3)
    assert len(sent[-1].get("pages", [])) == 1

    # Branch from reply 1 (before the web search): must NOT remember later search pages
    first_reply = page.get_by_test_id("msg-assistant").nth(0)
    first_reply.hover()
    first_reply.get_by_test_id("branch-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    _send(page, "early branch question", 2)
    assert not sent[-1].get("pages"), f"early branch should have no pages, got {sent[-1].get('pages')}"
    assert "first fact" not in _last_llm_prompt(llm_stub)

    # Return to original chat and branch from reply 2 (at the web search): MUST remember
    page.get_by_test_id("copy-back").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(3)
    second_reply = page.get_by_test_id("msg-assistant").nth(1)
    second_reply.hover()
    second_reply.get_by_test_id("branch-btn").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(2)
    _send(page, "search branch question", 3)
    assert len(sent[-1].get("pages", [])) == 1
    assert "first fact" in _last_llm_prompt(llm_stub)

    # Return to original chat and edit question 1 (before the web search): must NOT carry later pages
    page.get_by_test_id("copy-back").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(3)
    first_user = page.get_by_test_id("msg-user").nth(0)
    first_user.hover()
    first_user.get_by_test_id("msg-edit-btn").click()
    page.get_by_test_id("msg-edit-input").fill("edited first question")
    page.get_by_test_id("msg-edit-send").click()
    expect(page.get_by_test_id("msg-assistant")).to_have_count(1)
    expect(page.get_by_test_id("msg-assistant").nth(0)).to_contain_text("Hello there")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")
    assert not sent[-1].get("pages"), f"edited early turn should have no pages, got {sent[-1].get('pages')}"


def test_ask_again_preserves_each_answers_pages(page: Page, app_url: str, hydrated) -> None:
    """AC-396: switching between answers from 'Ask again' sends the shown answer's pages id."""
    pid_a = "a" * 32
    pid_b = "b" * 32
    sent: list[dict] = []
    replies = [
        (
            f'event: sources\ndata: {{"sources": [{{"n": 1, "title": "A", "url": "https://example.org/a"}}], "pages": "{pid_a}"}}\n\n'
            'event: token\ndata: {"content": "answer A"}\n\nevent: done\ndata: {}\n\n'
        ),
        (
            f'event: sources\ndata: {{"sources": [{{"n": 1, "title": "B", "url": "https://example.org/b"}}], "pages": "{pid_b}"}}\n\n'
            'event: token\ndata: {"content": "answer B"}\n\nevent: done\ndata: {}\n\n'
        ),
    ]

    def stub_chat(route) -> None:
        sent.append(route.request.post_data_json)
        body = replies.pop(0) if replies else 'event: token\ndata: {"content": "ok"}\n\nevent: done\ndata: {}\n\n'
        route.fulfill(content_type="text/event-stream", body=body)

    page.route("**/api/v1/chat", stub_chat)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("model-select").select_option("beta-model")

    page.get_by_test_id("web-toggle").click()
    _send(page, "web question", 1)

    bubble = page.get_by_test_id("msg-assistant").nth(0)
    bubble.hover()
    bubble.get_by_test_id("ask-again-btn").click()
    page.get_by_test_id("answer-menu-item").filter(has_text=re.compile(r"^alpha-model")).click()
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("answer B")
    expect(page.get_by_test_id("send-btn")).to_have_text("Send")

    # Follow-up while answer B is shown sends pid_b
    _send(page, "followup on B", 2)
    assert sent[-1].get("pages") == [pid_b], f"expected {[pid_b]}, got {sent[-1].get('pages')}"

    # Switch reply 1 back to answer A, then send another follow-up -> sends pid_a
    page.get_by_test_id("answer-prev").click()
    expect(page.get_by_test_id("msg-assistant").nth(0)).to_contain_text("answer A")
    _send(page, "followup on A", 3)
    assert sent[-1].get("pages") == [pid_a], f"expected {[pid_a]}, got {sent[-1].get('pages')}"


def test_a_reply_that_breaks_off_keeps_its_pages(page: Page, app_url: str, hydrated) -> None:
    """AC-390: a web reply that ends in an error keeps the pages it was given."""
    pid = "c" * 32
    sent: list[dict] = []
    replies = [
        f'event: sources\ndata: {{"sources": [{{"n": 1, "title": "A", "url": "https://example.org/a"}}], "pages": "{pid}"}}\n\n'
        'event: token\ndata: {"content": "half an answer"}\n\nevent: error\ndata: {"message": "stopped early"}\n\n',
    ]

    def stub_chat(route) -> None:
        sent.append(route.request.post_data_json)
        body = replies.pop(0) if replies else 'event: token\ndata: {"content": "ok"}\n\nevent: done\ndata: {}\n\n'
        route.fulfill(content_type="text/event-stream", body=body)

    page.route("**/api/v1/chat", stub_chat)
    page.goto(app_url)
    hydrated()
    page.get_by_test_id("web-toggle").click()
    _send(page, "web question", 1)
    expect(page.get_by_test_id("msg-assistant")).to_contain_text("half an answer")
    _send(page, "and now?", 2)
    assert sent[-1].get("pages") == [pid], f"expected {[pid]}, got {sent[-1].get('pages')}"
