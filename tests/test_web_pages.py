"""Remembering fetched web pages for follow-up questions (AC-390..AC-397).

Surface gate (INV-4): imports only from contracts.entry_points
(src.main:app, src.services.web_pages).
"""
import json
import os
import re
import time

from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from src.main import app
from src.services.web_pages import (
    folder,
    forget_unused,
    keep,
    load_recent,
)

CLIENT = TestClient(app)


def _page(n: int, content: str | None = None) -> dict[str, str]:
    return {
        "title": f"Page {n}",
        "url": f"https://example.org/{n}",
        "content": content if content is not None else f"body of page {n}",
    }


def _plain(pages: list[dict[str, str]]) -> list[dict[str, str]]:
    """The pages without their labels."""
    return [{k: p[k] for k in ("title", "url", "content")} for p in pages]


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        name, data = block.split("\n", 1)
        events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return events


# ---------------------------------------------------------------------------
# Unit tests for src/services/web_pages.py (AC-390, AC-392, AC-393, AC-394)
# ---------------------------------------------------------------------------


def test_keep_and_load_recent_roundtrip(monkeypatch, tmp_path):
    """AC-390: pages are saved beside threads.json and loaded back intact."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    assert keep([]) == ""
    pages = [_page(1, "alpha text"), _page(2, "beta text")]
    pages_id = keep(pages)
    assert re.fullmatch(r"[0-9a-f]{32}", pages_id), f"expected 32-hex id, got {pages_id!r}"
    assert (folder() / f"{pages_id}.json").is_file()
    loaded = load_recent([pages_id])
    assert _plain(loaded) == pages, f"expected {pages}, got {loaded}"


def test_load_recent_orders_latest_first_dedupes_and_caps_at_twelve(monkeypatch, tmp_path):
    """AC-394: newest search first in saved order, newest wins on duplicate URL, capped at 12."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    id_old = keep([_page(n, f"old {n}") for n in range(1, 10)])
    id_new = keep([
        _page(2, "fresh 2"),
        _page(10, "fresh 10"),
        _page(11, "fresh 11"),
        _page(12, "fresh 12"),
        _page(13, "fresh 13"),
    ])
    loaded = load_recent([id_old, id_new])
    urls = [p["url"] for p in loaded]
    expected_urls = [
        f"https://example.org/{n}"
        for n in (2, 10, 11, 12, 13, 1, 3, 4, 5, 6, 7, 8)
    ]
    assert urls == expected_urls, f"expected {expected_urls}, got {urls}"
    assert loaded[0]["content"] == "fresh 2", "newest search should win on duplicate URL"
    assert load_recent([id_old, id_new], limit=0) == []


