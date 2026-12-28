# ERD-DELTA v165 — Remember web pages for follow-ups

`web_pages.py` saves each search's fetched pages (`title`, `url`, `content`) as a JSON file in `data/web-pages/<id>.json` (beside `threads.json`, matching `kept_files.py`), cleans up unused files older than 7 days and loads up to 12 distinct remembered pages newest-search-first, each labelled with its search and place. `followup_prompt.py` words the follow-up request. `chat.py` saves search pages, includes `pages` in the `sources` SSE event, and injects remembered pages when `web` is false and `pages` ids are sent. `threads.py`, `answers.js`, and `app.js` persist, switch, and send those `pages` ids on follow-up turns.

## Changed acceptance criteria

- AC-390: WHEN a web search finds pages, Testchat SHALL save those pages (`title`, `url`, `content`) in a JSON file beside the chats and include its 32-character hex id as `pages` in the `sources` event and on the saved reply, also when that reply breaks off, such that `threads.json` holds only the id while saving chats stays fast.
- AC-391: IF saving the page file fails on disk, Testchat SHALL log a warning and still send the web-informed answer without a `pages` id, such that a disk error never stops a web search.
- AC-392: WHILE a kept page file is older than a week and no chat or backup of the chats names its id, Testchat SHALL remove it at the next save; IF any of those chat files cannot be read, it SHALL remove nothing and still save the new pages, such that every page file still in use stays.
- AC-393: WHEN a follow-up question is sent with web search off in a chat that has remembered pages, Testchat SHALL load them from the earlier replies' `pages` ids and give the model today's date and those pages before the question, without running a new web search or showing a new source-links block, and SHALL label each page with its search and its place in that search and ask for pages to be named by a link with their title, such that a page keeps its label after later searches and the user can open what an answer cites.
- AC-394: WHEN a chat has remembered pages from several searches, Testchat SHALL give the model the latest search's pages first in their original order followed by earlier pages, each URL at most once (newest winning) and at most 12 pages in all, skipping any missing or invalid page file without error.
- AC-395: WHEN a follow-up question is sent with web search on in a chat that already has remembered pages, Testchat SHALL run a fresh web search without putting remembered page text into the query requests, and save the newly found pages on the new reply.
- AC-396: WHEN the page is reloaded, an earlier question is edited, a chat is continued from a reply in a new chat, or an answer is switched with "Ask again", Testchat SHALL keep and send only the `pages` ids belonging to the replies up to that point.
- AC-397: WHEN a thread is saved and loaded through `/api/v1/threads`, Testchat SHALL round-trip optional 32-hex `pages` ids on replies and alternate answers, reject invalid `pages` values with 422, and load older chats without `pages` unchanged.

## Superseded acceptance criteria

- None.

## Changed files

- `src/services/web_pages.py` — NEW
- `src/services/followup_prompt.py` — NEW
- `src/api/threads.py` — EDIT
- `src/api/chat.py` — EDIT
- `src/static/answers.js` — EDIT
- `src/static/app.js` — EDIT

## Test-to-file mapping

* `tests/test_web_pages.py::test_keep_and_load_recent_roundtrip` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_load_recent_orders_latest_first_dedupes_and_caps_at_twelve` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_load_recent_skips_missing_invalid_and_corrupt_ids` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_forget_unused_removes_old_unreferenced_pages_and_keeps_referenced` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_nothing_is_removed_while_a_chats_file_cannot_be_read` -> `src/services/web_pages.py`
* `tests/test_web_pages.py::test_a_page_keeps_its_label_after_a_later_search` -> `src/services/web_pages.py`
* `tests/test_followup_prompt.py::test_build_followup_prompt_includes_date_pages_and_question_last` -> `src/services/followup_prompt.py`
* `tests/test_web_pages.py::test_threads_roundtrip_and_validate_pages_id` -> `src/api/threads.py`
* `tests/test_web_pages.py::test_web_search_keeps_pages_and_followup_sends_them_without_searching` -> `src/api/chat.py`
* `tests/test_web_pages.py::test_followup_with_multiple_searches_caps_at_twelve_newest_first` -> `src/api/chat.py`
* `tests/test_web_pages.py::test_followup_with_missing_page_id_still_answers` -> `src/api/chat.py`
* `tests/test_web_pages.py::test_new_web_search_does_not_leak_remembered_pages_into_queries` -> `src/api/chat.py`
* `tests/test_web_pages.py::test_remembered_pages_come_along_with_a_folder_and_documents` -> `src/api/chat.py`
* `tests/test_web_pages.py::test_disk_error_while_keeping_pages_does_not_break_web_search` -> `src/api/chat.py`
* `tests/test_web_research.py::test_a_follow_up_is_searched_by_its_meaning` -> `src/api/chat.py`
* `tests/test_web_research.py::test_a_model_that_cannot_write_queries_still_searches` -> `src/api/chat.py`
* `tests/test_web_research.py::test_files_and_answers_about_them_stay_out_of_the_queries` -> `src/api/chat.py`
* `tests/test_ui_web_pages.py::test_followup_and_reload_send_remembered_pages_to_model` -> `src/static/app.js`
* `tests/test_ui_web_pages.py::test_edit_and_branch_only_remember_pages_up_to_that_point` -> `src/static/app.js`
* `tests/test_ui_web_pages.py::test_ask_again_preserves_each_answers_pages` -> `src/static/app.js`
* `tests/test_ui_web_pages.py::test_a_reply_that_breaks_off_keeps_its_pages` -> `src/static/app.js`

## Task DAG

