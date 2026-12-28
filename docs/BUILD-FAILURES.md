# Testchat build failure log

One row per failure while the local coder (Qwen) builds. Started 2026-12-28 at the
user's request, so causes can be counted and Blueprint improved.
Cause: CODER (Qwen's code), TPM (Claude's instructions or tests), BLUEPRINT, NIGHT
MANAGER, MACHINE. A failure with several causes lists the main one first.

## Milestone 2: better web search

| # | When (IST) | Job | File | What failed | Cause | Why | Fix |
|---|---|---|---|---|---|---|---|
| 1 | 28 Dec 15:41 | 40 | plan | Plan refused, no code written | TPM, BLUEPRINT | A brief named a file that a later task changes. The planner was then asked twice to repair a frozen brief, which it cannot do. | Reworded. Idea: refuse this at the hand-over, before the planner. |
| 2 | 28 Dec 15:43 | 41 | web_research.py, attempt 1 | Type check | CODER, TPM | Qwen made a Page type but passed plain dicts. The brief never said what a page is. | Brief states the types. |
| 3 | 28 Dec 15:43 | 41 | web_research.py, attempt 2 | Type check | CODER, BLUEPRINT | Moved the mismatch instead of removing it. It was not told that a test failed too. | D-323: types and tests reported together. |
| 4 | 28 Dec 15:43 | 41 | web_research.py, attempt 3 | Qwen refused the brief | BLUEPRINT | The planner's new brief asked for `Any`, which Blueprint's own rules forbid. Qwen was right. | D-323: the planner sees those rules. |
| 5 | 28 Dec 15:59 | 42 | web_research.py, attempt 1 | 3 tests | CODER | Second look added more than 4 pages, repeated a failed search, left its query out of the list. All three were in the brief. | None needed: Qwen fixed all three on attempt 2 once it was told. |
| 6 | 28 Dec 16:07 | 43 | web_research.py, attempt 1 | Did not parse | CODER | A slip in line 9. | Hides every other fault until the next try. |
| 7 | 28 Dec 16:07 | 43 | web_research.py, attempt 2 | 2 tests | TPM, CODER | Same two rules as in failure 5. The brief was at the size limit (2,484 of 2,500), with these rules last. | Job split into two small files. |
| 8 | 28 Dec 16:07 | 43 | web_research.py, planner | Planner's new brief refused twice | BLUEPRINT, TPM | It was over 2,500 characters. A brief near the limit leaves the planner no room to add anything. | Idea: warn at hand-over above about 2,000. |
| 9 | 28 Dec 16:14 | 44 | web_research.py, attempt 1 | 2 tests | CODER | Listed the wrong queries as searched and left notes to itself in the code ("Let me restructure slightly"). | Fixed on attempt 2. |
| 10 | 28 Dec 16:14 | 44 | web_research.py, attempts 2 and 3 | 1 test | TPM, BLUEPRINT | Took "stop at 8 pages" as the limit for the whole search; the brief never said 12 in all. The message cut off the page numbers ("Use -v to get more diff"), so it guessed. | Brief says 12; the tests now print what was found. Idea: Blueprint shows full lists. |
| 11 | 28 Dec 16:14 | 44 | web_research.py, attempt 4 | Types and 2 tests | BLUEPRINT, CODER | After the planner's advice, Qwen rewrote a helper that was right and broke it. | Same as 10. The type error and the tests were reported together, as D-323 intends. |

Found by reading, not by a failure:

| # | File | What | Cause |
|---|---|---|---|
| a | web_research.py | The second query was searched but not listed | CODER; a test catches it, hidden by failure 2 |
| b | web_research.py | The second look can add more than 4 pages | CODER; my test missed it (TPM) |
| c | first request | Qwen's query changed "qwen3.8" to "Qwen3 8B" (job 42, 3 of 3 tries) | TPM; the brief never said to copy names exactly. Now 3 of 3 right |
| d | final answer | Did not know today's date | TPM; not in the brief |

## Count (11 failures, jobs 40 to 45)

| Main cause | Failures | Rows |
|---|---|---|
| CODER | 5 | 2, 3, 5, 6, 9 |
| TPM | 3 | 1, 7, 10 |
| BLUEPRINT | 3 | 4, 8, 11 |

The TPM also had a share in 2 and 8, Blueprint in 1, 3 and 10, the coder in 7 and 11.

Job 45: all four files accepted on the first attempt, all written by Qwen with no code
supplied (.measurement/assessment-v164.json: independent 4 of 4).

## What changed the result

