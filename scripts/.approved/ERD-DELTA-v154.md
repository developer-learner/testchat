# ERD-DELTA v154 — Ask again, copied chats, dates, unsent text and quick jump (ratify, D-63)

Records a direct change (D-132) the CEO asked for and accepted on 2026-12-25. No coder work.

The answer on show is the message itself, so history, search, copy and saving need no special case. The other answers wait in the message's optional `others`, oldest first, and `pick` is the place of the shown one among them. `answers.js` owns them, the menu and the compare view; `app.js` sends a repeat through the same `sendMessage` as a normal question. `copied_from` on the last copied message marks where a copied chat leaves its original. All new stored fields are optional: chats saved before v154 load unchanged. `drafts.js` keeps unsent text in the browser. `jump.js` is the quick jump.

Host check `browser`: run the frozen UI suite on the Mac.

## Changed acceptance criteria

- AC-312: WHEN the user asks a stored question again with a ready model, Testchat SHALL send the same question with the history that came before it to that model and keep the new answer beside the earlier ones, such that the new answer is on show, no earlier answer or later message is lost, and the model picked for the chat stays as it was.
- AC-313: WHEN a question is asked again, Testchat SHALL send the files it was asked with and search the web only if the answer on show had web sources, such that the text, files and web button waiting for the next message stay as they are.
- AC-314: WHEN the user chooses all other models, Testchat SHALL ask them one after another, such that no two answer at once, and IF one fails or the user presses Stop Testchat SHALL ask no further ones.
- AC-315: IF a repeat gets no answer, Testchat SHALL show the reason and the earlier answer, such that nothing stored has changed, and IF it is stopped or cut off part way Testchat SHALL keep the part received as one more answer.
- AC-316: WHILE a reply has more than one answer, Testchat SHALL show which one is on show and let the user move between them, such that the choice and every answer are still there after a reload and only the answer on show is sent as history or found by search.
- AC-317: WHEN the user presses Compare, Testchat SHALL show every answer side by side with its model, and WHEN the user picks one there Testchat SHALL put it on show, such that the view is closed and the chat continues from that answer.
- AC-318: WHEN the ask-again menu opens, Testchat SHALL check which models are ready, such that the menu lists a model started since the page loaded, and IF none is ready it says so.
- AC-319: WHILE a question has no answer and none is on its way, Testchat SHALL offer to get one, such that the answer is stored directly after that question.
- AC-320: WHEN the user continues from a reply in a new chat, Testchat SHALL open a copy of the chat up to that reply with the same model, such that the original is unchanged, a line after the copied part names the original, and the line leads back to it while it exists.
- AC-321: Testchat SHALL list the chats under headings for when each was last used (Today, Yesterday, Last 7 days, the month, or Older where no time is known), such that each heading appears once and a chat moves under Today when a message is sent in it.
- AC-322: WHILE a chat has unsent text, Testchat SHALL keep that text with the chat in this browser, such that switching chats or reloading shows each chat its own text, and WHEN the text is sent or the chat is deleted the text is gone.
- AC-323: WHEN the user types before the chats have loaded, Testchat SHALL keep the text for the chat that opens, such that it is still in the message box.
- AC-324: WHEN the user presses Cmd+K (Ctrl+K where there is no Cmd key) or the button beside the chat search, Testchat SHALL open a quick jump that finds chats by title and then by what was said, themes by name and actions, such that Enter opens or runs the marked one, Escape closes it, and it never opens over another dialog.
- AC-325: WHEN the user saves a chat as a file, Testchat SHALL download it as Markdown named after the chat, such that it holds each message with its author and time and leaves out the model's reasoning.
- AC-326: WHEN a reply ends, Testchat SHALL move the cursor to the message box only if the user is not typing elsewhere, such that a title, search or dialog in use is not interrupted.
- AC-327: WHEN the user deletes a message pair that has several answers, Testchat SHALL say how many answers go with it, such that all of them are removed on confirmation.

