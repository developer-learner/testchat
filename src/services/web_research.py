"""Turn a question into web pages for the model via a two-step search flow."""

import logging
from typing import Callable

from src.services.search_queries import first_request, second_request, read_queries
from src.services.websearch import search_web, WebSearchError

logger = logging.getLogger(__name__)

_MAX_FIRST_LOOK_QUERIES: int = 2
_MAX_SECOND_LOOK_QUERIES: int = 1
_MAX_QUESTION_LENGTH: int = 400
_MAX_FIRST_LOOK_PAGES: int = 8
_MAX_EXTRA_PAGES: int = 4


def _mix_pages_by_rank(pages_per_query: list[list[dict[str, str]]]) -> list[dict[str, str]]:
    """Interleave pages by rank across queries, deduplicating by URL and capping at 8."""
    seen_urls: set[str] = set()
    mixed: list[dict[str, str]] = []
    max_rank: int = max((len(pqs) for pqs in pages_per_query), default=0)

    for rank in range(max_rank):
        for pqs in pages_per_query:
            if rank < len(pqs):
                url: str = pqs[rank].get("url", "")
                if url not in seen_urls:
                    seen_urls.add(url)
                    mixed.append(pqs[rank])
                    if len(mixed) >= _MAX_FIRST_LOOK_PAGES:
                        return mixed

    return mixed


def research(
    question: str,
    conversation: list[dict[str, str]],
    ask: Callable[[str], str],
) -> tuple[list[str], list[dict[str, str]]]:
    """Run a two-step search flow and return successful queries with their pages.

    The first step generates up to two search queries from the question and
    conversation history, searches them, and mixes results by rank (up to 8).
    The second step asks the model whether more searching is needed; if so,
    one additional query is searched and its fresh pages appended (up to 4 more).

    Args:
        question: The user's question to research.
        conversation: Prior messages as dicts with 'role' and 'content' keys.
        ask: Callable that sends a prompt to the model and returns its reply.

    Returns:
        A tuple of (queries_that_succeeded, collected_pages).

    Raises:
        WebSearchError: If every search attempt in the first look failed.
    """
    # --- First look --------------------------------------------------------
    first_reply: str = ask(first_request(question, conversation))
    queries: list[str] = read_queries(first_reply, _MAX_FIRST_LOOK_QUERIES)

    if not queries:
        queries = [question[:_MAX_QUESTION_LENGTH]]

    pages_per_query: list[list[dict[str, str]]] = []
    successful_queries: list[str] = []
    tried_queries: set[str] = set()

    for query in queries:
        tried_queries.add(query)
        try:
            results: list[dict[str, str]] = search_web(query)
            logger.info("First-look search for %r returned %d page(s)", query, len(results))
            pages_per_query.append(results)
            successful_queries.append(query)
        except WebSearchError:
            logger.warning("First-look search for %r failed", query, exc_info=True)

    if not successful_queries:
        raise WebSearchError("All first-look searches failed")

    all_pages: list[dict[str, str]] = _mix_pages_by_rank(pages_per_query)
    used_urls: set[str] = {page.get("url", "") for page in all_pages}

    # --- Second look -------------------------------------------------------
    second_reply: str = ask(second_request(question, all_pages))
    extra_queries: list[str] = read_queries(second_reply, _MAX_SECOND_LOOK_QUERIES)

    if extra_queries:
        extra_query: str = extra_queries[0]
        if extra_query not in tried_queries:
            try:
                extra_results: list[dict[str, str]] = search_web(extra_query)
                successful_queries.append(extra_query)
                added: int = 0
                for page in extra_results:
                    if added >= _MAX_EXTRA_PAGES:
                        break
                    url: str = page.get("url", "")
                    if url not in used_urls:
                        used_urls.add(url)
                        all_pages.append(page)
                        added += 1
                logger.info(
                    "Second-look search for %r added %d page(s)", extra_query, added
                )
            except WebSearchError:
                logger.warning("Second-look search for %r failed", extra_query, exc_info=True)

    return successful_queries, all_pages