def test_load_recent_skips_missing_invalid_and_corrupt_ids(monkeypatch, tmp_path):
    """AC-394: bad ids, missing files, and corrupt JSON never crash loading."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    good_id = keep([_page(7, "good text")])
    corrupt_id = "c" * 32
    (folder() / f"{corrupt_id}.json").write_text("{not valid json", encoding="utf-8")
    wrong_shape_id = "d" * 32
    (folder() / f"{wrong_shape_id}.json").write_text('{"not": "a list"}', encoding="utf-8")

    loaded = load_recent([
        "../escape",
        "not-hex",
        "0" * 32,
        corrupt_id,
        wrong_shape_id,
        good_id,
    ])
    assert _plain(loaded) == [_page(7, "good text")], f"got {loaded}"


def test_forget_unused_removes_old_unreferenced_pages_and_keeps_referenced(monkeypatch, tmp_path):
    """AC-392: files older than 7 days unreferenced by threads or backups are removed."""
    chats = tmp_path / "threads.json"
    backup = tmp_path / "threads.json.bak"
    monkeypatch.setenv("TESTCHAT_DATA", str(chats))

    in_chat = keep([_page(1)])
    in_backup = keep([_page(2)])
    orphan_old = keep([_page(3)])
    orphan_fresh = keep([_page(4)])

    chats.write_text(json.dumps({"threads": [{"messages": [{"pages": in_chat}]}]}), encoding="utf-8")
    backup.write_text(json.dumps({"threads": [{"messages": [{"pages": in_backup}]}]}), encoding="utf-8")

    eight_days_ago = time.time() - 8 * 86400
    for pid in (in_chat, in_backup, orphan_old):
        path = folder() / f"{pid}.json"
        os.utime(path, (eight_days_ago, eight_days_ago))

    forget_unused()

    assert (folder() / f"{in_chat}.json").is_file(), "file named in threads.json must stay"
    assert (folder() / f"{in_backup}.json").is_file(), "file named in threads.json.bak must stay"
    assert not (folder() / f"{orphan_old}.json").exists(), "old unreferenced file must be removed"
    assert (folder() / f"{orphan_fresh}.json").is_file(), "recent unreferenced file must stay"


def test_nothing_is_removed_while_a_chats_file_cannot_be_read(monkeypatch, tmp_path):
    """AC-392: a backup that cannot be read may name a page file, so all stay."""
    chats = tmp_path / "threads.json"
    monkeypatch.setenv("TESTCHAT_DATA", str(chats))
    old_id = keep([_page(1)])
    old = folder() / f"{old_id}.json"
    eight_days_ago = time.time() - 8 * 86400
    os.utime(old, (eight_days_ago, eight_days_ago))
    chats.write_text("{}", encoding="utf-8")
    (tmp_path / "threads.json.bak").mkdir()  # reading it raises an OSError

    new_id = keep([_page(2)])

    assert old.is_file(), "a page file was removed although a chats file could not be read"
    assert (folder() / f"{new_id}.json").is_file(), "the new pages must still be saved"


def test_a_page_keeps_its_label_after_a_later_search(monkeypatch, tmp_path):
    """AC-393, AC-394: the label is the place of the search and the place in that search."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    first = keep([_page(1), _page(2), _page(3)])
    second = keep([_page(4), _page(2)])

    def labels(ids: list[str]) -> list[tuple[str, str, str]]:
        return [(p["title"], p["search"], p["page"]) for p in load_recent(ids)]

    got = labels([first])
    assert got == [("Page 1", "1", "1"), ("Page 2", "1", "2"), ("Page 3", "1", "3")], f"got {got}"
    got = labels([first, second])
    assert got == [("Page 4", "2", "1"), ("Page 2", "2", "2"), ("Page 1", "1", "1"), ("Page 3", "1", "3")], f"got {got}"


# ---------------------------------------------------------------------------
# Threads API persistence test (AC-397)
# ---------------------------------------------------------------------------


