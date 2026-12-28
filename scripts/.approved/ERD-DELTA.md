# ERD-DELTA v164 — Better web search

`chat.py` hands the question to `web_research.py`, which asks the chat's model for queries (worded and read by `search_queries.py`), searches them through `websearch.py`, and asks once more whether the pages are enough. A reply counts as a query only behind the word `SEARCH:`, so a model that cannot do this falls back to the typed question.

## Changed acceptance criteria

- AC-380: WHEN a question is sent with web search on, Testchat SHALL ask the chat's own model for one or two search queries, giving it the question, the six most recent messages and today's date, and search for those instead of the typed words.
- AC-381: IF the model gives no usable query, Testchat SHALL search for the typed question, shortened to 400 characters.
- AC-382: WHEN two queries were searched, Testchat SHALL use the best pages of both in turn, each page once and at most eight.
- AC-383: WHEN the first pages are in, Testchat SHALL ask the model once whether they answer the question, and IF it names another query SHALL search for it once and add at most four new pages.
- AC-384: IF a search fails, Testchat SHALL go on with the others, and IF all of them fail it SHALL answer without the web and say that web search is unavailable.
- AC-385: WHEN the web was searched, Testchat SHALL name the queries it used in the `sources` event, such that the page can show them.
- AC-386: WHILE a chat's question comes with documents, images or a folder, Testchat SHALL write queries only from what the user typed, such that no file text, file name, folder name or earlier answer is part of the request for them.
- AC-387: WHEN a page is found, Testchat SHALL give the model the found passage followed by the text of the page, up to 4000 characters in all.
- AC-388: WHEN Testchat asks for a query, it SHALL tell the model to copy names, versions and numbers from the conversation exactly.
- AC-389: WHEN the model answers from web pages, Testchat SHALL tell it today's date.

## Superseded acceptance criteria

- AC-232: narrowed. The query is written from the user's own messages (AC-386), not only the question.
- AC-241: narrowed. The query is the question alone only when the model gives none (AC-381).
- AC-252: narrowed as AC-241.
- AC-278: narrowed as AC-241.

## Changed files

- `src/services/websearch.py` — EDIT
- `src/services/search_queries.py` — NEW
- `src/services/web_research.py` — NEW
- `src/api/chat.py` — EDIT

## Test-to-file mapping

* `tests/test_websearch_service.py::test_search_returns_at_most_eight_sources` -> `src/services/websearch.py`
* `tests/test_websearch_service.py::test_page_text_follows_the_found_passage` -> `src/services/websearch.py`
* `tests/test_websearch_service.py::test_source_content_capped` -> `src/services/websearch.py`
* `tests/test_websearch_service.py::test_the_answer_knows_the_date` -> `src/services/websearch.py`
* `tests/test_web_research.py::test_queries_are_written_from_the_conversation` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_without_a_usable_query_the_question_is_searched` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_a_long_question_is_shortened_for_the_search` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_at_most_two_different_queries` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_pages_of_both_queries_are_mixed_without_repeats` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_a_second_look_when_the_pages_fall_short` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_a_second_look_adds_at_most_four_pages` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_a_second_look_never_repeats_a_search` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_one_failed_search_does_not_stop_the_others` -> `src/services/web_research.py`
* `tests/test_web_research.py::test_every_search_failing_is_reported` -> `src/services/web_research.py`
* `tests/test_search_queries.py::test_the_first_request` -> `src/services/search_queries.py`
* `tests/test_search_queries.py::test_only_the_six_latest_messages_are_shown` -> `src/services/search_queries.py`
* `tests/test_search_queries.py::test_the_second_request` -> `src/services/search_queries.py`
* `tests/test_search_queries.py::test_queries_are_read_from_a_reply` -> `src/services/search_queries.py`
* `tests/test_web_research.py::test_a_follow_up_is_searched_by_its_meaning` -> `src/api/chat.py`
* `tests/test_web_research.py::test_a_model_that_cannot_write_queries_still_searches` -> `src/api/chat.py`
* `tests/test_web_research.py::test_files_and_answers_about_them_stay_out_of_the_queries` -> `src/api/chat.py`
* `tests/test_folder_chat.py::test_folder_with_web_documents_and_history` -> `src/api/chat.py`
* `tests/test_context_use.py::test_count_with_folder_web_documents_and_history` -> `src/api/chat.py`
* `tests/test_context_use.py::test_count_with_web_search_and_documents` -> `src/api/chat.py`

## Task DAG

Task order: T19 (src/services/websearch.py) -> T21 (src/services/search_queries.py) -> T20 (src/services/web_research.py) -> T12 (src/api/chat.py)

## Coder briefs (verbatim)

### T19 — src/services/websearch.py

Edit src/services/websearch.py. `search_web`, its two limits and one line of `build_prompt` change; `is_configured` and the error handling stay.

