"""The two requests for search queries, and reading the replies (AC-380, AC-381, AC-383, AC-388)."""
from datetime import date

import pytest

from src.services.search_queries import first_request, read_queries, second_request

ALWAYS = (date.today().isoformat(), "SEARCH:", "exactly as written")


def _has(text: str, *parts: str) -> None:
    for part in (*ALWAYS, *parts):
        assert part in text, part


def test_the_first_request():
    """AC-380, AC-388."""
    talk = [{"role": "user", "content": "Is qwen3.8 out?"}, {"role": "assistant", "content": "a" * 1000 + "tail"}]
    text = first_request("check internet", talk)
    _has(text, "check internet", "Is qwen3.8 out?", "a" * 1000)
    assert "tail" not in text


def test_only_the_six_latest_messages_are_shown():
    """AC-380."""
    text = first_request("q", [{"role": "user", "content": f"message {n}"} for n in range(7)])
    _has(text, "message 1", "message 6")
    assert "message 0" not in text
    _has(first_request("alone", []), "alone")


def test_the_second_request():
    """AC-383, AC-388."""
    pages = [{"title": f"Page {n}", "url": f"https://example.org/{n}", "content": f"fact {n} " + "b" * 600 + "tail"} for n in (1, 2)]
    text = second_request("what is new", pages)
    _has(text, "what is new", "Page 1", "fact 1", "Page 2", "fact 2", "ENOUGH")
    assert "tail" not in text


@pytest.mark.parametrize("reply,most,queries", [
    ("SEARCH: one\nSEARCH: two\nSEARCH: three", 2, ["one", "two"]),
    ("SEARCH: one\nSEARCH: two", 1, ["one"]),
    ('Sure!\n  SEARCH: "one"\nSEARCH: one\nSEARCH: two', 2, ["one", "two"]),
    ("SEARCH: " + "x" * 401 + "\nSEARCH:  \nSEARCH: " + "y" * 400, 2, ["y" * 400]),
    ("ENOUGH", 1, []),
    ("", 2, []),
])
def test_queries_are_read_from_a_reply(reply, most, queries):
    """AC-380, AC-381."""
    assert read_queries(reply, most) == queries