def test_threads_roundtrip_and_validate_pages_id(monkeypatch, tmp_path):
    """AC-397: optional 32-hex pages id round-trips on replies and alternate answers; invalid fails 422."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    pid_main = "a" * 32
    pid_alt = "b" * 32
    payload = {
        "threads": [
            {
                "id": 1,
                "title": "web chat",
                "model": "m",
                "locked": False,
                "messages": [
                    {"role": "user", "content": "q1", "ts": 1.0, "model": ""},
                    {
                        "role": "assistant",
                        "content": "a1",
                        "ts": 2.0,
                        "model": "m",
                        "sources": [{"title": "One", "url": "https://example.org/1"}],
                        "pages": pid_main,
                        "others": [
                            {
                                "content": "alt",
                                "ts": 1.5,
                                "model": "m2",
                                "sources": [{"title": "Two", "url": "https://example.org/2"}],
                                "pages": pid_alt,
                            }
                        ],
                        "pick": 1,
                    },
                    {"role": "user", "content": "q2", "ts": 3.0, "model": ""},
                    {"role": "assistant", "content": "a2", "ts": 4.0, "model": "m"},
                ],
            }
        ]
    }
    payload["revision"] = CLIENT.get("/api/v1/threads").json()["revision"]
    resp = CLIENT.put("/api/v1/threads", json=payload)
    assert resp.status_code == 200, resp.text
    msgs = CLIENT.get("/api/v1/threads").json()["threads"][0]["messages"]
    assert msgs[1]["pages"] == pid_main
    assert msgs[1]["others"][0]["pages"] == pid_alt
    assert "pages" not in msgs[3]

    # Invalid pages id rejected with 422
    bad = json.loads(json.dumps(payload))
    bad["revision"] = resp.json()["revision"]
    bad["threads"][0]["messages"][1]["pages"] = "../etc/passwd"
    assert CLIENT.put("/api/v1/threads", json=bad).status_code == 422


# ---------------------------------------------------------------------------
# Chat API tests (AC-390, AC-391, AC-393, AC-394, AC-395)
# ---------------------------------------------------------------------------


def _setup_chat(monkeypatch, httpserver: HTTPServer, tmp_path, *, search_pages=None):
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))

    search_calls: list[str] = []
    query_prompts: list[str] = []
    answer_prompts: list[str] = []
    pages_by_query = search_pages or {}

    def on_search(request) -> Response:
        q = json.loads(request.data)["query"]
        search_calls.append(q)
        items = pages_by_query.get(q) or [
            {"url": "https://example.org/1", "title": "Page 1", "content": "secret fact 42", "score": 0.9, "raw_content": "full body of page one"},
            {"url": "https://example.org/2", "title": "Page 2", "content": "second passage", "score": 0.8, "raw_content": None},
        ]
        return Response(json.dumps({"query": q, "results": items}), content_type="application/json")

    def on_llm(request) -> Response:
        sent = json.loads(request.data)
        last = str(sent["messages"][-1]["content"])
        if "SEARCH:" in last:
            query_prompts.append(last)
            text = "ENOUGH"
        else:
            answer_prompts.append(last)
            text = "Got it."
        chunk = {"choices": [{"delta": {"content": text}}]}
        return Response(f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n", content_type="text/event-stream")

    httpserver.expect_request("/search", method="POST").respond_with_handler(on_search)
    httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(on_llm)
    return search_calls, query_prompts, answer_prompts


def test_web_search_keeps_pages_and_followup_sends_them_without_searching(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-390, AC-393."""
    search_calls, _, answer_prompts = _setup_chat(monkeypatch, httpserver, tmp_path)

    r1 = CLIENT.post("/api/v1/chat", json={"message": "check python", "web": True, "model": "test-model"})
    assert r1.status_code == 200
    events1 = _parse_sse(r1.text)
    src_event = next(d for name, d in events1 if name == "sources")
    pages_id = src_event.get("pages", "")
    assert re.fullmatch(r"[0-9a-f]{32}", pages_id), f"expected 32-hex pages id in sources event, got {src_event}"
    assert len(search_calls) == 1

    # Follow-up with web=False sends remembered pages without searching or emitting a sources event
    r2 = CLIENT.post(
        "/api/v1/chat",
        json={
            "message": "quote page 1",
            "web": False,
            "model": "test-model",
            "history": [
                {"role": "user", "content": "check python"},
                {"role": "assistant", "content": "Got it."},
            ],
            "pages": [pages_id],
        },
    )
    assert r2.status_code == 200
    events2 = _parse_sse(r2.text)
    assert all(name != "sources" for name, _ in events2), f"unexpected sources event on follow-up: {events2}"
    assert len(search_calls) == 1, "follow-up with web=False must not run a web search"
    followup_prompt = answer_prompts[-1]
    assert "secret fact 42" in followup_prompt
    assert "full body of page one" in followup_prompt
    assert "second passage" in followup_prompt
    assert followup_prompt.rstrip().endswith("quote page 1")