- At most 8 results: `MAX_SOURCES` is 8 and is still sent as `max_results`.
- The request also asks for the text of each page: `include_raw_content` with the value `"text"`.
- The service then returns `raw_content` for each result: a string, or null when it has none.
- A source keeps exactly the keys `title`, `url` and `content`. Its `content` is the result's `content`, and when `raw_content` is a non-empty string, a newline and that text after it. The whole is cut to `MAX_CONTENT_CHARS`, which is now 4000.
- The text of `build_prompt` starts with the line `Today is YYYY-MM-DD.`, holding today's local date. The rest of its text stays as it is.

Check: `pytest tests/test_websearch_service.py`.

### T21 — src/services/search_queries.py

Create src/services/search_queries.py: the wording of two requests to the model, and the reading of its replies. No network, no model call. Type hints, a docstring, small functions.

A page is a plain `dict[str, str]` with `title`, `url`, `content`. A message is a `dict[str, str]` with `role` and `content`.

- `first_request(question: str, conversation: list[dict[str, str]]) -> str` holds today's date as YYYY-MM-DD, the six most recent messages of `conversation` (it is oldest first) with the role of each and its content cut to 1000 characters, and the question. It asks for one or two short search queries for what the question means, with words such as "yesterday" or "that one" replaced by the date or name meant, each on its own line starting with `SEARCH:`, and nothing else.
- `second_request(question: str, pages: list[dict[str, str]]) -> str` holds today's date, the question, and of each page the title and the first 500 characters of the content. It asks for the word `ENOUGH` if these pages answer the question, or else for one better query on a line starting with `SEARCH:`.
- Both also tell the model to copy names, versions and numbers `exactly as written`, even when they look wrong, because newer things exist than it knows of.
- `read_queries(reply: str, most: int) -> list[str]` returns the queries in a reply, in order. A query is what follows `SEARCH:` on a line, without surrounding spaces or quotation marks. Leave out empty ones, ones over 400 characters and repeats. Return at most `most`.

Check: `pytest tests/test_search_queries.py`.

### T20 — src/services/web_research.py

Create src/services/web_research.py: it turns a question into web pages for the model. Type hints, a docstring, small functions.

One public function:
`research(question: str, conversation: list[dict[str, str]], ask: Callable[[str], str]) -> tuple[list[str], list[dict[str, str]]]`
It returns every query whose search worked, in the order searched, and the pages found. A page is a plain `dict[str, str]` with `title`, `url`, `content`; use that type everywhere, with no class. `ask(prompt)` returns the model's reply, or "" when that failed. It is called exactly twice.

Use `first_request`, `second_request` and `read_queries` from src/services/search_queries.py, and `search_web(query)` from src/services/websearch.py, which returns a list of pages or raises `WebSearchError`.

First look
- Ask with `first_request` and read at most 2 queries. With none, the query is the question cut to 400 characters.
- Search each. Skip one that raises WebSearchError; if all did, raise WebSearchError.
- Mix the pages by rank: the first page of each query, then the second of each, and so on. Use each url once and stop at 8 pages. This limit is for the first look only.

Second look
- Ask with `second_request` and those pages, and read at most 1 query. None means the pages are enough.
- Search it only if the first look did not try it. A query that failed there counts as tried and is not searched again.
- If this search fails, go on without it.
- Go through its pages in order, leave out urls already used, and add the first 4 that remain after the others. So the result holds up to 12 pages: 8 and then 4 gives 12, 1 and then 4 gives 5.

Check: `pytest tests/test_web_research.py`. The `chat` tests come later.

### T12 — src/api/chat.py (replaces)

Edit src/api/chat.py: use the new `research` function for web search. Everything else in the file stays.

In `event_generator`, under `if request.web:`, replace the call of `websearch.search_web(request.message)` by `web_research.research(question, conversation, ask)` from src/services/web_research.py. It returns `(queries, sources)`: a list of strings, and a list of `dict[str, str]` with `title`, `url`, `content` as before. It raises `websearch.WebSearchError` like before, so the notice for a failed search stays as it is.

- `question` is `request.message`: the typed words, never `prompt_message`, which may hold documents.
- `conversation` is `history_dicts`. When the request has documents, images or a folder, pass only its entries whose `role` is "user": earlier answers may repeat what is in the files.
- `ask` is a small function in `event_generator` that takes a prompt string and returns the model's reply as one string. It calls `llm_mod.stream_reply` with that prompt as the message, no history, no images and no tools, but with the same `endpoint_override`, `model` and, when `pinned_identity` is set, `model_identity` as the answer itself. The stream yields tuples: join the second part of those whose first part is "token", ignore the others. If one has the first part "error", return "".
- The `sources` event gets one more key, `queries`, holding the returned list. `sources` stays as it is, numbered from 1.

These requests send nothing else to the browser: no tokens, thoughts or counts.

Check: `pytest tests/test_web_research.py tests/test_websearch_api.py tests/test_folder_chat.py tests/test_context_use.py`.
