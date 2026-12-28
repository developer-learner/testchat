"""Build the prompt text sent to the model for a follow-up question."""

import logging
from datetime import date
from typing import Dict, List

logger = logging.getLogger(__name__)


def build_followup_prompt(message: str, pages: List[Dict[str, str]]) -> str:
    """Return the full prompt text for a follow-up question in a chat where web pages were read.

    Args:
        message: The user's follow-up question.
        pages: A list of dicts with keys title, url, content, search, and page.

    Returns:
        The complete prompt string to send to the model.
    """
    logger.debug(
        "Building follow-up prompt with %d page(s) for message: %.80s",
        len(pages),
        message,
    )

    lines: List[str] = []

    # First line: today's date followed by a full stop.
    today_str = date.today().isoformat()  # YYYY-MM-DD
    lines.append(f"Today is {today_str}.")

    # Instructions for the model.
    lines.append("")
    lines.append(
        "The pages below were read earlier in this chat. "
        "A number like [3] in an earlier answer means page 3 of the search behind that answer. "
        "When using a page, name it by a Markdown link made of its title and address, "
        "never by a number in brackets. "
        "If the question is not about these pages, answer it without mentioning them."
    )

    # Each page block, in the order given.
    for page_entry in pages:
        lines.append("")
        label = f"Search {page_entry['search']}, page {page_entry['page']}: {page_entry['title']}"
        lines.append(label)
        lines.append(page_entry["url"])
        lines.append(page_entry["content"])

    # The question comes last, unchanged.
    lines.append("")
    lines.append(message)

    return "\n".join(lines)