## Superseded acceptance criteria

None.

## Changed files

None. `src/api/threads.py`, `src/static/answers.js`, `src/static/app.js`, `src/static/drafts.js`, `src/static/jump.js`, `src/static/threads.js` are carried acceptance-only (no_edit) to own the tests' pins.

## Task DAG

No tasks: no source file changes.

## Test-to-file mapping

* `tests/test_ui_answers.py::test_ask_again_keeps_both_answers_and_switches` -> `src/static/answers.js`
* `tests/test_ui_answers.py::test_same_question_and_history_go_out_and_the_picker_stays` -> `src/static/app.js`
* `tests/test_ui_answers.py::test_answers_and_choice_survive_reload` -> `src/api/threads.py`
* `tests/test_ui_answers.py::test_next_question_sees_only_the_answer_in_use` -> `src/static/answers.js`
* `tests/test_ui_answers.py::test_earlier_question_keeps_what_came_after` -> `src/static/app.js`
* `tests/test_ui_answers.py::test_failed_repeat_keeps_the_answer_and_says_why` -> `src/static/app.js`
* `tests/test_ui_answers.py::test_unanswered_question_can_get_its_answer` -> `src/static/answers.js`
* `tests/test_ui_answers.py::test_all_others_answer_in_turn` -> `src/static/answers.js`
* `tests/test_ui_answers.py::test_a_failure_ends_the_round` -> `src/static/answers.js`
* `tests/test_ui_answers.py::test_compare_shows_every_answer_and_uses_the_chosen_one` -> `src/static/answers.js`
* `tests/test_ui_answers.py::test_web_question_searches_again_and_sources_follow_the_answer` -> `src/static/app.js`
* `tests/test_ui_answers.py::test_attached_file_goes_with_the_repeat` -> `src/static/app.js`
* `tests/test_ui_answers.py::test_stop_and_switching_chats_during_a_repeat` -> `src/static/threads.js`
* `tests/test_ui_answers.py::test_delete_says_how_many_answers_go` -> `src/static/threads.js`
* `tests/test_ui_answers.py::test_search_ignores_the_switcher` -> `src/static/threads.js`
* `tests/test_ui_answers.py::test_menu_shows_a_model_started_since_the_page_loaded` -> `src/static/answers.js`
* `tests/test_ui_chat_list.py::test_chats_sit_under_their_dates` -> `src/static/threads.js`
* `tests/test_ui_chat_list.py::test_sending_in_an_old_chat_moves_it_under_today` -> `src/static/threads.js`
* `tests/test_ui_chat_list.py::test_continue_in_a_new_chat_copies_up_to_that_reply` -> `src/static/threads.js`
* `tests/test_ui_chat_list.py::test_a_copied_chat_says_so_and_leads_back` -> `src/static/threads.js`
* `tests/test_ui_chat_list.py::test_unsent_text_stays_with_its_chat` -> `src/static/drafts.js`
* `tests/test_ui_chat_list.py::test_sent_text_does_not_come_back` -> `src/static/drafts.js`
* `tests/test_ui_chat_list.py::test_deleting_a_chat_drops_its_text` -> `src/static/drafts.js`
* `tests/test_ui_chat_list.py::test_text_typed_before_the_chats_load_is_kept` -> `src/static/drafts.js`
* `tests/test_ui_jump.py::test_finds_by_title_then_by_what_was_said` -> `src/static/jump.js`
* `tests/test_ui_jump.py::test_button_escape_and_no_result` -> `src/static/jump.js`
* `tests/test_ui_jump.py::test_picks_a_theme_by_name` -> `src/static/jump.js`
* `tests/test_ui_jump.py::test_saves_the_chat_as_a_file` -> `src/static/jump.js`
* `tests/test_ui_jump.py::test_does_not_open_over_another_dialog` -> `src/static/jump.js`
* `tests/test_ui_jump.py::test_a_finishing_reply_leaves_the_cursor_where_it_is` -> `src/static/app.js`