Task order: T22 (src/services/web_pages.py) -> T25 (src/services/followup_prompt.py) -> T23 (src/api/threads.py) -> T12 (src/api/chat.py) -> T24 (src/static/answers.js) -> T1 (src/static/app.js)

`src/services/followup_prompt.py` depends on `src/services/web_pages.py`
`src/api/threads.py` depends on `src/services/followup_prompt.py`
`src/api/chat.py` depends on `src/api/threads.py`
`src/api/chat.py` depends on `src/services/web_pages.py`
`src/api/chat.py` depends on `src/services/followup_prompt.py`
`src/static/answers.js` depends on `src/api/chat.py`
`src/static/app.js` depends on `src/static/answers.js`

## Coder briefs (verbatim)

### T22 — src/services/web_pages.py (new)

Create src/services/web_pages.py. It stores the web pages a search found, beside the chats, and loads them for follow-up questions. A page is a dict of strings with the keys title, url and content; plain dicts are agreed here, so no pydantic model. Two constants: UNUSED_DAYS is 7 and MAX_REMEMBERED_PAGES is 12.

folder() gives the folder web-pages next to the chats file. The chats file is named by the environment variable TESTCHAT_DATA, or data/threads.json without it. Read the variable on every call.

keep(pages) saves the list as one JSON file in that folder and returns its id: 32 random lowercase hex characters, also the file's name before .json. It makes the folder if needed, writes under a temporary name first and then renames, and calls forget_unused(). An empty list saves nothing and returns an empty string. Disk errors in saving go to the caller.

forget_unused() removes page files older than UNUSED_DAYS that no chat uses. Work out the age in plain seconds. The chats files are everything beside the chats whose name starts with the chats file's name, backups included. Read each as plain text; do not take its contents apart. A page file is in use when its id stands anywhere in any of those texts. If one of them cannot be read, even because it is a folder, log a warning and remove nothing at all. Log every error you catch, also while clearing away a temporary file.

load_recent(page_ids, limit) takes ids oldest search first; limit defaults to MAX_REMEMBERED_PAGES. It returns at most limit pages: the last id's pages first, in saved order, then those of the id before it. The same url comes once, from the newest search. Each page also gets two strings: search, the place of its id in page_ids, and page, its place in the saved list, both counted from 1. Skip an id that is not 32 hex characters, a missing file, and one that does not hold a JSON list.

### T25 — src/services/followup_prompt.py (new)

Create src/services/followup_prompt.py with one function, build_followup_prompt(message, pages). It returns the text the model gets when a follow-up question comes in a chat where web pages were read before. message is the question. pages is a list of dicts of strings with the keys title, url, content, search and page.

The first line is: Today is, the local date as YYYY-MM-DD, and a full stop.

Then come these instructions for the model, in clear words: the pages below were read earlier in this chat; a number like [3] in an earlier answer means page 3 of the search behind that answer; when using a page, name it by a Markdown link made of its title and address, never by a number in brackets; if the question is not about these pages, answer it without mentioning them.

Then each page in the order given: one line with its label, like "Search 2, page 3: Title", made from search, page and title; the address on the next line; then the content, starting on its own line. Leave an empty line between pages.

The question comes last, unchanged.

### T23 — src/api/threads.py (replaces)

Edit src/api/threads.py. A saved reply may carry pages, the id of its kept web pages, and so may each of its other answers. It is optional and follows the same rule as the picture id: 32 lowercase hex characters, anything else is refused with 422. A chat without it loads and saves as before. Everything else in the file stays unchanged.

### T12 — src/api/chat.py (replaces)

Edit src/api/chat.py. Web pages found by a search are kept, and follow-up questions get them back. The module src.services.web_pages stores and loads the pages, and build_followup_prompt in src.services.followup_prompt does the wording. Everything else stays unchanged.

The chat request takes a new optional field pages: a list of at most 100 strings, empty by default. These are ids of kept pages from earlier replies, oldest first.

With web search on: once the research has found its sources, give those sources, complete with their page text, to web_pages.keep. The short numbered list in the sources event has no text, so it is not what is kept. web_pages.keep returns one text string, the id. Add that string as it is, not in a list, to the data of the sources event under the name pages. If keeping fails with an OSError, log a warning and go on: the event then has no pages entry and the answer still comes. Ids in the request are ignored when web search is on: neither the research nor the answer gets remembered pages.

With web search off and ids in the request, whether or not documents or a folder come along: load the pages with web_pages.load_recent. If there are any, the text for the model becomes what build_followup_prompt makes from the text prepared so far, documents and folder included, and those pages as load_recent returned them. If there are none, the text stays as it was. No sources event is sent in this case.

### T24 — src/static/answers.js (replaces)

Edit src/static/answers.js. A reply can now carry pages, the id of its kept web pages. It belongs to one answer, like the sources do: when the user switches between answers, it must move with the answer. Everything else in the file stays unchanged.

### T1 — src/static/app.js (replaces)

Edit src/static/app.js. The data of the sources event can now have an entry named pages, beside sources and notice. Its value is one text string of 32 characters, the id of the web pages the server kept; it is not a list. Everything else in the file stays unchanged.

Remember that id while the reply streams, just as the sources of that event are remembered, and start each question without one. Save that same string on the reply, also under the name pages, wherever the reply's sources are saved: when the reply is finished, when it ends in an error with part of the text kept, and when the connection breaks with part of the text kept. A reply without an id gets no pages entry.

When a question is sent, collect the ids of the earlier replies in this chat that come before the question, oldest first: one string per reply that has one. Use all the earlier replies, not only the ones that fit in the history. Send the last 100 of them as pages in the chat request. Without any, leave pages out of the request.
