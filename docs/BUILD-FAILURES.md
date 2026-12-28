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

## Ideas for Blueprint, not built

- Refuse at the hand-over a brief that names a file a later task changes (1).
- Warn at the hand-over when a brief is over about 2,000 characters (7, 8).
- Give the coder full expected and found values in place of "Use -v to get more diff" (10).
