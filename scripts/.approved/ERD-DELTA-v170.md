# ERD-DELTA v170 — Auto-scroll to live reply during stream

`src/static/app.js` fixes auto-scroll detachment during streaming by recording scroll position before DOM mutations instead of inside `scrollToBottom`, scrolling to bottom when appending a new live reply bubble, listening for image load events inside the chat container, preserving follow state across in-place rerenders, and exposing `scrollToBottom` on `window.App`. `src/static/threads.js` delegates bottom-scrolling during thread rendering and new-thread creation to `window.App.scrollToBottom` so follow state stays synchronized.

## Changed acceptance criteria

- AC-419: WHEN a user sends a message and the assistant streams a tall multi-paragraph reply in a scrollable chat container, Testchat SHALL scroll to the live reply and keep following the bottom as content grows and finishes, such that the container remains at the bottom (within 80px) without being falsely detached by DOM growth; AND WHEN the user scrolls up manually, Testchat SHALL pause auto-scroll.

## Superseded acceptance criteria

- None.

## Changed files

- `src/static/app.js` — EDIT
- `src/static/threads.js` — EDIT

## Test-to-file mapping

* `tests/test_ui_autoscroll.py::test_ui_autoscroll_follows_tall_stream` -> `src/static/app.js`
* `tests/test_ui_autoscroll.py::test_ui_autoscroll_resets_follow_on_new_thread` -> `src/static/threads.js`

## Task DAG

Task order: T43 (src/static/app.js) -> T44 (src/static/threads.js)

`src/static/threads.js` depends on `src/static/app.js`

## Coder briefs (verbatim)

### T43 — src/static/app.js (replaces)

Edit `src/static/app.js` so auto-scrolling stays attached during streaming without losing manual scroll-up detection.

Stop calling `noteScroll` from inside `scrollToBottom`. Instead, call `noteScroll` immediately before DOM mutations that grow the active thread's chat container: at the beginning of `appendBubble`, before throttled live `renderReply` updates, before HTTP 409 error updates, before `done` event rendering and its deferred `Threads.addSources` callback, before `error` event bubble updates, before `catch` handler rendering and deferred `Threads.addSources` callbacks, and inside the `finally` deferred scroll callback. Only run these pre-mutation scroll checks and post-mutation `scrollToBottom` calls when the stream belongs to the active thread.

When appending a new live reply bubble (not an ask-again replacement), call `scrollToBottom` with force enabled right after appending the bubble. Add a capture-phase `load` event listener on the chat container so that when an image element finishes loading while `following` is true, the container scrolls to the bottom. In `rerenderInPlace`, save the `following` flag before rerendering and restore both `following` and `lastTop` after restoring `scrollTop`. Expose `scrollToBottom` on `window.App`.

### T44 — src/static/threads.js (replaces)

Edit `src/static/threads.js` so rendering an active thread and starting a new thread keep the chat container's follow state synchronized.

At the end of `renderActiveThread`, call `window.App.scrollToBottom` with force enabled when available, falling back to setting `container.scrollTop` to `container.scrollHeight`. In `startNewThread`, right after toggling the `show-thinking` class on the chat container, call `window.App.scrollToBottom` with force enabled when available.