def test_followup_with_multiple_searches_caps_at_twelve_newest_first(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-394: multiple searches keep newest first and at most 12 unique pages."""
    _, _, answer_prompts = _setup_chat(monkeypatch, httpserver, tmp_path)
    id1 = keep([_page(n, f"old-fact-{n}") for n in range(1, 10)])
    id2 = keep([_page(n, f"new-fact-{n}") for n in range(10, 16)])

    resp = CLIENT.post(
        "/api/v1/chat",
        json={"message": "compare all", "web": False, "model": "test-model", "pages": [id1, id2]},
    )
    assert resp.status_code == 200
    prompt = answer_prompts[-1]
    # 6 pages from id2 (10..15) + first 6 from id1 (1..6) = 12 pages; pages 7..9 dropped
    assert "new-fact-10" in prompt and "new-fact-15" in prompt
    assert "old-fact-1" in prompt and "old-fact-6" in prompt
    assert "old-fact-7" not in prompt and "old-fact-9" not in prompt
    assert prompt.index("new-fact-10") < prompt.index("old-fact-1")


def test_followup_with_missing_page_id_still_answers(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-394: a stale or missing page id does not fail the chat."""
    _, _, answer_prompts = _setup_chat(monkeypatch, httpserver, tmp_path)
    resp = CLIENT.post(
        "/api/v1/chat",
        json={"message": "still there?", "web": False, "model": "test-model", "pages": ["f" * 32]},
    )
    assert resp.status_code == 200
    assert answer_prompts[-1] == "still there?"


def test_remembered_pages_come_along_with_a_folder_and_documents(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-393: a connected folder or a document does not push the pages out."""
    _, _, answer_prompts = _setup_chat(monkeypatch, httpserver, tmp_path)
    connected = tmp_path / "notes"
    connected.mkdir()
    pages_id = keep([_page(1, "remembered-fact")])
    for extra in ({"folder": str(connected)}, {"documents": [{"name": "a.txt", "text": "document-fact"}]}):
        resp = CLIENT.post(
            "/api/v1/chat",
            json={"message": "compare", "web": False, "model": "test-model", "pages": [pages_id], **extra},
        )
        assert resp.status_code == 200
        prompt = answer_prompts[-1]
        assert "remembered-fact" in prompt, f"no remembered page with {list(extra)}: {prompt}"
        assert "documents" not in extra or "document-fact" in prompt, f"document lost: {prompt}"


def test_new_web_search_does_not_leak_remembered_pages_into_queries(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-395: a new web search keeps old remembered page text out of its requests."""
    _, query_prompts, answer_prompts = _setup_chat(monkeypatch, httpserver, tmp_path)
    old_id = keep([_page(99, "OLD-PAGE-SECRET-TOKEN")])

    resp = CLIENT.post(
        "/api/v1/chat",
        json={
            "message": "search something else",
            "web": True,
            "model": "test-model",
            "pages": [old_id],
        },
    )
    assert resp.status_code == 200
    assert len(query_prompts) == 2
    for qp in query_prompts:
        assert "OLD-PAGE-SECRET-TOKEN" not in qp
    assert "OLD-PAGE-SECRET-TOKEN" not in answer_prompts[-1], "with web search on, only the new pages go to the model"
    src_event = next(d for name, d in _parse_sse(resp.text) if name == "sources")
    assert re.fullmatch(r"[0-9a-f]{32}", src_event.get("pages", ""))


def test_disk_error_while_keeping_pages_does_not_break_web_search(monkeypatch, httpserver: HTTPServer, tmp_path):
    """AC-391: an OSError while saving kept pages logs a warning and still streams the answer."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    _setup_chat(monkeypatch, httpserver, tmp_path)
    monkeypatch.setenv("TESTCHAT_DATA", str(blocker / "threads.json"))

    resp = CLIENT.post("/api/v1/chat", json={"message": "check anyway", "web": True, "model": "test-model"})
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    src_event = next(d for name, d in events if name == "sources")
    assert "pages" not in src_event
    assert len(src_event["sources"]) == 2
    assert any(name == "token" for name, _ in events)


def test_forget_unused_skips_reading_chats_when_no_old_pages(monkeypatch, tmp_path):
    """AC-423: when no cached page is older than 7 days, forget_unused reads zero chat files."""
    from pathlib import Path

    chats = tmp_path / "threads.json"
    backup = tmp_path / "threads.json.bak"
    chats.write_text('{"threads": []}', encoding="utf-8")
    backup.write_text('{"threads": []}', encoding="utf-8")
    monkeypatch.setenv("TESTCHAT_DATA", str(chats))

    keep([_page(1)])

    read_targets: list[str] = []
    real_read_text = Path.read_text

    def spy_read_text(self, *args, **kwargs):
        if self.parent == tmp_path and self.name.startswith("threads"):
            read_targets.append(self.name)
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", spy_read_text)

    forget_unused()
    keep([_page(2)])

    assert read_targets == [], f"expected zero chat-file reads when no old pages exist, got {read_targets}"
