"""The wording of a follow-up question about remembered web pages (AC-393)."""
from datetime import date

from src.services.followup_prompt import build_followup_prompt
from src.services.web_pages import keep, load_recent


def _page(n: int, content: str) -> dict[str, str]:
    return {"title": f"Page {n}", "url": f"https://example.org/{n}", "content": content}


def test_build_followup_prompt_includes_date_pages_and_question_last(monkeypatch, tmp_path):
    """AC-393: local date, labelled pages, pages named by a link, question last."""
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "threads.json"))
    pages = load_recent([keep([_page(1, "fact alpha"), _page(2, "fact beta")])])
    prompt = build_followup_prompt("What did the second page say?", pages)
    lines = prompt.splitlines()
    assert lines[0] == f"Today is {date.today().isoformat()}."
    assert "Markdown link" in prompt, f"the model is not asked for links: {prompt}"
    for n, fact in ((1, "fact alpha"), (2, "fact beta")):
        assert f"Search 1, page {n}: Page {n}" in lines, f"label of page {n} not on its own line: {lines}"
        assert f"https://example.org/{n}" in lines and fact in lines, f"page {n} incomplete: {lines}"
    assert lines.index("fact alpha") < lines.index("Search 1, page 2: Page 2")
    assert prompt.rstrip().endswith("What did the second page say?")
