"""From a question to web pages: queries, searches and a second look (AC-380..AC-386).

Surface gate (INV-4): src.main:app and src.services.web_research. A request to
the model that asks for queries is recognised by the word "SEARCH:" in it.
"""
import json
import re
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pytest_httpserver import HTTPServer
from werkzeug.wrappers import Response

from src.main import app
from src.services.web_research import research
from src.services.websearch import WebSearchError

CLIENT = TestClient(app)


class Web:
    """A stand-in search service: `pages` lists the page numbers per query."""

    def __init__(self) -> None:
        self.pages: dict[str, list[int]] = {}
        self.broken: set[str] = set()
        self.queries: list[str] = []

    def answer(self, request) -> Response:
        query = json.loads(request.data)["query"]
        self.queries.append(query)
        if query in self.broken:
            return Response("sad", status=500)
        results = [
            {"url": f"https://example.org/{n}", "title": f"Page {n}", "content": f"fact {n}", "score": 0.9, "raw_content": None}
            for n in self.pages.get(query, [1])
        ]
        return Response(json.dumps({"query": query, "results": results}), content_type="application/json")


@pytest.fixture
def web(monkeypatch, httpserver: HTTPServer) -> Web:
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.setenv("TAVILY_ENDPOINT", httpserver.url_for("/search"))
    service = Web()
    httpserver.expect_request("/search", method="POST").respond_with_handler(service.answer)
    return service


def _model(*replies: str):
    """ask() gives these replies in turn; ask.prompts keeps what it was asked."""
    left = list(replies)

    def ask(prompt: str) -> str:
        ask.prompts.append(prompt)
        return left.pop(0)

    ask.prompts = []
    return ask


def _numbers(sources: list[dict]) -> list[int]:
    return [int(s["url"].rsplit("/", 1)[1]) for s in sources]


def test_queries_are_written_from_the_conversation(web):
    """AC-380, AC-388."""
    ask = _model("SEARCH: Python 3.15 release date\nSEARCH: Python 3.15 changes", "ENOUGH")
    talk = [{"role": "user", "content": f"message {n}"} for n in range(7)]
    talk[-1] = {"role": "assistant", "content": "Python 3.15 is coming"}
    queries, sources = research("check internet", talk, ask)
    assert queries == web.queries == ["Python 3.15 release date", "Python 3.15 changes"]
    assert sources == [{"title": "Page 1", "url": "https://example.org/1", "content": "fact 1"}]
    first = ask.prompts[0]
    for part in ("check internet", "Python 3.15 is coming", "message 1", date.today().isoformat(), "SEARCH:", "exactly as written"):
        assert part in first, part
    assert "message 0" not in first, "only the six most recent messages"


@pytest.mark.parametrize("reply", ["", "I do not know.", "SEARCH:   ", "SEARCH: " + "x" * 401])
def test_without_a_usable_query_the_question_is_searched(web, reply):
    """AC-381."""
    assert research("rent in Goa", [], _model(reply, "ENOUGH"))[0] == ["rent in Goa"]
    assert web.queries == ["rent in Goa"]


def test_a_long_question_is_shortened_for_the_search(web):
    """AC-381."""
    research("y" * 1000, [], _model("", "ENOUGH"))
    assert web.queries == ["y" * 400]


def test_at_most_two_different_queries(web):
    """AC-380."""
    ask = _model('SEARCH: "one"\nSEARCH: one\nSure!\nSEARCH: two\nSEARCH: three', "ENOUGH")
    assert research("q", [], ask)[0] == ["one", "two"]


def test_pages_of_both_queries_are_mixed_without_repeats(web):
    """AC-382."""
    web.pages = {"a": [1, 2, 3, 4, 5, 6], "b": [2, 7, 8, 9, 10, 11]}
    sources = research("q", [], _model("SEARCH: a\nSEARCH: b", "ENOUGH"))[1]
    found = _numbers(sources)
    assert found == [1, 2, 7, 3, 8, 4, 9, 5], f"pages of both queries in turn; got {found}"


def test_a_second_look_when_the_pages_fall_short(web):
    """AC-383."""
    web.pages = {"a": list(range(1, 9)), "better": [8, 20, 21, 22, 23, 24]}
    ask = _model("SEARCH: a", "SEARCH: better\nSEARCH: another")
    queries, sources = research("what is new", [], ask)
    assert queries == web.queries == ["a", "better"]
    found = _numbers(sources)
    assert found == [1, 2, 3, 4, 5, 6, 7, 8, 20, 21, 22, 23], f"8 pages, then 4 new ones, 12 in all; got {found}"
    assert len(ask.prompts) == 2
    for part in ("what is new", "Page 1", "fact 8", "SEARCH:", "exactly as written"):
        assert part in ask.prompts[1], part


def test_a_second_look_adds_at_most_four_pages(web):
    """AC-383."""
    web.pages = {"a": [1], "better": [1, 2, 3, 4, 5, 6, 7]}
    sources = research("q", [], _model("SEARCH: a", "SEARCH: better"))[1]
    found = _numbers(sources)
    assert found == [1, 2, 3, 4, 5], f"1 page, then 4 new ones; got {found}"