1. Two small files in place of one crowded one. The brief at 2,484 characters failed; the two at about 1,600 passed.
2. Totals stated outright ("8 and then 4 gives 12").
3. Tests that print what was found, not a cut-off list.

## Changes in Blueprint, built 2026-12-28 (D-324)

- Refuse at the hand-over a brief that names a file a later task changes (1).
- Warn at the hand-over when a brief is over about 2,000 characters (7, 8).
- Give the coder full expected and found values in place of "Use -v to get more diff" (10).

# Remembering web pages (v165), jobs 46–48, 2026-12-28

| # | Job | What failed | Main cause |
|---|---|---|---|
| 12 | 46 | Refused at the hand-over: a new file not declared, a required section missing. Nothing built. | TPM |
| 13 | 47 | T22 failed 4 attempts: the brief gave a line that fixes the data folder at import, so tests wrote to a read-only place. | TPM |
| 14 | 48 | T1 attempt 1: Qwen repeated three lines, the script did not parse. Fixed on attempt 2. | CODER |

Job 48 passed. Authorship (assessment-v165.json): independent 2 (web_pages.py, answers.js),
guided 2 (threads.py, chat.py), supplied 1 (app.js: all 9 compared lines stood in what Qwen was given).
The briefs carried finished lines of code, against the words-only rule.

Found in review, not covered by the tests:
- Page numbers shift after a second search ([3] becomes [11]) and follow-up answers show no list of pages.
- web_pages.forget_unused skips an unreadable chats file and then deletes pages still in use;
  kept_files.py stops instead.

Rebuild with words-only instructions, two faults fixed (web-pages-v165b):

| # | Job | What failed | Main cause |
|---|---|---|---|
| 15 | 49 | Plan refused, nothing coded: one test file imported a module of a later task. The hand-over check did not catch it. | TPM (share: BLUEPRINT, late refusal) |
| 16 | 50 | T22 attempt 1: an error skipped without a word (house rule). | CODER |
| 17 | 50 | T22 attempt 2: behaviour right, two type mix-ups (text called a set, a number put in a date). | CODER |
| 18 | 50 | T22 attempt 3: Qwen stopped, because the house rule "use pydantic for data" clashes with the agreed plain dicts. The brief did not say which wins. | TPM (share: BLUEPRINT, a type slip should get one plain retry before the planner) |
| 19 | 51 | T22 attempt 1: the same skipped error again. | CODER |
| 20 | 51 | T22 attempts 2 and 3: Qwen looked only at normal files; the test uses a folder as the unreadable one, which the brief did not say. | TPM |
| 21 | 51 | T12 attempt 1: used a name before it was set. | CODER |
| 22 | 51 | T1 failed 4 attempts: "pages, the id" was read as a list, or as an entry named id. The brief did not state the value's shape. The planner's revision did not see it. | TPM |

Found by reading job 51's code, not by its tests (tests added since): remembered pages were left out
in chats with a connected folder, and were added on top of a new search.
| 23 | 52 | T22 attempt 1: the skipped error, third time. | CODER |
| 24 | 52 | T12 attempts 1 and 3: used names before they were set. | CODER |
| 25 | 52 | T12 attempts 2 and 4: put the id in a list. The same unclear wording as 22, corrected in one file only. | TPM |
| 26 | 53 | T22 attempts 1 to 3: clean-up rule wrong twice, then a type mix-up. Passed on attempt 4. | CODER |
| 27 | 53 | T12 attempt 1: kept the short list for the screen (no page text) instead of the full sources. My sentence put the two lists side by side. | TPM (share: CODER) |
| 28 | 53 | T12 attempts 2 to 4: repaired the wrong place, following a wrong diagnosis by the planner. | BLUEPRINT (planner), share CODER |

Root cause behind 25, 27 and 28: the instructions declared chat.py as depending on threads.py only, so
Qwen was never shown web_pages.py and followup_prompt.py, the two files it had to call. TPM.
Not yet corrected.

One build with another coder, at the CEO's request: Qwen 3.8 27B (MTPLX :8002), coder and planner. Job 54, 2026-12-28.
Usual coder (Qwen4 35B A3B) put back afterwards. The missing link from the note above was corrected first, but the
build never reached chat.py, so that correction is untested.

| # | Job | What failed | Main cause |
|---|---|---|---|
| 29 | 54 | T22 attempt 1: searches numbered from the newest, against the brief. Corrected on attempt 2. | CODER (27B) |
| 30 | 54 | T22, final code: looked for ids under an invented entry "page_ids" in the chats file. The brief says "appears in no chats file", not that the id may stand anywhere in its text. | TPM, share CODER (27B) |
| 31 | 54 | T22, final code: skipped anything that is not a normal file, though the brief says that must stop the clean-up. | CODER (27B) |

