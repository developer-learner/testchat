"""Prompt builders and reply parser for the two-step search-query flow."""

import datetime
import logging

logger = logging.getLogger(__name__)

_MAX_QUERY_LENGTH: int = 400


def first_request(question: str, conversation: list[dict[str, str]]) -> str:
    """Build the first model request containing date, recent history, and question."""
    today: str = datetime.date.today().isoformat()
    recent: list[dict[str, str]] = conversation[-6:]

    parts: list[str] = [
        f"Today is {today}.\n\n",
        "Conversation history:\n",
    ]

    for msg in recent:
        role: str = msg.get("role", "")
        content: str = msg.get("content", "")[:1000]
        parts.append(f"{role}: {content}\n")

    parts.append(
        f"\nQuestion: {question}\n\n"
        "Generate one or two short search queries for what the question means. "
        "Replace words such as \"yesterday\" or \"that one\" with the actual date "
        "or name meant. Copy names, versions and numbers exactly as written, even "
        "when they look wrong, because newer things exist than you know of. "
        "Put each query on its own line starting with SEARCH: and write nothing else."
    )

    return "".join(parts)


def second_request(question: str, pages: list[dict[str, str]]) -> str:
    """Build the second model request containing date, question, and page summaries."""
    today: str = datetime.date.today().isoformat()

    parts: list[str] = [
        f"Today is {today}.\n\n",
        f"Question: {question}\n\n",
        "Search results:\n",
    ]

    for i, page in enumerate(pages, 1):
        title: str = page.get("title", "")
        content: str = page.get("content", "")[:500]
        parts.append(f"[{i}] {title}\n{content}\n\n")

    parts.append(
        "Copy names, versions and numbers exactly as written, even when they look "
        "wrong, because newer things exist than you know of. "
        "If these pages answer the question, reply with the word ENOUGH. "
        "Otherwise, provide one better query on a line starting with SEARCH:."
    )

    return "".join(parts)


def read_queries(reply: str, most: int) -> list[str]:
    """Extract search queries from a model reply, deduplicating and capping at *most*."""
    seen: set[str] = set()
    queries: list[str] = []

    for line in reply.splitlines():
        stripped: str = line.strip()
        if not stripped.startswith("SEARCH:"):
            continue
        query: str = stripped[len("SEARCH:"):].strip().strip('"').strip("'").strip()
        if not query or len(query) > _MAX_QUERY_LENGTH or query in seen:
            continue
        seen.add(query)
        queries.append(query)
        if len(queries) >= most:
            break

    return queries