@pytest.mark.parametrize("again", ["a", "b"])
def test_a_second_look_never_repeats_a_search(web, again):
    """AC-383: not even one that failed."""
    web.broken = {"b"}
    queries, _ = research("q", [], _model("SEARCH: a\nSEARCH: b", f"SEARCH: {again}"))
    assert (queries, web.queries) == (["a"], ["a", "b"])


def test_one_failed_search_does_not_stop_the_others(web):
    """AC-384."""
    web.pages = {"b": [5]}
    web.broken = {"a", "c"}
    queries, sources = research("q", [], _model("SEARCH: a\nSEARCH: b", "SEARCH: c"))
    assert (queries, _numbers(sources)) == (["b"], [5])


def test_every_search_failing_is_reported(web):
    """AC-384."""
    web.broken = {"a", "b"}
    with pytest.raises(WebSearchError):
        research("q", [], _model("SEARCH: a\nSEARCH: b", "ENOUGH"))


@pytest.fixture
def chat(monkeypatch, httpserver: HTTPServer, web, tmp_path):
    """chat(first, second, **body) sends a question. Returns its events, the
    requests that asked for queries, and the other requests."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    monkeypatch.setenv("LLM_ENDPOINT", httpserver.url_for("/v1/chat/completions"))
    monkeypatch.setenv("LLM_MODEL", "test-model")
    monkeypatch.setenv("LLM_SYSTEM_PROMPT", "")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "5")

    def send(first: str | None, second: str, **body):
        asked: list[dict] = []
        answered: list[dict] = []

        def reply(request) -> Response:
            sent = json.loads(request.data)
            text = "It is out."
            if "SEARCH:" in str(sent["messages"][-1]["content"]):
                asked.append(sent)
                text = first if len(asked) == 1 else second
                if text is None:
                    return Response("sad", status=500)
            else:
                answered.append(sent)
            chunks = [{"choices": [{"delta": {"content": text[:9]}}]}, {"choices": [{"delta": {"content": text[9:]}}]}]
            return Response("".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n", content_type="text/event-stream")

        httpserver.expect_request("/v1/chat/completions", method="POST").respond_with_handler(reply)
        text = CLIENT.post("/api/v1/chat", json={"message": "check internet", "web": True, "model": "test-model", **body}).text
        events = []
        for block in text.strip().split("\n\n"):
            name, data = block.split("\n", 1)
            events.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
        return events, asked, answered

    return send


TALK = [{"role": "user", "content": "Is Python 3.15 out?"}, {"role": "assistant", "content": "I am not sure about that."}]


def test_a_follow_up_is_searched_by_its_meaning(chat, web):
    """AC-380, AC-385, AC-390."""
    web.pages = {"Python 3.15 release": [1, 2]}
    events, asked, answered = chat("SEARCH: Python 3.15 release", "ENOUGH", history=TALK)
    src_data = dict(events[0][1])
    pages_id = src_data.pop("pages", "")
    assert re.fullmatch(r"[0-9a-f]{32}", pages_id), f"expected 32-hex pages id, got {pages_id!r}"
    assert [(events[0][0], src_data)] + events[1:] == [
        ("sources", {"queries": ["Python 3.15 release"], "sources": [
            {"n": 1, "title": "Page 1", "url": "https://example.org/1"},
            {"n": 2, "title": "Page 2", "url": "https://example.org/2"}]}),
        ("token", {"content": "It is out"}),
        ("token", {"content": "."}),
        ("done", {}),
    ]
    assert "I am not sure about that." in str(asked[0]["messages"])
    assert {request["model"] for request in asked} == {"test-model"}
    final = answered[-1]["messages"][-1]["content"]
    assert "[2] Page 2" in final and "fact 2" in final
    assert final.rstrip().endswith("check internet")
    assert len(asked) == 2 and len(answered) == 1


def test_a_model_that_cannot_write_queries_still_searches(chat, web):
    """AC-381."""
    events, _, _ = chat(None, "ENOUGH")
    assert web.queries == ["check internet"]
    assert [name for name, _ in events] == ["sources", "token", "token", "done"]


@pytest.mark.parametrize("kind", ["documents", "folder"])
def test_files_and_answers_about_them_stay_out_of_the_queries(chat, tmp_path, kind):
    """AC-386."""
    (tmp_path / "lease.txt").write_text("Rent 1840")
    more = {"documents": [{"name": "plan.txt", "text": "Sky-92"}], "folder": str(tmp_path)}
    _, asked, _ = chat("SEARCH: Python", "ENOUGH", history=TALK, **{kind: more[kind]})
    assert "Is Python 3.15 out?" in str(asked[0]["messages"])
    for private in ("Sky-92", "plan.txt", "I am not sure", tmp_path.name):
        assert private not in str(asked), private