The clean-up rule in T22 has now tripped both models. The 35B passed the file on attempts 4, 2 and 4 in jobs 51, 52, 53.
| 32 | 54 | The 27B was also seated as planner, a role it is not meant for (user). Its one diagnosis was wrong, before the last tries. | TPM (setup) |

Job 55, 2026-12-28 (night manager runs it, Claude TPM, Qwen4 35B coder and planner): PASSED, full suite green, 0 planner calls.
Two changes made the difference: the clean-up rule says to read the chats as plain text, and chat.py is declared as
depending on the two files it calls.

| # | Job | What failed | Main cause |
|---|---|---|---|
| 33 | 55 | T22 attempt 1: clean-up went on after an unreadable file. Fixed on attempt 2. | CODER |
| 34 | 55 | T12 attempt 1: overlapping edit blocks, nothing written. Fixed on attempt 2. | CODER |
| 35 | 55 | T1 attempt 1: sent the pages of the edited-away reply. Fixed on attempt 2. | CODER |

CORRECTION to the authorship figures above. Measured against the instructions alone, lines standing in them:
job 48: web_pages 6 of 111, threads 3 of 4, chat 7 of 14, answers 0 of 1, app.js 2 of 9 (not 9 of 9).
job 55: 3 of 202 in all. authorship.py counts the coder's own earlier attempt as "given" when a file needs a retry,
so it called app.js "supplied" in both jobs. BLUEPRINT fault, not yet fixed.

Known limit: 12 pages in all. A search that brings 12 pages pushes every earlier page out.

## Reassessment of rows 15 to 35, 2026-12-28 (asked for by the user)

Eight rows named the TPM first. Four stand (15, 25, 27, 32). Rows 18 and 22 are BLUEPRINT: a house rule clashed with
the agreed data, and the coder is never shown the agreed data definitions, which did say "id, 32 characters".
Row 30 is CODER: it invented an entry. Row 20 is unclear. New count: CODER 13, TPM 4, BLUEPRINT 3, unclear 1.
Coder slips are the most frequent but mostly repaired on the next try. What stopped builds was mainly TPM and Blueprint.

- The planner was asked 7 times and answered "the instructions are wrong" 7 times. In the 5 that could be checked
  against the code (jobs 50, 51 T1, 52, 53 T12, 54) it did not name the real cause once.
- The words-only briefs also dropped the types of inputs and results. Those are interface, not implementation. Job 48 had
  them and its first file passed at once; jobs 50 to 52 failed on types and on text against list.
- The clean-up rule already existed, tested, in kept_files.py. A second version was ordered instead of sharing it.

# Code colouring and maths (v166), jobs 56–58, 2026-12-28

Third-party libraries stored unchanged in `src/static/vendor/` before the build (PR #38, not Qwen's work):
KaTeX 0.19.4 (MIT) and highlight.js 11.13.0 (BSD-3-Clause).
Blueprint plane: `6f40b2a` (D-330 to D-332).

| # | Job | What failed | Main cause |
|---|---|---|---|
| 36 | 56 | Cancelled before build: a duplicate `HANDOFF-books-and-email.md` at the repo root triggered Night manager's unsaved-work guard. | TPM (setup) |
| 37 | 57 | T26 (`math.js`) failed 2 attempts + planner consult: two tests put LaTeX backslashes (`\frac`, `\url`) inside JS string literals, and Qwen's line-by-line scan broke multi-formula and multi-line inputs. | TPM, share CODER |

Job 58, 2026-12-28 (Night manager, Qwen4 35B coder): PASSED, full suite green in 4 minutes, 0 planner calls.
All 6 files passed on attempt 1 (`math.js`, `code-colours.js`, `markdown.js`, `decode.js`, `code-math.css`, `index.html`),
measured as 6 of 6 independent (`0` lines supplied) in `.measurement/assessment-v166.json`.

Today's Blueprint repairs (D-330 to D-332):
- D-330 (missing dependency links refused): active at hand-over, 14 edges checked clean.
- D-331 (changed data definitions reach coder): not triggered (no schema changes in v166).
- D-332 (planner sees code and must quote faulty line): triggered in job 57; rejected a misquoted line on attempt 1 and accepted an exact quote on attempt 2, giving `coder_error` (partly right on `math.js`, missed the two TPM test escaping bugs).
