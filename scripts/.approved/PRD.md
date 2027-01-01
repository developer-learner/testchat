PRD — testchat (standing product spec)

## What testchat is

testchat is a local, single-user web chat application. It talks to
locally-served language models, keeps conversation threads in local JSON on the
server, and runs as one local server process. It has no accounts, no database,
no multi-user tenancy, and no cloud or cross-machine sync.

## How to read this spec

The frozen test suite is the binding acceptance surface (D-54): a behavior is
required if and only if a frozen test pins it. This document narrates the
product and states the acceptance criteria currently in force. Criteria from
earlier milestones that remain live are pinned by their own frozen tests; the
criteria written out below govern the current feature set — current-chat
awareness, free model selection, the composer keyboard behavior (Enter to
send, Shift+Enter for a newline), conflict-safe history persistence,
and the local model catalog.

## Acceptance criteria

**Header title display**

* **AC-111:** THE SYSTEM SHALL display the current thread's title as text in
  the page header, in a region located between the model selector control and
  any header controls to its right. The title SHALL be visible on every page
  load and after every thread switch.

* **AC-112:** WHERE the current thread's title exceeds the width available to
  the header title region, THE SYSTEM SHALL render it truncated (single line,
  no wrap) with the full title reachable via the browser's native tooltip
  (`title` attribute or equivalent hover disclosure). The truncated title
  SHALL NOT cause the header layout to reflow or push other header controls
  out of view.

**Header rename — interaction**

* **AC-113:** WHEN the user clicks the header title, THE SYSTEM SHALL enter
  edit mode: an editable text input replaces (or is layered over) the display
  element, pre-filled with the current title, focused, and with its text
  content selected for immediate overwrite.

* **AC-114:** WHEN the user presses Enter while in header-title edit mode,
  THE SYSTEM SHALL commit the input's current text as the new thread title
  (subject to AC-117), exit edit mode, and persist the rename to the same
  thread record the sidebar rename writes to.

* **AC-115:** WHEN the user presses Escape while in header-title edit mode,
  THE SYSTEM SHALL exit edit mode without changing the stored title, and
  the header SHALL display the title as it was before edit mode was entered.

* **AC-116:** WHEN the user removes focus from the header-title input by any
  means other than Escape (clicking away, tabbing away, switching threads),
  THE SYSTEM SHALL treat it as a commit: apply AC-114 if the input's text is
  non-empty and different from the prior title, otherwise apply AC-115.

* **AC-117:** WHEN a header-title commit is attempted with input text that
  is empty or whitespace-only, THE SYSTEM SHALL discard the input and leave
  the stored title unchanged (same visible effect as AC-115). An empty title
  is never persisted.

* **AC-118:** WHEN the user switches to a different thread while a
  header-title edit is in progress, THE SYSTEM SHALL first commit the
  pending edit under AC-116, then perform the switch. The user's typed text
  SHALL NOT be silently lost.

**Cross-source parity**

* **AC-119:** WHEN a thread is renamed via the sidebar rename affordance
  (`thread-rename-btn` / `thread-rename-input`) AND that thread is the
  current thread, THE SYSTEM SHALL update the header title to the new value
  without requiring a page refresh or a thread switch.

* **AC-120:** WHEN a thread is renamed via the header title AND the sidebar
  is visible, THE SYSTEM SHALL update the sidebar row for that thread to the
  new value without requiring a page refresh or a thread switch. Persistence,
  ordering, and highlighting SHALL be unaffected by which surface the rename
  came from.

**Sidebar highlight**

* **AC-121:** THE SYSTEM SHALL mark exactly one sidebar `thread-item` as the
  current thread, using the DOM attribute `data-active="true"` on that
  element. Every other `thread-item` SHALL either lack the attribute or
  carry `data-active="false"`. The marked row SHALL be visually
  distinguishable from unmarked rows by at least one non-color signal
  (border, background contrast, weight, or indicator glyph) so that the mark
  is discernible for users who cannot perceive color-only differentiation.

* **AC-122:** WHEN the user switches threads, creates a new thread, or
  deletes the currently-active thread, THE SYSTEM SHALL update `data-active`
  such that the newly-current thread carries `data-active="true"` before the
  next paint and no other thread does.

**Load / refresh restoration policy**

* **AC-123:** WHEN the page is loaded or reloaded AND at least one thread
  exists, THE SYSTEM SHALL open the thread that appears first in the sidebar
  ordering (newest first, per the existing
  `test_sidebar_lists_newest_thread_first`). No previously-stored
  "last-opened" or "last-active" thread identifier SHALL override this
  choice.

* **AC-124:** WHEN the page is loaded or reloaded AND zero threads exist,
  THE SYSTEM SHALL create a new empty thread and open it. (The new thread's
  selector is enabled per AC-133; there are no messages, no title beyond
  the default, and no persisted model.)

**Content safety**

* **AC-125:** THE SYSTEM SHALL render thread titles as text, never as HTML,
  in both the header and the sidebar. A title containing HTML markup SHALL
  be visible as literal characters, and SHALL NOT create DOM elements or
  attach event handlers.

* **AC-126:** WHEN a header-title commit contains newline characters, THE
  SYSTEM SHALL strip them (replace with a single space, or drop entirely)
  before persisting. Titles are single-line by construction.

**Title storage**

* **AC-127:** THE SYSTEM SHALL store thread titles at their full length (to a
  storage cap of 120 characters) and SHALL NOT bake a truncation marker into
  the stored string. Visual shortening is render-time only (CSS ellipsis), so
  a wider sidebar reveals more of the same stored title, and the header
  tooltip always carries the full stored text.

**Copy hygiene**

* **AC-128:** THE SYSTEM SHALL provide, for every assistant reply bubble —
  including one restored from persisted history after a reload — a copy
  source that is free of `<think>` reasoning markup, even when the stored
  message content carries such markup inline.

**Sidebar resize**

* **AC-129:** THE SYSTEM SHALL let the user resize the sidebar by dragging
  the divider between the sidebar and the chat panel. The width SHALL clamp
  to no less than 250px and no more than half the viewport width, and the
  chosen width SHALL persist across a reload.

**Model selection guidance**

* **AC-130 (amended — ERD-DELTA v104):** WHEN no model is loaded and the
  active thread has no saved model, THE SYSTEM SHALL show a placeholder
  ("Select model...") in the model field, visually distinct from a real
  selection (muted, italic — the same voice as the message-input
  placeholder), SHALL NOT display an unloaded model as if it were selected,
  and SHALL disable the Send control; any send attempt without a loaded
  model — via the disabled control or via plain Enter (AC-152) — SHALL be
  blocked by the submit guard with the "Pick a model from the dropdown
  before sending." error bubble and SHALL NOT dispatch a message, such that
  no message can be dispatched without a loaded model.
* **AC-131 (retired in v102 — guard-text revival noted in ERD-DELTA
  v104):** the "Pick a model" guidance bubble is no longer the standing
  no-model affordance (the disabled Send control is); it survives only as
  the submit guard's reply to an attempted send — now keyboard-reachable
  via plain Enter (AC-152).
* **AC-132:** WHEN the user picks an unloaded model from the dropdown, THE
  SYSTEM SHALL ask for confirmation before loading; cancelling SHALL revert
  the selection to its prior value and SHALL NOT load anything or send
  anything.

**Free model selection**

* **AC-133:** THE SYSTEM SHALL keep the model selector
  (`data-testid="model-select"`) enabled at all times, on every thread,
  regardless of that thread's message history or persisted `locked`
  field, *such that* `page.get_by_test_id("model-select").is_enabled()`
  returns true after every observable UI state (initial page load,
  send, receive, thread switch, new-chat creation, page reload).

* **AC-134:** WHEN the user switches to a thread, THE SYSTEM SHALL
  restore that thread's most-recently-stored model as the selector's
  current value. IF the stored model is not present in the current
  catalog, THE SYSTEM SHALL fall back to the empty placeholder
  ("Select model...", per AC-130) and SHALL NOT auto-substitute a
  different model.

* **AC-135:** WHEN the user picks a different model from the selector
  on a thread that already has messages, THE SYSTEM SHALL update the
  thread's stored `model` field to the pick *such that*: (a) a
  subsequent send on that thread carries the picked model in its chat
  request payload, and (b) a subsequent page reload opens the thread
  with the picked model shown in the selector.

**Conflict-safe history persistence**

* **AC-136:** WHEN GET `/api/v1/threads` reads no primary snapshot, THE SYSTEM
  SHALL return HTTP 200 with an empty threads array, `revision: 0`, and the
  existing quarantine status.

* **AC-137:** WHEN GET `/api/v1/threads` reads a legacy raw-list primary,
  including a raw-list `.bak` that a human restored to the primary path, THE
  SYSTEM SHALL return every stored thread and message field unchanged with
  `revision: 0`.

* **AC-138:** WHEN a mutation with expected revision 0 is accepted after a
  legacy raw-list primary was read, THE SYSTEM SHALL persist the requested
  threads in the revisioned envelope at revision 1 while retaining the legacy
  primary bytes as the one-generation backup.

* **AC-139:** WHEN PUT `/api/v1/threads` omits its required non-negative
  integer `revision`, THE SYSTEM SHALL return HTTP 422 and create or change no
  persistence artifact.

* **AC-140:** WHEN DELETE `/api/v1/threads` omits its required non-negative
  integer `revision`, THE SYSTEM SHALL return HTTP 422 and create or change no
  persistence artifact, such that the primary snapshot bytes and revision are
  unchanged after the request.

* **AC-141:** WHEN PUT `/api/v1/threads` supplies the current revision, THE
  SYSTEM SHALL replace the snapshot and return a revision exactly one greater
  than the supplied revision, including when the submitted threads equal the
  current threads.

* **AC-142:** WHEN DELETE `/api/v1/threads` supplies the current revision, THE
  SYSTEM SHALL persist an empty threads array and return a revision exactly one
  greater than the supplied revision, including when the snapshot is already
  empty, such that a subsequent GET returns revision n+1 with an empty threads
  array.

* **AC-143:** WHEN PUT `/api/v1/threads` supplies a stale revision, THE SYSTEM
  SHALL return HTTP 409 with exactly `{"error":"revision_conflict",
  "current_revision":<current>}` and leave the primary and one-generation
  backup byte-for-byte unchanged.

* **AC-144:** WHEN DELETE `/api/v1/threads` supplies a stale revision, THE
  SYSTEM SHALL return HTTP 409 with exactly `{"error":"revision_conflict",
  "current_revision":<current>}` and leave the primary and one-generation
  backup byte-for-byte unchanged, such that a subsequent GET still returns the
  last-accepted snapshot and revision.

* **AC-145:** WHEN two process-local mutation requests concurrently supply the
  same current revision, THE SYSTEM SHALL accept exactly one and reject the
  other with HTTP 409 such that the persisted revision and threads identify
  the accepted winner.

* **AC-146:** WHEN one browser page produces multiple persistence-worthy
  mutations before an earlier save completes, THE SYSTEM SHALL issue their
  PUTs serially in mutation order using each accepted response revision as the
  next request precondition.

* **AC-147:** WHEN a browser persist receives HTTP 409, THE SYSTEM SHALL show
  exactly `history changed elsewhere — reload required` in `save-status` and
  issue no further thread mutation request from that page.

* **AC-148:** WHEN a conflict-latched page is reloaded, THE SYSTEM SHALL
  hydrate the server's current threads and revision, clear `save-status`, and
  allow the next user mutation to persist against that hydrated revision
  such that the next save against the hydrated revision is accepted and
  `save-status` shows the empty state.

**Additional local model — deepseek-v4-flash-0731**

* **AC-149:** THE SYSTEM SHALL register a third script model keyed
  `deepseek-v4-flash-0731` in the `SCRIPT_MODELS` registry
  (`src/services/models.py`), alongside the existing `nemotron` and
  `deepseek-v4-flash` entries and in the same entry shape. Its `command` SHALL
  be the single-element list naming the out-of-tree launcher
  `/Users/arc.elixir/dev/ds4/run-server-0731.sh`, and its readiness timeout
  SHALL be a module-level constant named by the entry's `ready_timeout_attr`
  (so a test may monkeypatch it).

* **AC-150:** THE `deepseek-v4-flash-0731` entry's `base_url` SHALL default to
  `http://127.0.0.1:8005` and SHALL be overridable at import time via the
  `DS4_0731_URL` environment variable, matching the `DS4_URL` precedent for
  `deepseek-v4-flash`. Its `chat_endpoint` SHALL end `/v1/chat/completions` and
  its `ready_url` SHALL end `/v1/models`. Registering the entry SHALL leave the
  `nemotron` and `deepseek-v4-flash` entries and all existing model-service
  behavior unchanged.

* **AC-151:** THE model-list response schemas SHALL accept
  `deepseek-v4-flash-0731` as a valid `source` value: constructing
  `ModelInfo(source="deepseek-v4-flash-0731")` and
  `CatalogEntry(source="deepseek-v4-flash-0731", loaded=False)`
  (`src/api/models.py`) SHALL NOT raise a validation error, so that
  `GET /api/v1/models` and `GET /api/v1/models/catalog` can surface the new
  model once its server is discoverable.

**Composer keyboard behavior**

* **AC-152 (amended — ERD-DELTA v104):** WHEN the message input has focus AND
  the user presses the plain Enter key (no Shift/Ctrl/Cmd modifier) AND no IME
  composition is in progress, THE SYSTEM SHALL send the message — the same
  dispatch path the Send button takes — such that pressing plain Enter
  dispatches the message and does not insert a newline.

* **AC-168 (amended — ERD-DELTA v104):** THE dispatch paths SHALL be the Send
  button and plain Enter (AC-152). Shift+Enter SHALL insert a newline at the
  cursor and SHALL NOT send; Ctrl+Enter and Cmd+Enter SHALL NOT send and SHALL
  NOT insert a newline, such that no other keyboard combination produces a
  message dispatch.

* **AC-169 (amended — ERD-DELTA v104):** THE message input's placeholder
  SHALL state "Type a message... (Enter to send, Shift+Enter for newline)"
  — advertising the Enter-to-send shortcut and the Shift+Enter newline
  behavior — and SHALL NOT advertise Ctrl+Enter or Cmd+Enter.

* **AC-153 (retired — superseded by AC-168, ERD-DELTA v102):** Ctrl+Enter /
  Cmd+Enter no longer sends.
* **AC-154 (retired — superseded by AC-168, ERD-DELTA v102):** the empty /
  whitespace-only keyboard guard is gone with the shortcut.
* **AC-155 (retired — superseded by AC-169, ERD-DELTA v102):** the
  placeholder no longer states a shortcut.

**Streaming send control**

* **AC-48 (stop):** WHILE a reply is streaming, THE SYSTEM SHALL present
  the send control as 'Stop'; WHEN the user clicks it after visible text
  has arrived, THE SYSTEM SHALL end the stream, keep the partial reply in
  the thread, and restore the 'Send' control, such that the stream ends
  and no further tokens arrive.

**Data-safety milestone — exact deletion, hydration recovery, schema quarantine**

This milestone closes three paths that can silently discard saved conversation
history. It deliberately changes no chat, model, search, title, or layout
behavior. Completion is user-checkable by deleting one of several chats and
reloading, recovering from a transient history-load failure, and observing a
malformed snapshot preserved under a quarantine name rather than served or
overwritten.

* **AC-156:** WHEN the user confirms deletion of one thread while other
  threads exist, THE SYSTEM SHALL remove exactly the selected thread and
  persist a complete snapshot of every remaining thread through the ordinary
  revisioned replacement path, such that a subsequent page reload displays
  all and only the surviving threads with their titles and messages intact.

* **AC-157:** WHEN the browser performs a per-thread deletion, THE SYSTEM
  SHALL use PUT `/api/v1/threads` with the captured survivor snapshot and
  SHALL NOT use DELETE `/api/v1/threads`; DELETE remains the explicit
  clear-all operation, such that a per-thread deletion cannot persist an
  empty snapshot when survivors remain.

* **AC-158:** WHEN the initial GET `/api/v1/threads` hydration request fails,
  THE SYSTEM SHALL display exactly `history unavailable — retrying` in the
  existing `history-status` element and automatically retry hydration while
  the page remains open; it SHALL NOT create or enqueue a replacement blank
  thread while the persisted revision is unknown.

* **AC-159:** WHEN hydration has failed and a later automatic retry succeeds,
  THE SYSTEM SHALL install the returned threads and revision before accepting
  the next persistence-worthy mutation and clear `history-status`, such that
  the next mutation is accepted against the hydrated revision and a reload
  retains both the hydrated survivors and the new mutation.

* **AC-160:** WHEN a primary snapshot contains valid JSON but any thread or
  message fails the same `ThreadSnapshot` schema used by PUT
  `/api/v1/threads`, THE SYSTEM SHALL move the complete primary bytes to a
  same-directory `<file>.corrupt-<timestamp>` quarantine file and return
  `threads: []`, `revision: 0`, and `quarantined: true`, such that the invalid
  primary is no longer served and its original bytes remain recoverable.

* **AC-166:** WHEN the user saves the system prompt via the settings modal
  and the save request fails, THE SYSTEM SHALL keep the settings modal open
  and display the failure notice `Save failed` in the modal's `settings-status`
  element, such that the user is never left believing the system prompt was
  saved.

* **AC-167:** WHEN the model dropdown is populated from both the models list
  and the script-model catalog, THE SYSTEM SHALL render exactly one option
  per model id, even when the same id is present in both sources, such that
  a loaded script model is never offered twice and the dropdown never
  contains duplicate entries for the same model.

### Router model (dual-path, v107)

* **AC-170:** WHEN `VORTEX_URL` is set AND the router at
  `{VORTEX_URL}/v1/models` answers HTTP 200 with `qwen3.8-27b-8bit` listed in
  its `data`, THE SYSTEM SHALL include the model `qwen3.8-27b-8bit` with
  source `router` in the response of `GET /api/v1/models`, such that the
  router model appears in the model dropdown as a selectable chat model.

* **AC-171:** WHEN the router probe fails (non-200 status or connection
  error) or the router does not list `qwen3.8-27b-8bit`, THE SYSTEM SHALL
  omit the router model from `GET /api/v1/models` and SHALL never include it
  in `GET /api/v1/models/catalog`, such that the dropdown never offers a chat
  that cannot succeed and the script-model load/unload machinery never
  becomes involved with the router model.

* **AC-172:** WHEN a chat request names `qwen3.8-27b-8bit` AND the router
  lists it, THE SYSTEM SHALL stream the reply from
  `{VORTEX_URL}/v1/chat/completions` with the model id passed through
  unchanged, such that the router — not the internal endpoints — answers.

* **AC-173:** WHEN a chat request names the router model id and the router
  does not list it at that moment, THE SYSTEM SHALL reject the request with
  422 before any streaming begins — the same contract as a not-loaded script
  model — such that the request never silently falls through to a different
  backend.

* **AC-174:** WHEN `VORTEX_URL` is not set, THE SYSTEM SHALL expose no router
  model and perform no router probe, such that existing deployments behave
  exactly as before.

### Router recut — full ready set (v115)

The v107 router seams assumed a single hardcoded router model
(`ROUTER_MODEL_ID`). Vortex v26 advertises the full dynamic set of
currently-ready models instead. This recut supersedes the single-model
semantics of AC-170..AC-173 (recorded in ERD-DELTA v115; the historical
blocks above stand as written).

* **AC-175 (supersedes AC-170):** WHEN `VORTEX_URL` is set AND the router
  at `{VORTEX_URL}/v1/models` answers HTTP 200, THE SYSTEM SHALL include
  one entry per model id in the router's `data` — in probe order,
  duplicates removed — each with source `router`, in the response of
  `GET /api/v1/models`, such that the full ready set, not a single
  hardcoded id, appears in the model dropdown as selectable chat models.

* **AC-176 (supersedes AC-171):** WHEN the router probe fails (non-200
  status or connection error) OR the router lists no models, THE SYSTEM
  SHALL omit all router models from `GET /api/v1/models` and SHALL never
  include router models in `GET /api/v1/models/catalog`, such that the
  dropdown never offers a chat that cannot succeed and the script-model
  load/unload machinery never becomes involved with router models.

* **AC-177 (supersedes AC-172):** WHEN a chat request names a model id
  that the router currently lists — any ready Vortex model, not a fixed
  id — AND `VORTEX_URL` is set, THE SYSTEM SHALL stream the reply from
  `{VORTEX_URL}/v1/chat/completions` with the model id passed through
  unchanged, such that the router — not the internal endpoints — answers.

* **AC-178 (supersedes AC-173):** WHEN a chat request names a model id
  that is neither a loaded script model nor in the router's current ready
  set, THE SYSTEM SHALL NOT reject the request pre-stream: the request
  SHALL follow the internal (local) path exactly as before the router
  existed, such that router membership is dynamic and a not-ready model
  is simply not routed to Vortex.

* **AC-179:** WHEN a chat request was routed to the router (its model was
  in the ready set at request time) AND the stream errors without a
  message AND the model is no longer in the router's ready set by the
  time the error is processed (e.g. Vortex answered 404 because the model
  was unloaded between listing and send), THE SYSTEM SHALL emit an SSE
  `error` event whose message is exactly
  `Model {id} is not ready in Vortex. Pick a local model or retry once it is loaded.`
  and the response SHALL remain a 200 SSE stream, such that a mid-flight
  unload surfaces as a not-ready notice with a local fallback offer —
  never as a server error.

* **AC-180:** WHEN a chat request was routed to the router AND the stream
  errors without a message AND the model is still in the router's ready
  set, THE SYSTEM SHALL emit the generic fallback error message (the
  pre-existing behaviour), such that the not-ready notice is specific to
  the model having disappeared from the ready set.

* **AC-181:** THE SYSTEM SHALL NOT define or use a fixed router model id
  constant: `ROUTER_MODEL_ID` is removed from `src/services/models.py`
  and no code path SHALL assume a specific router model id, such that the
  router seam is fully dynamic against Vortex's real v26 surface.

* **AC-182:** WHEN a chat request was routed to the router AND the stream
  errors without a message AND the model is no longer in the router's ready
  set by the time the error is processed (the mid-flight 404 race),
  THE SYSTEM SHALL emit the generic fallback error message — identical to the
  still-ready case (AC-180) — such that every chat failure surfaces one calm
  generic retry line and never a model-switch suggestion. This supersedes
  AC-179: testchat delegates model management to Vortex, so a "pick a local
  model" fallback offer is obsolete; the response SHALL remain a 200 SSE
  stream.

* **AC-183 (Vortex cutover / T9):** `GET /api/v1/models` SHALL return, alongside
  the `models` list, a `router` object with boolean fields `configured` and
  `reachable`, such that a client can distinguish an unreachable router from a
  reachable-but-empty one.

* **AC-184 (Vortex cutover / T9):** the model picker SHALL be ready-only and
  grouped — a `Vortex · shared · primary` optgroup listing models whose source
  is `router`, and a `Local · this machine · fallback` optgroup listing the
  rest — and SHALL NOT list the full catalog of unloaded models, such that only
  chat-ready models are selectable.

* **AC-185 (Vortex cutover / T9):** a `manage-in-vortex` control labelled
  "Manage models in Vortex ↗" SHALL target `http://127.0.0.1:9000/` and open in
  a new browser tab, such that model management is reached in Vortex rather than
  in Testchat.

* **AC-186 (Vortex cutover / T9):** WHEN `router.reachable` is false, the Vortex
  optgroup and the `manage-in-vortex` control SHALL be disabled while local
  models remain selectable, such that Testchat keeps working on the local
  fallback when Vortex is unreachable.

* **AC-187 (Vortex cutover / T9):** the `active-model-source` indicator SHALL
  read "via Vortex" when the active model is a reachable router model and "via
  local" otherwise, such that the active model's source is visible in the status
  strip.

* **AC-188 (Vortex cutover / T9):** the normal UI SHALL expose no local
  model-lifecycle action — the Eject button and the load-confirm and
  unload-confirm modals SHALL be absent from the page — and selecting a ready
  model SHALL perform no load confirmation; it SHALL simply become the thread's
  model, such that Vortex is the single owner of model lifecycle. This
  supersedes AC-31, AC-132, and AC-167; the internal script-model management
  routes remain for the local fallback and rollback.

### Per-thread saving (v127)

Scope brief: the outcome is that two open tabs
editing different chats never conflict, and a save sends one chat instead of
the whole history. Essential scope: per-thread save and delete routes with a
per-thread revision, the browser saving only changed chats, and regression
oracles for the three 2026-09-23 direct fixes. Deferred: storing each chat in
its own file (saves still rewrite one snapshot file), live cross-tab sync, and
collision-free new-chat ids. Every task is on the critical path: storage owns
the revision rule, the API exposes it, app.js hands the hydrated chats to the
saver, threads.js saves per chat; the three regression files are
acceptance-only. Expected time band: 40–80 minutes of pipeline time.

* **AC-189:** WHEN PUT `/api/v1/threads/{thread_id}` supplies that thread's
  current revision (0 for a thread not yet stored, or stored without a
  revision), THE SYSTEM SHALL store the submitted thread with revision n+1 and
  return HTTP 200 exactly `{"status":"ok","revision":n+1}`, such that a
  subsequent GET returns that thread with `revision` n+1 and every other
  thread unchanged.

* **AC-190:** WHEN PUT `/api/v1/threads/{thread_id}` supplies a revision other
  than that thread's current revision, including a positive revision for a
  thread no longer stored, THE SYSTEM SHALL return HTTP 409 exactly
  `{"error":"revision_conflict","current_revision":<that thread's current>}`
  such that the primary and one-generation backup are byte-for-byte
  unchanged.

* **AC-191:** WHEN two saves target two different threads, each supplying
  its own thread's current revision, THE SYSTEM SHALL accept both such that a
  subsequent GET returns both edits.

* **AC-192:** WHEN PUT `/api/v1/threads/{thread_id}` omits its required
  non-negative integer `revision`, THE SYSTEM SHALL return HTTP 422 such that
  no persistence artifact is created or changed.

* **AC-193:** WHEN the body thread id of PUT `/api/v1/threads/{thread_id}`
  differs from the path id, THE SYSTEM SHALL return HTTP 422 such that no
  persistence artifact is created or changed.

* **AC-194:** WHEN DELETE `/api/v1/threads/{thread_id}` supplies that
  thread's current revision, THE SYSTEM SHALL delete exactly that thread and
  return HTTP 200 exactly `{"status":"ok"}`, such that a subsequent GET lists
  every other thread unchanged and not the deleted one.

* **AC-195:** WHEN DELETE `/api/v1/threads/{thread_id}` supplies a stale
  revision, THE SYSTEM SHALL return HTTP 409 exactly
  `{"error":"revision_conflict","current_revision":<current>}` such that the
  primary and one-generation backup are byte-for-byte unchanged.

* **AC-196:** WHEN DELETE `/api/v1/threads/{thread_id}` names a thread that
  is not stored, THE SYSTEM SHALL return HTTP 200 such that the primary and
  one-generation backup are byte-for-byte unchanged.

* **AC-197:** WHEN a per-thread save finds a primary snapshot that exists but
  is not a readable threads document, THE SYSTEM SHALL return HTTP 503 exactly
  `{"detail":"snapshot unavailable"}` such that the primary bytes are
  unchanged.

* **AC-198:** WHEN two process-local saves of the same thread concurrently
  supply the same current revision, THE SYSTEM SHALL accept exactly one and
  reject the other with HTTP 409, such that the stored thread and its
  revision identify the accepted winner.

* **AC-199:** WHEN the user changes one chat's title or messages, THE SYSTEM
  SHALL send PUT `/api/v1/threads/{id}` for that chat alone, carrying that
  chat's last accepted revision, such that the request body holds a single
  `thread` and no `threads` array. A change to a chat's model alone is saved
  with that chat's next title or message change.

* **AC-200:** WHEN one page produces several chat changes before an earlier
  save completes, THE SYSTEM SHALL send the saves one at a time in change
  order, each carrying its chat's latest accepted revision, such that a
  second save of the same chat carries the revision the first save returned.

* **AC-201:** WHEN a per-thread save or delete receives HTTP 409, THE SYSTEM
  SHALL show exactly `history changed elsewhere — reload required` in
  `save-status` such that the page sends no further save or delete request.

* **AC-202:** WHEN the user confirms deletion of one chat, THE SYSTEM SHALL
  send DELETE `/api/v1/threads/{id}` with that chat's revision and no
  whole-history save, such that after a reload all and only the surviving
  chats appear.

* **AC-203:** WHEN a per-thread save fails with any status other than 409,
  or cannot reach the server, THE SYSTEM SHALL show `not saved` in
  `save-status` such that the next accepted save clears it and resends that
  chat.

* **AC-204:** WHEN two tabs that loaded the same history each edit a
  different chat, THE SYSTEM SHALL save both edits without showing the
  conflict warning in either tab, such that after a reload both edits appear.

* **AC-205:** WHILE a chat request waits on its pre-stream model checks, THE
  SYSTEM SHALL keep serving other API requests, such that a concurrent GET
  `/api/v1/settings` completes before those checks finish.

* **AC-206:** WHEN the model stream sends a chunk whose `choices` list is
  empty or missing, THE SYSTEM SHALL skip that chunk, such that the tokens
  before and after it reach the client and no error event is emitted.

* **AC-207:** WHEN a script model's server was started outside the app, THE
  SYSTEM SHALL find its process for the RAM readout by the port in its ready
  URL and never by process-name match, such that the reported RSS belongs to
  the process listening on that port.

### Local model loader retired (v129)

Vortex owns model lifecycle — load, unload, eviction and RAM headroom. Since
T9 (v126) testchat's UI exposes no lifecycle control; this milestone removes
the backend that still could start and stop model servers (the script-model
registry, process loader, sidecars, port-based process discovery, the
load/unload and catalog routes, and the script-model rows of the status
payload). Testchat keeps model discovery (the LM Studio list and the Vortex
ready set) and chat routing. CEO decision 2026-12-02: delete, and keep the
last loader-bearing commit as the git tag `archive/local-loader`; no in-app
fallback model source is added.

Scope brief: outcome — one owner of model processes (Vortex). Essential
scope — remove the loader surface from the five files that carry it.
Deferred — the LM Studio discovery path itself (it is empty in the normal
Vortex deployment, and the browser suite is built on it); the status strip's
RAM readout stays. Expected time band — one session (direct deletion, D-132).

* **AC-208:** THE SYSTEM SHALL NOT serve any model-lifecycle or catalog
  route — `GET /api/v1/models/catalog`,
  `POST /api/v1/script-models/{model_id}/load`,
  `POST /api/v1/script-models/{model_id}/unload`,
  `POST /api/v1/nemotron/load`, `POST /api/v1/nemotron/unload` — such that
  none of those paths appears in the app's OpenAPI path table.
* **AC-209:** THE model list SHALL contain only models whose `source` is
  `lmstudio` or `router`, and the `ModelInfo` schema SHALL reject any other
  source value, such that `list_models()` returns no script-model entry even
  when every probe the app makes answers 200.
* **AC-210:** WHEN a chat request names a model id that was formerly a
  script model (e.g. `nemotron`) and the router does not list it, THE SYSTEM
  SHALL route it like any other model id, such that the request streams with
  status 200 on the default chat path and is never rejected with 422 for
  being "not loaded".
* **AC-211:** THE `GET /api/v1/status` payload SHALL report the RAM readout
  (`ram_used_gb`, `ram_total_gb`) and `web_configured`, and SHALL NOT report
  `nemotron_loaded`, `nemotron_rss_gb`, `models` or `loadable_gb`, such that
  the status strip shows no script-model rows.
* **AC-212:** THE model service SHALL expose no process-lifecycle surface,
  such that `src.services.models` has none of `SCRIPT_MODELS`,
  `get_script_model`, `is_script_model_loaded`, `load_script_model`,
  `unload_script_model`, `list_model_catalog`, `is_nemotron_loaded`,
  `load_nemotron`, `unload_nemotron`.
The AC-205 non-blocking pre-stream guarantee stands; its check is now the
router readiness probe (recorded in ERD-DELTA v129).

## Out of scope

* **Clear-all redesign or removal.** DELETE `/api/v1/threads` retains its
  revision precondition and empty-snapshot semantics for explicit clear-all
  callers; this milestone only prevents a row delete from invoking it.
* **Automatic merge after hydration failure.** The browser waits for an
  authoritative revision; it does not fabricate a local branch or merge
  unsaved edits into unknown server state.
* **Automatic restore from quarantine or `.bak`.** Invalid snapshots remain
  recoverable by a human but are never silently repaired or restored.

* **Sidebar row auto-scroll on switch.** AC-121 requires the mark to be
  present; it does not require the sidebar to auto-scroll the marked row into
  view when the user switches to a thread off-screen.
* **Undo of an accidental rename commit.** AC-115 provides revert only during
  edit mode. Once committed, the sidebar rename affordance is the recovery
  path; there is no header undo control.
* **Keyboard focus onto the static header title.** AC-113 requires focus after
  a click enters edit mode; it does not require a Tab-navigable landing on the
  static title before edit mode.
* **Custom "empty title" placeholder text.** A thread whose title is
  legitimately empty (created but never messaged) shows whatever the existing
  `thread-item` display shows in that state.
* **Divider double-click reset.** Double-clicking the divider resets the
  sidebar to its default width — shipped, deliberately unpinned (a convenience
  whose exact semantics may change).
* **Load-then-auto-send.** Sending with an unloaded model *selected* offers to
  load it and then dispatches the pending message automatically. The
  confirmation modal contract is pinned (AC-132); the auto-resubmit tail is
  shipped but unpinned.
* **Overlapping-load guard as a formal AC.** The `catalog.js` guard (a second
  model pick while `TC.modelLoading` is true reverts to the prior value and
  opens no second modal) stays in code and is described in the ERD, but is not
  elevated to an AC.
* **Load-failure visibility as a formal AC.** The load path's failure UX
  (`appendBubble(err.message ..., 'error')`) is shipped code, not pinned as a
  criterion.
* **Removal of the `locked` field from the persistence schema.** Deliberately
  kept for backward-compat with existing `data/threads.json` and fixture-based
  tests seeding it; it is never read by the UI.
* **UI signalling that a thread's stored model has changed.** No banner or
  breadcrumb — the dropdown is the signal.
* **Database storage, accounts, authentication, multi-user tenancy, cloud or
  cross-machine sync.**
* **One file per chat.** v127 saves one chat per request, but the server
  still rewrites the single snapshot file; splitting storage per chat is a
  later milestone.
* **Live cross-tab synchronization, automatic reload, automatic merge,
  conflict-resolution UI, or background retry after a 409.**
* **Draft preservation or partial in-flight reply persistence.**
* **Automatic restore from `.bak` or quarantine.** A human-restored raw-list
  backup is readable under AC-137, but the app never auto-restores.
* **Cross-process locking.** The deployed app remains one local server process.
* **MTPLX or any local coding model as a product chat backend.** MTPLX is an
  engineering-pipeline tool only, never a product chat model.

## Flagged assumptions

* **Sidebar ordering is stable across renames.** AC-119 / AC-120 assume that
  renaming a thread does not change its sidebar position (position is by
  activity or creation time, not by title), matching
  `test_sidebar_lists_newest_thread_first`.
* **Multi-tab semantics.** Highlight and current-thread state are per-tab
  (client state), not shared across tabs. Concurrent tabs are independently
  rendered, but only a mutation based on the current persisted revision is
  accepted — a stale tab is rejected with a conflict (AC-143..AC-147) rather
  than overwriting newer history. Another tab's accepted state becomes visible
  after that tab reloads (AC-148).
* **New chats in two tabs (v127).** Chat ids are still assigned per tab from
  the highest id that tab loaded, so two tabs that each create a new chat
  before either reloads can pick the same id; the second save is refused with
  the reload warning (AC-201) rather than overwriting the first.
* **Rename during message stream.** If the user renames the thread from the
  header while an assistant reply is streaming, the rename commits and the
  streaming reply continues in the same thread record — a pure consequence of
  AC-119 / AC-120 (rename does not touch the message pipeline).

## CEO acceptance — observable without reading code, on any browser

1. Open the app: the header shows the current thread's title; the same thread
   is highlighted in the sidebar; refresh always lands on the newest chat.
2. Drag the divider between sidebar and chat: it follows the pointer, refuses
   to pass the middle of the window, and is still where you left it after a
   refresh. Double-click snaps it back.
3. With no model loaded, open a new chat: the model field reads
   "Select model..." in the same quiet voice as the message box's hint — it
   does not claim a model is active. Hit Send anyway: the app tells you to pick
   a model; nothing is sent.
4. Pick a model that isn't loaded: the app asks before loading. Cancel: your
   selection reverts and nothing loads.
5. Copy an assistant reply after refreshing the page: the clipboard text is
   clean prose — no `<think>` markup.
6. Open the same chat in two tabs. Save a rename in tab A, then rename from
   stale tab B. B shows `history changed elsewhere — reload required`; further
   edits from B do not overwrite A. Reload B: A's accepted state appears, the
   warning clears, and B can save a fresh edit normally.
7. Open the model dropdown: DeepSeek-V4-Flash-0731 appears as a third local
   model beside the others. With its local server running, selecting it loads
   it the same way — and loading it releases whichever other local model was
   resident, since the local models do not run at the same time.
8. In the message box, press Enter: a newline appears at the cursor and
   nothing is sent; Ctrl+Enter and Cmd+Enter are no-ops too. To send, click
   the Send button (the only send path). With no model loaded the Send
   button is disabled. The box's hint text reads "Type a message... (Enter
   for newline)".
9. Create three chats with visibly different titles, delete the middle one,
   and reload: exactly the other two chats return with their original content.
10. During a simulated transient history-load failure, the footer reads
    `history unavailable — retrying`; when the server responds again, the
    warning clears and the next new chat survives reload.
11. Place a syntactically valid snapshot with an invalid message role at the
    data path, then load the page: no malformed thread is rendered, the API
    reports quarantine, and the original bytes remain in a `.corrupt-*` file.
12. Open the app in two tabs. In tab A rename one chat; in tab B rename a
    different chat. Neither tab shows a warning. Reload either tab: both new
    names are there.

## Vortex client identity (v130)

* **AC-213:** WHEN Vortex reports models, discovery SHALL preserve identity, display name, quantization, engine and runtime in the deduplicated ready list.
* **AC-214:** WHEN a client lists models, the API SHALL expose the supplied model details and preserve legacy entries.
* **AC-215:** WHEN calling Vortex with a selected identity, the stream service SHALL send its raw value in the X-Vortex-Model-Identity header only.
* **AC-216:** WHEN an identity matches a ready model, chat SHALL use that exact Vortex model with the same identity.
* **AC-217:** IF a supplied identity is empty, stale or unavailable, chat SHALL reject the request with 409 model_changed before any inference, with no fallback.
* **AC-218:** IF Vortex rejects a pinned request with 404 or 409 after discovery, Testchat SHALL emit a single Model unavailable error without retrying.
* **AC-219:** WHEN there are multiple ready choices including an identified Vortex model on a fresh conversation, the picker SHALL present model details and wait for explicit choice.
* **AC-220:** WHEN a selected model disappears, the conversation SHALL remain paused across refresh and reload until the original selection returns or the user chooses another model.
* **AC-221:** IF the same public id now points to another identity, the picker SHALL require a deliberate fresh selection even across page reload.
* **AC-222:** WHEN switching between conversations, Testchat SHALL restore each conversation’s own identity or its paused state independently.
* **AC-223:** WHEN sending, the browser SHALL supply the selected identity and pause with an actionable message on a stale selection.

Scope: the per-conversation choice persists in this browser. New conversations
with exactly one ready identified choice may bind automatically. A saved
conversation without a verifiable identity must confirm the model once.
AC-178 and AC-182 retain their legacy unpinned behavior. Existing local
defaults, management links, message history and the enabled picker stay.


## Conversation attachments M1

* **AC-224:** WHEN an allowed UTF-8 text, Markdown, CSV or source file is supplied, Testchat SHALL preserve its Unicode text, filename, byte length and original bytes.
* **AC-225:** WHEN a text PDF is supplied, Testchat SHALL extract page text in order and keep the original bytes.
* **AC-226:** WHEN a DOCX is supplied, Testchat SHALL extract paragraphs and table cells.
* **AC-227:** IF input is blank, binary, unreadable, encrypted, image-only, oversized or unsupported, Testchat SHALL refuse it with a readable explanation and leave the draft usable.
* **AC-228:** WHEN a valid raw file is posted for extraction, Testchat SHALL return the parsed record without writing any conversation.
* **AC-229:** IF an upload exceeds 5 MiB, Testchat SHALL return 413. Invalid content or an unsupported extension SHALL return 422 with a readable detail string.
* **AC-230:** WHEN a user sends a question with files, Testchat SHALL save the original bytes and extracted text with that user message under existing thread revision control.
* **AC-231:** IF a stored record has inconsistent length, Testchat SHALL reject the write such that saved history and revision remain unchanged.
* **AC-232:** WHEN a question includes documents, Testchat SHALL include their names and extracted text once in the current user turn as untrusted reference material. Only the question may feed web search. Original bytes stay local.
* **AC-233:** IF the combined document text exceeds 24000 UTF-8 bytes, Testchat SHALL refuse the request before inference with guidance to use a smaller file or start a fresh conversation. It SHALL never silently truncate.
* **AC-234:** WHEN preparing a request, Testchat SHALL collect prior user attachments in this thread and the current selection in order, sending only name and text as documents.
* **AC-235:** WHEN choosing files, users SHALL see their names, sizes and an accessible remove action before sending. Removing a file SHALL exclude it from the request.
* **AC-236:** WHEN dropping files onto the composer, Testchat SHALL offer the same preview as the picker. Rejections SHALL preserve existing selections and typed questions.
* **AC-237:** WHEN reopening a conversation, the user SHALL see attachment labels and be able to ask a follow-up about the saved text without attaching it again.
* **AC-238:** WHEN switching conversations, Testchat SHALL isolate both draft and saved attachments such that a different conversation never inherits the previous files.
* **AC-239:** WHEN loading the page, Testchat SHALL provide a keyboard-accessible attach button beside the message input and load the local composer module.
* **AC-240:** WHEN opening an existing conversation, Testchat SHALL render the file name with its user message and keep the question readable. Legacy messages remain unchanged.
* **AC-241:** WHEN a question includes documents and web search succeeds, Testchat SHALL send the web results, the document names and texts once, and the question together in the current user turn, such that the inference request contains each document text exactly once and the search query is the question alone.
* **AC-242:** WHILE attachment uploads are processed, Testchat SHALL run at most four extractions at once across all requests, such that a burst of uploads never exceeds four concurrent extractions.
* **AC-243:** WHEN a question with files is sent, Testchat SHALL show each file's label on the new user message in the same text as after reopening the conversation.
* **AC-244:** WHEN a user message shows several attachment labels, Testchat SHALL render them visually separate such that adjacent labels never touch.
* **AC-245:** WHEN a message is sent, Testchat SHALL clear any earlier attachment error such that the alert is empty after the send.
* **AC-246:** WHEN a conversation is opened before the composer module has loaded, Testchat SHALL render each saved attachment label in the same text and spacing as label() does, such that labels read 'name (N bytes)' and adjacent labels never touch.
* **AC-247:** WHEN files are pending, Testchat SHALL show each chip with a visible remove control of at least 12 by 12 pixels carrying a visible symbol, such that adjacent chips never touch.

## Conversation attachments M2 — images and scanned PDFs

* **AC-248:** WHEN a PNG, JPEG or WebP image is supplied, Testchat SHALL keep its name, byte length and original bytes as an image record with its media type and no text.
* **AC-249:** WHEN a PDF has any page without extractable text, Testchat SHALL keep it as a scanned-PDF record with no text instead of refusing it.
* **AC-250:** IF input is blank, binary, unreadable, encrypted, oversized or unsupported, an image whose content does not match its extension, or a PDF with a blank page or more than 20 scanned pages, Testchat SHALL refuse it with a readable explanation and leave the draft usable.
* **AC-251:** WHEN a user sends a question with images or scanned PDFs, Testchat SHALL save them with that user message beside any documents, and SHALL reject a record whose kind, media type and text disagree such that saved history remains unchanged.
* **AC-252:** WHEN a question includes images and the selected model is listed in VISION_MODELS, Testchat SHALL send them in the current user turn after the question, each labelled with its file name, together with documents, history and web-search sources. Only the question may feed web search.
* **AC-253:** WHEN a scanned PDF is sent, Testchat SHALL send each page as its own labelled image in page order, and SHALL resize every image so its longest edge is at most 1600 pixels.
* **AC-254:** IF the selected model is not listed in VISION_MODELS, the conversation's images and scanned pages exceed 20, or image data is unreadable, Testchat SHALL refuse with a readable message before web search or inference, such that no model request is made. It SHALL never silently drop an image.
* **AC-255:** WHEN choosing files, the picker SHALL offer PNG, JPEG and WebP alongside documents, and each pending image SHALL show a thumbnail beside its name and size.
* **AC-256:** WHEN asking a follow-up in a conversation with images, including after a reload, Testchat SHALL send the saved images again without re-attaching them.
* **AC-257:** WHEN preparing a request, Testchat SHALL send documents as text and images and scanned PDFs as images, never one as the other.

## Conversation attachments M3 — Excel (.xlsx) and startup picker lock

* **AC-258:** WHEN an unencrypted `.xlsx` workbook is supplied, Testchat SHALL extract each non-empty worksheet's name and cell text in sheet and row order (using cached values or formula text) while keeping the filename, byte length and original bytes as a document record.
* **AC-259:** IF an `.xlsx` workbook is blank, malformed, encrypted, suspicious in archive path or expanded size, or produces more than 24000 UTF-8 bytes of text, or if a legacy `.xls` file is supplied, Testchat SHALL refuse it with a readable explanation and leave the draft usable.
* **AC-260:** WHEN choosing files, the picker SHALL offer `.xlsx` alongside existing documents and images, and pending `.xlsx` files SHALL appear as document chips without image thumbnails.
* **AC-261:** WHEN a user sends a question with an `.xlsx` attachment, Testchat SHALL save the workbook with that user message and send its extracted worksheet text as a document on the initial turn, across follow-ups and reloads, and together with web search when armed.
* **AC-262:** WHILE initial conversation history (`GET /api/v1/threads`) has not yet loaded, including while `history unavailable — retrying` is shown, Testchat SHALL keep `model-select` disabled, and WHEN initial history loads it SHALL enable `model-select` after restoring or creating the open conversation.

## Model picker refresh on open (v147)

* **AC-263:** WHEN the user opens the model picker (`model-select`) after initial history has loaded, Testchat SHALL re-fetch `/api/v1/models` and update the dropdown options with any newly ready or changed models while preserving the active conversation's selection rules.

## Folder access (v148)

Outcome: the user connects a folder to a chat and asks about anything in it; the model finds and reads the files itself, read-only, and the reply shows what was opened. Deferred: more than one folder per chat, reading text inside photos during search, writing files, an index for very large folders (over 5000 files).

* **AC-264:** WHEN the model reads a file in the connected folder, Testchat SHALL return its text for plain text of any extension or none (recognised by content), text PDF, `.docx` and `.xlsx`.
* **AC-265:** WHEN the model lists or searches the folder, Testchat SHALL cover all subfolders, match file names and file text without regard to case, and state how many files had no searchable text.
* **AC-266:** WHEN a file is longer than one section, Testchat SHALL return it section by section with the position of the next one, such that joining the sections gives the whole text. The attachment text limit does not apply.
* **AC-267:** WHEN the model opens a picture or a scanned PDF, Testchat SHALL show it as images to a model listed in VISION_MODELS, and SHALL tell any other model that it cannot see it.
* **AC-268:** IF a requested path leads outside the connected folder, including through `..`, an absolute path or a link, Testchat SHALL refuse it without returning any of its content.
* **AC-269:** WHILE a folder is connected, Testchat SHALL leave hidden files, clutter folders and files that usually hold passwords or keys out of listing, searching and reading.
* **AC-270:** WHILE a folder is connected, Testchat SHALL offer lookups that only read, such that every file in the folder is unchanged afterwards.
* **AC-271:** WHEN a document in the folder has changed since it was last read, Testchat SHALL read it again and return the new text.
* **AC-272:** IF a file cannot be read, Testchat SHALL tell the model the reason and record that the file was not read.
* **AC-273:** WHEN the user names a folder, Testchat SHALL confirm its full path, name and number of readable files, and IF it is missing, hidden, relative or covers the whole home folder it SHALL refuse with a readable reason.
* **AC-274:** IF a request arrives under a host name other than localhost or 127.0.0.1, Testchat SHALL refuse it with 400.
* **AC-275:** WHEN the model asks for lookups, Testchat SHALL run each one, return its result or the reason it failed, and continue until the model answers.
* **AC-276:** WHEN a lookup runs, Testchat SHALL send the browser a `step` event naming it, before the answer.
* **AC-277:** WHEN a chat has no folder, Testchat SHALL send the same model request as before, with no lookup tools.
* **AC-278:** WHEN a question uses a folder together with web search, attached documents and history, Testchat SHALL send each of them once and SHALL search the web with the typed question alone.
* **AC-279:** WHEN the model opens a picture, Testchat SHALL place it, labelled with its file name, after the lookup results in the next model request.
* **AC-280:** IF the connected folder can no longer be opened, Testchat SHALL show a readable error and make no web search or model request.
* **AC-281:** IF one question needs more than 25 rounds of lookups, Testchat SHALL stop with a readable message, and SHALL stop returning file text past 150000 characters.
* **AC-282:** WHEN a chat is saved, Testchat SHALL keep its folder path and the lookups made for each reply.
* **AC-283:** WHEN the user connects a folder, Testchat SHALL show the folder's name in the top bar and send its path with each question in that chat.
* **AC-284:** WHEN a reply used lookups, Testchat SHALL list them under the reply.
* **AC-285:** WHEN the page is reloaded, Testchat SHALL show the same folder and the same lookups as before.
* **AC-286:** WHEN the user removes the folder, Testchat SHALL forget it for that chat such that the next question is sent without a folder and earlier replies keep their lookups.
* **AC-287:** WHEN the user switches chats, Testchat SHALL show the folder of the open chat, and a new chat SHALL start with none.
* **AC-288:** IF a folder is refused, Testchat SHALL show the reason in the dialog, and WHEN the user cancels it SHALL close the dialog, such that the chat keeps the folder it had.
* **AC-289:** WHEN the user picks a folder in the Mac's own dialog, Testchat SHALL connect it, and IF they cancel that dialog it SHALL do nothing, such that the chat keeps the folder it had.
* **AC-290:** WHEN a reply in a chat with a folder used no lookups, Testchat SHALL say that no files were opened.

## One + button for files and folders (v149)

Outcome: the + button is the only way in for files and folders; the v148 top-bar button and its dialog are gone. Accepted by the CEO in live use on 2026-12-22. AC-283, AC-288 and AC-289 are superseded.

* **AC-291:** WHEN the user presses the + button, Testchat SHALL open one Mac window that takes files, a folder or both, attach the files to the message and connect the folder to the open chat, and IF nothing is chosen it SHALL change nothing.
* **AC-292:** IF the Mac window is unavailable, Testchat SHALL open the browser's own file picker instead.
* **AC-293:** WHILE a chat has a folder, Testchat SHALL show its name in a tag beside the message box, or above it where there is no room beside it, and WHEN the user removes it there Testchat SHALL forget it, such that the tag disappears and the next question is sent without a folder.
* **AC-294:** IF a choice has more than one folder, a folder without readable files, more than four files or a file over 5 MiB, Testchat SHALL refuse it with a readable reason above the message box, such that the typed question and the connected folder stay as they were.
* **AC-295:** WHEN a new choice is accepted or the window is closed without choosing, Testchat SHALL remove the earlier reason, such that no old message stays on screen.

## Context readout, V button and early attachments (v150)

Outcome: the status line shows how full the model's context is, the Vortex button is a square V, and a file picked while the page is still loading is no longer lost. The first two were accepted by the CEO in a live preview on 2026-12-22. AC-185 is superseded by AC-302 for the visible text only.

* **AC-296:** WHEN a model reply ends and the model server reported its token counts, Testchat SHALL send the browser one `usage` event before `done`, holding the tokens used by the question and its reply and the context size Vortex runs that model with, and IF the server reports counts more than once the last SHALL hold.
* **AC-297:** IF the context size is not known, Testchat SHALL still send the count, with no size, and IF the server reports no counts Testchat SHALL send no `usage` event, such that the reply itself is the same either way.
* **AC-298:** WHEN a question uses a folder, web search, attached documents or history, Testchat SHALL report the count of the last model request made for it.
* **AC-299:** WHEN a reply reported its count, Testchat SHALL show it in the status line after the RAM figure as `Context used/size (share%)`, only the share where there is no room for the numbers, and only the count where the size is not known.
* **AC-300:** WHILE a chat uses 80% or more of the context, Testchat SHALL show the figure in amber, and from 95% in red.
* **AC-301:** WHEN a chat is saved, Testchat SHALL keep the count with its reply, such that reloading the page or returning to the chat shows it again and a chat without a count shows none.
* **AC-302:** The `manage-in-vortex` control SHALL show a "V" and carry "Manage models in Vortex ↗" as its tooltip and accessible name.
* **AC-303:** WHEN the user attaches a file before the saved history has loaded and there turn out to be no chats, Testchat SHALL keep the file, such that it is still attached once the page has made the first chat.

## Folder picked while the page loads (v151)

Outcome: a folder chosen before the chats have loaded is no longer lost, as AC-303 already ensures for files.

* **AC-304:** WHEN the user presses the + button before the chats have loaded and chooses a folder, Testchat SHALL show the folder at once and connect it to the chat that opens, such that it is sent with that chat's questions and still there after a reload, and IF the user removes it before then Testchat SHALL connect nothing.

## Context limit before the first reply (v152)

Outcome: the context readout is no longer blank until a reply arrives. Chosen by the CEO on 2026-12-22. AC-301 is superseded by AC-307 only where it says a chat without a count shows none.

* **AC-305:** WHEN the browser asks for `GET /api/v1/context-sizes`, Testchat SHALL return the context size of every model Vortex knows it for, such that models without a known size are left out, and IF Vortex is not set up or cannot say, the list SHALL be empty.
* **AC-306:** WHILE the open chat has no messages and the picked model's context size is known, Testchat SHALL show the readout as `Context 0/size (0%)`, or `Context 0%` where there is no room, such that picking another model shows that model's size, and nothing where it is not known.
* **AC-307:** WHILE the open chat has messages but no count, Testchat SHALL show only the size, as `Context –/size`, such that a chat of unknown length, or one whose first reply failed, is never shown as empty.
* **AC-308:** Testchat SHALL list the models without waiting for the context sizes, such that a slow answer about sizes never delays choosing a model.

## Chat history survives a power cut (v153)

Outcome: saves were swapped in whole but never forced onto the drive, so a power cut or system crash could leave the chat history empty. Each save now takes about 4 ms longer. Browser tests that reload the page now wait for the save they rely on.

* **AC-309:** WHEN a save replaces the chat history, Testchat SHALL first force the new history and the backup onto the drive, such that a power cut at any moment leaves either the earlier or the new history whole, never an empty or cut-short file.
* **AC-310:** IF the new history cannot be forced onto the drive, Testchat SHALL report the save as failed, such that the earlier history stays in place and no temporary file is left behind.
* **AC-311:** IF the drive does not support the full flush, Testchat SHALL use the ordinary one, and IF the folder cannot be flushed after the swap Testchat SHALL log it, such that the save still counts as done.

## Ask again, copied chats, dates, unsent text and quick jump (v154)

Outcome: the same question can be put to several models and the answers compared, and chats are easier to find, continue and keep. Proposed and built at the CEO's request, and accepted by the CEO in a live preview on 2026-12-25.

* **AC-312:** WHEN the user asks a stored question again with a ready model, Testchat SHALL send the same question with the history that came before it to that model and keep the new answer beside the earlier ones, such that the new answer is on show, no earlier answer or later message is lost, and the model picked for the chat stays as it was.
* **AC-313:** WHEN a question is asked again, Testchat SHALL send the files it was asked with and search the web only if the answer on show had web sources, such that the text, files and web button waiting for the next message stay as they are.
* **AC-314:** WHEN the user chooses all other models, Testchat SHALL ask them one after another, such that no two answer at once, and IF one fails or the user presses Stop Testchat SHALL ask no further ones.
* **AC-315:** IF a repeat gets no answer, Testchat SHALL show the reason and the earlier answer, such that nothing stored has changed, and IF it is stopped or cut off part way Testchat SHALL keep the part received as one more answer.
* **AC-316:** WHILE a reply has more than one answer, Testchat SHALL show which one is on show and let the user move between them, such that the choice and every answer are still there after a reload and only the answer on show is sent as history or found by search.
* **AC-317:** WHEN the user presses Compare, Testchat SHALL show every answer side by side with its model, and WHEN the user picks one there Testchat SHALL put it on show, such that the view is closed and the chat continues from that answer.
* **AC-318:** WHEN the ask-again menu opens, Testchat SHALL check which models are ready, such that the menu lists a model started since the page loaded, and IF none is ready it says so.
* **AC-319:** WHILE a question has no answer and none is on its way, Testchat SHALL offer to get one, such that the answer is stored directly after that question.
* **AC-320:** WHEN the user continues from a reply in a new chat, Testchat SHALL open a copy of the chat up to that reply with the same model, such that the original is unchanged, a line after the copied part names the original, and the line leads back to it while it exists.
* **AC-321:** Testchat SHALL list the chats under headings for when each was last used (Today, Yesterday, Last 7 days, the month, or Older where no time is known), such that each heading appears once and a chat moves under Today when a message is sent in it.
* **AC-322:** WHILE a chat has unsent text, Testchat SHALL keep that text with the chat in this browser, such that switching chats or reloading shows each chat its own text, and WHEN the text is sent or the chat is deleted the text is gone.
* **AC-323:** WHEN the user types before the chats have loaded, Testchat SHALL keep the text for the chat that opens, such that it is still in the message box.
* **AC-324:** WHEN the user presses Cmd+K (Ctrl+K where there is no Cmd key) or the button beside the chat search, Testchat SHALL open a quick jump that finds chats by title and then by what was said, themes by name and actions, such that Enter opens or runs the marked one, Escape closes it, and it never opens over another dialog.
* **AC-325:** WHEN the user saves a chat as a file, Testchat SHALL download it as Markdown named after the chat, such that it holds each message with its author and time and leaves out the model's reasoning.
* **AC-326:** WHEN a reply ends, Testchat SHALL move the cursor to the message box only if the user is not typing elsewhere, such that a title, search or dialog in use is not interrupted.
* **AC-327:** WHEN the user deletes a message pair that has several answers, Testchat SHALL say how many answers go with it, such that all of them are removed on confirmation.

## Faster model list (v155)

Outcome: the model list waits for Vortex once, not twice. Chosen by the CEO on 2026-12-25.

* **AC-328:** WHEN the browser asks for `GET /api/v1/models`, Testchat SHALL send Vortex one request and take both the ready models and `router.reachable` from its answer, such that the wait is one Vortex answer long and the list never disagrees with the state shown beside it.

## Long chats go on (v156)

Outcome: a chat no longer stops at its 52nd question. Chosen by the CEO on 2026-12-26.

* **AC-329:** WHILE a chat has more than 100 earlier messages, Testchat SHALL send its 100 most recent ones with each question, starting with a question, such that the chat goes on however long it is, no stored message is removed, and the status line says that the model sees only the last 100 messages.

## Clear reasons for two failures (v157)

Outcome: a message that is too long and an empty answer each say what went wrong. Chosen by the CEO on 2026-12-26.

* **AC-330:** IF a message is longer than 32,000 characters, Testchat SHALL not send it and SHALL say how long it is and what the most is, such that the text stays where it was typed, the chat is unchanged, and the note goes when a message is sent.
* **AC-331:** IF a model ends its reply without having sent any text, Testchat SHALL say that the model gave no answer, such that it is not reported as an unavailable model.

## Nine faults found by the seven users (v158)

Outcome: messages, files and answers are no longer lost or hidden in everyday, impatient use. Chosen by the CEO on 2026-12-26.

* **AC-332:** WHILE a reply is arriving, Testchat SHALL keep its newest line in view however much one update adds, such that it stops when the user scrolls up and goes on once they are back at the bottom.
* **AC-333:** WHEN a chat cannot be saved, Testchat SHALL say so, keep the chat in the browser and try again until it is saved, such that a reload in between loses no message.
* **AC-334:** WHEN two windows add to the history at the same time, Testchat SHALL keep what both wrote, such that two new chats stay two chats and one chat continued in both becomes two, the later one named with "(2)". The reload warning of AC-201 remains for a chat renamed in both windows and for a conflict that cannot be settled.
* **AC-335:** WHEN the user double-clicks Send, Testchat SHALL send the message once and SHALL not stop its reply.
* **AC-336:** WHILE files wait to be sent, Testchat SHALL keep them with their chat when the user looks at another one, such that an upload still under way lands in the chat it was started in and an earlier refusal goes when another file is attached.
* **AC-337:** THE name of a waiting file SHALL have a contrast of at least 4.5 to 1 in every theme.
* **AC-338:** WHEN a reply contains a table, Testchat SHALL show it as a table, such that cell text is never read as page code and a wide table scrolls inside its message.
* **AC-339:** WHEN the user asks for a new chat while an untouched new chat is open, Testchat SHALL stay in that chat.
* **AC-340:** WHEN a chat search finds nothing, Testchat SHALL say so, such that asking for a new chat ends the search.

## Pictures (v159)

Outcome: the user picks a picture model in the model list, types what they want to see and gets a picture as the reply, drawn on this Mac. Chosen by the CEO on 2026-12-27. Deferred: changing a picture with a follow-up message, picture sizes, and removing the files of deleted chats.

* **AC-341:** WHILE a picture model is named in IMAGE_MODELS and its command is installed, Testchat SHALL list it in the model list under its own heading, such that Testchat never picks it for the user and still picks a sole ready chat model.
* **AC-342:** WHEN the user sends a message to a picture model, Testchat SHALL draw it on this Mac without going online or asking a chat model and show the picture as the reply, such that the picture is still there after a reload.
* **AC-343:** WHILE a picture is being drawn, Testchat SHALL show how many seconds it has taken, and WHEN the user presses Stop it SHALL end the drawing, such that no reply and no unfinished file is left and the next picture can start.
* **AC-344:** IF a picture cannot be drawn, Testchat SHALL say so, and IF less memory is free than the model needs it SHALL say how much is needed and free before starting, such that the question stays and can be asked again.
* **AC-345:** WHILE one picture is being drawn, Testchat SHALL keep any other waiting, such that two are never drawn at once.
* **AC-346:** WHEN the user clicks a picture, Testchat SHALL show it larger until Escape or another click, and WHEN they press Save picture it SHALL download it under a name made from the request.
* **AC-347:** IF a stored picture is no longer on this Mac, Testchat SHALL say so in its place and offer no download.
* **AC-348:** WHEN the user asks again, Testchat SHALL offer picture models for a picture and chat models for words, such that several pictures can be stepped through and compared side by side.
* **AC-349:** IF files wait to be sent to a picture model, Testchat SHALL refuse with a reason, such that the text, the files and the chat are unchanged.
* **AC-350:** WHEN a chat with a picture goes on with a chat model, Testchat SHALL send the picture as the text of what was asked for.
* **AC-351:** Testchat SHALL serve only pictures it named itself from its pictures folder and SHALL answer 404 for anything else.

## Saving new files (v160)

Outcome: the user lets a chat save in its connected folder, asks for a file and finds it there, signed and recorded. The model can only create: it cannot change or delete a file. Approved by the CEO on 2026-12-27 as a create-only milestone. Deferred: changing and deleting files, Word and Excel files, a screen for the record.

AC-270 is narrowed. Lookups still only read. Files are now created, never changed, WHILE the user has allowed saving in that chat (AC-352 to AC-354); otherwise every file in the folder is unchanged afterwards, as before.

* **AC-352:** WHEN the user asks for a file in a chat that may save, Testchat SHALL let the model save it in the connected folder, subfolders included, and tell the model the name it got, such that the file is on the Mac when the reply ends.
* **AC-353:** WHILE saving is off for a chat, Testchat SHALL refuse every save and tell the model how the user can allow it, such that no file is created.
* **AC-354:** IF the name of a new file is taken, Testchat SHALL save it under the next free numbered name, such that the file already there keeps its content.
* **AC-355:** IF a name leads outside the connected folder, is hidden, is one that usually holds passwords or keys, or does not end in a supported text type, Testchat SHALL refuse it with a reason, such that nothing is created inside or outside the folder.
* **AC-356:** IF a file would be empty or over 1 MB, or is the twenty-first for one question, Testchat SHALL refuse it with a reason, such that nothing is created.
* **AC-357:** WHEN a note or web page is saved, Testchat SHALL end it with a line naming the model, Testchat and the date (a comment in a web page), and SHALL save data and code exactly as written.
* **AC-358:** WHEN a file is saved, Testchat SHALL add its full path, model, chat, question and time to a record beside the chat history.
* **AC-359:** IF a file cannot be written or recorded, Testchat SHALL say so in the reply, such that no half-written or unrecorded file stays in the folder.
* **AC-360:** WHEN the reading limit for a question is reached, Testchat SHALL still let the model save.
* **AC-361:** WHILE a chat has a folder, Testchat SHALL show in the folder's tag whether the model may save there, read-only at first, and WHEN the user presses it SHALL switch it for the next question, such that it is the same after a reload.
* **AC-362:** WHEN the user connects a different folder, removes the folder or opens a new chat, Testchat SHALL start read-only again.
* **AC-363:** WHEN a reply saved files or was refused one, Testchat SHALL show each in the reply without a click, such that they are there after a reload.
* **AC-364:** IF a reply fails or is stopped after a file was saved, Testchat SHALL keep the reply with the saved file named in it, such that it is there after a reload.

## The folder tag shows write access (v161)

Outcome: the user sees at a glance whether the model may save in the folder. Requested by the CEO on 2026-12-27 after seeing v160.

AC-361 is narrowed. The permission is shown by the padlock or pencil and the colour of the tag (AC-365), not by words. The rest stands.

* **AC-365:** WHEN the user connects a folder, Testchat SHALL show it read-only with a padlock on the left of its name and the remove button on the right, and WHEN the user presses the padlock it SHALL show a pencil and give the whole tag the theme's strong colour, such that a chat that may save is told apart at a glance until the user presses again.

## The thinking button (v162)

Outcome: thinking text shows while it arrives, the button remembers its setting, and off no longer looks like on. Chosen by the CEO on 2026-12-28.

* **AC-366:** WHILE a model is thinking and has not yet answered, WHEN the thinking button is on, Testchat SHALL show the thinking text below the "thinking..." placeholder as it arrives, such that pressing the button shows or hides it at once.
* **AC-367:** WHEN the page is reloaded, Testchat SHALL keep the thinking button as the user last left it, such that it is also the same in every chat, and it is off until first pressed.
* **AC-368:** WHILE the thinking button is off, Testchat SHALL show it as an outline without a fill, and WHILE it is on SHALL show it filled, such that the two are told apart in every theme, with the pointer on the button or away from it.

## Room for files (v163)

Outcome: about 80 pages fit in a chat, with a meter; bigger and more files, every plain-text format, iPhone photos and pasted screenshots. Agreed with the CEO on 2026-12-28.

AC-227: narrowed. An older text encoding is read, not refused (AC-370).
AC-229: The limit is 25 MiB and plain text of any extension is supported (AC-369, AC-372).
AC-233: The page refuses by the picked model's room (AC-377); the server refuses over 1000000 bytes of text.
AC-249: narrowed. A long PDF in which at most half of the pages lack text is read as text.
AC-250: narrowed. A PDF is refused as blank only when every page is; other blank pages are marked (AC-375).
AC-259: The limit for a workbook's text is 1000000 bytes.
AC-294: The limits are ten files and 25 MiB.

* **AC-369:** WHEN a file is plain text, Testchat SHALL read it whatever its extension, or with none, and IF its content is not text or its format is one that is not text, Testchat SHALL refuse it with a readable reason.
* **AC-370:** WHEN a text file is in UTF-16 with its byte mark or in the older Windows encoding, Testchat SHALL read it with its accents and quotes intact.
* **AC-371:** WHEN an iPhone photo (.heic or .heif) is attached, Testchat SHALL keep it as an upright JPEG with the same name and the extension .jpg.
* **AC-372:** WHEN a message is sent, Testchat SHALL take up to 10 files of up to 25 MiB each and up to 1000000 bytes of text, and IF one is over a limit it SHALL refuse it with a readable reason.
* **AC-373:** WHEN an attached original is larger than 1 MiB, Testchat SHALL keep it in a file beside the chats and only its id in the chat, such that it is shown, sent to the model and reopened as before while saving a chat stays fast.
* **AC-374:** WHILE a kept original is older than a week and no chat or backup of the chats names it, Testchat SHALL remove it at the next one kept, such that every original in use stays.
* **AC-375:** WHEN some pages of a PDF have no text and no picture, Testchat SHALL read the others and mark those pages.
* **AC-376:** WHILE text files wait to be sent, Testchat SHALL show what share of the chat's room for files they take together with the files already in the chat, half of the picked model's memory being the whole, and WHEN another model is picked it SHALL show the share for that one.
* **AC-377:** IF the files need more than that room, Testchat SHALL say so and what to do, and refuse to send, such that the typed question and the files stay.
* **AC-378:** WHEN a copied picture or file is pasted into the message box, Testchat SHALL attach it, a screenshot named by the time, and IF text was copied with it, Testchat SHALL paste only the text.
* **AC-379:** WHEN a picture larger than 1 MiB is attached, Testchat SHALL show it, send it, and send it again with later questions, also after a reload.

## Better web search (v164)

Outcome: Testchat searches for what the user means, reads more of each page and looks again when the first pages fall short. Agreed with the CEO on 2026-12-28. Keeping pages for follow-up questions is a build of its own, next.

AC-232: narrowed. The query is written from the user's own messages (AC-386), not only the question.
AC-241: narrowed. The query is the question alone only when the model gives none (AC-381).
AC-252: narrowed as AC-241.
AC-278: narrowed as AC-241.

* **AC-380:** WHEN a question is sent with web search on, Testchat SHALL ask the chat's own model for one or two search queries, giving it the question, the six most recent messages and today's date, and search for those instead of the typed words.
* **AC-381:** IF the model gives no usable query, Testchat SHALL search for the typed question, shortened to 400 characters.
* **AC-382:** WHEN two queries were searched, Testchat SHALL use the best pages of both in turn, each page once and at most eight.
* **AC-383:** WHEN the first pages are in, Testchat SHALL ask the model once whether they answer the question, and IF it names another query SHALL search for it once and add at most four new pages.
* **AC-384:** IF a search fails, Testchat SHALL go on with the others, and IF all of them fail it SHALL answer without the web and say that web search is unavailable.
* **AC-385:** WHEN the web was searched, Testchat SHALL name the queries it used in the `sources` event, such that the page can show them.
* **AC-386:** WHILE a chat's question comes with documents, images or a folder, Testchat SHALL write queries only from what the user typed, such that no file text, file name, folder name or earlier answer is part of the request for them.
* **AC-387:** WHEN a page is found, Testchat SHALL give the model the found passage followed by the text of the page, up to 4000 characters in all.
* **AC-388:** WHEN Testchat asks for a query, it SHALL tell the model to copy names, versions and numbers from the conversation exactly.
* **AC-389:** WHEN the model answers from web pages, Testchat SHALL tell it today's date.

## Remember web pages for follow-ups (v165)

Outcome: Testchat keeps the text of web pages it fetched and gives them to the model on follow-up questions in that chat, without searching again or bloating `threads.json`. Agreed with the CEO on 2026-12-28.

* **AC-390:** WHEN a web search finds pages, Testchat SHALL save those pages (`title`, `url`, `content`) in a JSON file beside the chats and include its 32-character hex id as `pages` in the `sources` event and on the saved reply, also when that reply breaks off, such that `threads.json` holds only the id while saving chats stays fast.
* **AC-391:** IF saving the page file fails on disk, Testchat SHALL log a warning and still send the web-informed answer without a `pages` id, such that a disk error never stops a web search.
* **AC-392:** WHILE a kept page file is older than a week and no chat or backup of the chats names its id, Testchat SHALL remove it at the next save; IF any of those chat files cannot be read, it SHALL remove nothing and still save the new pages, such that every page file still in use stays.
* **AC-393:** WHEN a follow-up question is sent with web search off in a chat that has remembered pages, Testchat SHALL load them from the earlier replies' `pages` ids and give the model today's date and those pages before the question, without running a new web search or showing a new source-links block, and SHALL label each page with its search and its place in that search and ask for pages to be named by a link with their title, such that a page keeps its label after later searches and the user can open what an answer cites.
* **AC-394:** WHEN a chat has remembered pages from several searches, Testchat SHALL give the model the latest search's pages first in their original order followed by earlier pages, each URL at most once (newest winning) and at most 12 pages in all, skipping any missing or invalid page file without error.
* **AC-395:** WHEN a follow-up question is sent with web search on in a chat that already has remembered pages, Testchat SHALL run a fresh web search without putting remembered page text into the query requests, and save the newly found pages on the new reply.
* **AC-396:** WHEN the page is reloaded, an earlier question is edited, a chat is continued from a reply in a new chat, or an answer is switched with "Ask again", Testchat SHALL keep and send only the `pages` ids belonging to the replies up to that point.
* **AC-397:** WHEN a thread is saved and loaded through `/api/v1/threads`, Testchat SHALL round-trip optional 32-hex `pages` ids on replies and alternate answers, reject invalid `pages` values with 422, and load older chats without `pages` unchanged.

## Code colouring and maths (v166)

Outcome: replies show code in colour and formulas as real maths, offline and in every theme, without changing saved chats. KaTeX 0.19.4 (MIT) and highlight.js 11.13.0 (BSD-3-Clause) are stored unchanged in `src/static/vendor/` (third-party files, added before this milestone). Agreed with the CEO on 2026-12-28.

* **AC-398:** WHEN a reply contains a formula between `\(` and `\)` or single `$` signs (inline), or between `\[` and `\]` or `$$` (display), also over several lines and inside lists, tables and bold text, Testchat SHALL show it as typeset maths made by KaTeX, which receives the formula's own characters (`_`, `*`, `<`, `&`, `|` included) unchanged, such that formulas read as maths.
* **AC-399:** Testchat SHALL leave as plain text a `$` preceded by a backslash, an opening `$` followed by a space, a closing `$` preceded by a space or followed by a digit, and every `$` inside code, such that amounts like "$5 and $10" and code stay as written.
* **AC-400:** IF a formula cannot be typeset, or KaTeX or highlight.js is not there, Testchat SHALL show what was written as plain text, delimiters included, and SHALL never let a formula or a code block's language name add links, ids, tags or page code.
* **AC-401:** WHEN a fenced code block names a language that highlight.js knows (aliases included), Testchat SHALL colour the code with colours taken from the current theme's own variables; an unknown, empty or odd language name SHALL leave the code plain, and the code's text and its copy button stay the same.
* **AC-402:** Testchat SHALL show maths and coloured code alike while a reply streams, after a reload, for "Ask again" answers and in the compare view; an unfinished formula or code block SHALL show its text without an error; copying SHALL give the original text, the chat search SHALL still find it, saved chats SHALL stay unchanged, thinking text SHALL stay unformatted, and each formula SHALL be typeset once, such that long replies stream smoothly.
* **AC-403:** Testchat SHALL load KaTeX, its fonts and highlight.js only from its own files, such that maths and code colouring work without internet.
* **AC-404:** WHILE a formula or code block is wider than its reply, it SHALL scroll inside its own box, also at 390 pixels wide, and the Matrix theme's decode effect SHALL leave typeset maths alone.

## Price before a formula on the same line (v167)

Outcome: a price like `$5` before an inline or display formula on the same line stays plain text and lets the formula right after it render as maths. Agreed with the CEO on 2026-12-28.

* **AC-405:** WHEN a reply has a price like `$5` or `$5-$10` before an inline `$...$` or display `$$...$$` formula on the same line, Testchat SHALL leave the price as plain text and typeset the formula that follows it, such that prices never swallow later formulas on the same line.

## Email files (.eml) (v168)

Outcome: Testchat reads `.eml` email files both when attached and inside a connected folder using one shared standard-library reader, showing headers, body text (once, never raw scripts or remote fetches), and enclosed attachment filenames. No new third-party dependencies. Agreed with the CEO on 2026-12-28.

* **AC-406:** WHEN an `.eml` email is extracted, Testchat SHALL return its present `From`, `To`, `Cc`, `Date`, and `Subject` headers followed by its body text, decoding RFC 2047 headers and preserving accents, Indian scripts, and right-to-left text, such that the reader sees who sent the email, when, to whom, and what it says.
* **AC-407:** WHEN an `.eml` email carries both plain-text and HTML alternatives, Testchat SHALL extract the plain-text body once without duplicating the HTML; WHEN an `.eml` email is HTML-only, Testchat SHALL extract plain text while removing `<script>`, `<style>`, `<noscript>`, `<head>`, `<template>`, and `<iframe>` content and never fetching remote images or links; and Testchat SHALL decode legacy encodings and keep long quoted reply threads intact.
* **AC-408:** WHEN an `.eml` email carries enclosed attachments, Testchat SHALL list their filenames on an `Attachments:` line without opening or including their payloads, such that attachment names are visible while binary or large payloads stay out of the extracted text.
* **AC-409:** IF an `.eml` file is empty, damaged, contains null bytes, lacks standard email headers, has neither readable body text nor attachments, exceeds 512 MIME parts, or produces more UTF-8 text than the active limit (1 MB attached, 20 MB in a connected folder), Testchat SHALL reject it with a readable error message and never crash, such that the caller receives an error explaining the refusal.
* **AC-410:** WHEN an `.eml` file is attached through `/api/v1/attachments` or stored in a connected folder, Testchat SHALL extract it through the shared `src.services.email_file` reader so that attachment uploads, chat prompts (including with web search and remembered web pages), and connected-folder `list_files`, `search`, and `read_file` lookups all see the extracted headers and text, while existing file types and saved chats behave unchanged.
* **AC-411:** WHEN the user opens the attachment picker in Testchat, the file input SHALL include `.eml` in its `accept` list, attach and preview a valid `.eml` file, display an error message for a damaged `.eml` file, send the extracted email text in the chat, and keep the saved attachment label after reload.

## Books: EPUB and unencrypted MOBI (v169)

Outcome: Testchat reads `.epub` (stdlib + `html_text.py`) and unencrypted `.mobi` (`mobi==0.4.1`, user-approved) books both when attached and in a connected folder, preserving reading order, headings, and Unicode scripts, stripping scripts and remote images, and refusing copy-protected, damaged, or oversized books cleanly. Agreed with the CEO on 2026-12-28.

* **AC-412:** WHEN an unencrypted `.epub` book is extracted, Testchat SHALL read its chapters in OPF spine reading order with headings intact, preserving accents, Indian scripts, and right-to-left text, such that the full book text appears in the author's intended order.
* **AC-413:** WHEN an unencrypted `.mobi` book is extracted, Testchat SHALL unpack it through `mobi` in a temporary directory that is always removed afterwards and extract its chapters and headings as plain text, preserving accents, Indian scripts, and right-to-left text, such that the book is readable and no temporary directory is left behind.
* **AC-414:** WHEN extracting HTML or XHTML inside an `.epub` or `.mobi` book, Testchat SHALL convert it to plain text through `src.services.html_text` so that `<script>`, `<style>`, `<noscript>`, `<head>`, `<template>`, `<iframe>`, and remote image URLs are removed and no network requests are ever made.
* **AC-415:** IF an `.epub` or `.mobi` book is copy-protected (DRM or archive encryption), Testchat SHALL refuse it with a readable message saying the book is copy-protected and SHALL never attempt to work around copy protection, such that protected books fail cleanly.
* **AC-416:** IF an `.epub` or `.mobi` file is empty, damaged, misnamed, contains a suspicious archive path, exceeds 512 archive entries, unpacks to more than 24 MiB, or produces more UTF-8 text than the active limit (1 MB attached, 20 MB in a connected folder), Testchat SHALL reject it with a readable error message and never crash, such that the caller receives an error explaining the refusal.
* **AC-417:** WHEN an `.epub` or `.mobi` file is attached through `/api/v1/attachments` or stored in a connected folder, Testchat SHALL extract it through the shared `src.services.epub_file` and `src.services.mobi_file` readers (removing `.epub` and `.mobi` from `plain_text.NOT_TEXT` while leaving other unsupported extensions refused), so that uploads, chats (including with web search and remembered web pages), and connected-folder `list_files`, `search`, and `read_file` lookups all work, while existing files and saved chats behave unchanged.
* **AC-418:** WHEN the user opens the attachment picker in Testchat, the file input SHALL include `.epub` and `.mobi` in its `accept` list, attach and preview valid books, show an error message for a protected or damaged book, send the extracted text in the chat, and keep the saved attachment label after reload.

## Auto-scroll to live reply during stream (v170)

Outcome: sending a message scrolls to the live reply and keeps following the bottom as streamed chunks, chrome, sources, or images grow the chat container, while pausing auto-scroll when the user scrolls up. Agreed with the CEO on 2026-12-30.

* **AC-419:** WHEN a user sends a message and the assistant streams a tall multi-paragraph reply in a scrollable chat container, Testchat SHALL scroll to the live reply and keep following the bottom as content grows and finishes, such that the container remains at the bottom (within 80px) without being falsely detached by DOM growth; AND WHEN the user scrolls up manually, Testchat SHALL pause auto-scroll.

## MOBI correctness and same-origin protection (v171)

Outcome: MOBI extraction unpacks the 16-byte PalmDOC header accurately and enforces the active text limit on extracted UTF-8 text rather than raw HTML, and Testchat blocks cross-origin mutating API requests with HTTP 403. Agreed with the CEO on 2026-12-30.

* **AC-420:** WHEN validating a MOBI PalmDOC header in `src.services.mobi_file`, Testchat SHALL unpack the 16-byte big-endian header (compression, unused, 32-bit unsigned text length, 16-bit unsigned record count, 16-bit unsigned record size, 16-bit unsigned encryption type, 16-bit unsigned reserved) so that a non-zero reserved field on an unencrypted book is not misread as DRM, a 16-byte record 0 does not fail unpacking, and a non-zero encryption type at offset 12 is rejected before calling `mobi.extract`.
* **AC-421:** WHEN enforcing the active size `limit` on extracted MOBI HTML in `src.services.mobi_file`, Testchat SHALL measure the UTF-8 encoded byte length of the extracted plain text after `html_to_text` conversion rather than the raw HTML byte length, such that a markup-heavy book whose extracted UTF-8 text is within `limit` succeeds while a book whose extracted UTF-8 text exceeds `limit` is rejected.
* **AC-422:** WHEN a mutating HTTP request (`POST`, `PUT`, `DELETE`, `PATCH`) arrives at `/api/...` with a non-local `Origin` header (anything other than `http`/`https` on `localhost`, `127.0.0.1`, or `testserver`) or with `Sec-Fetch-Site: cross-site`, Testchat SHALL reject it with HTTP 403 before running the route handler, while allowing same-origin local requests, requests without those headers, and safe `GET`/`HEAD`/`OPTIONS` requests, such that cross-origin callers cannot mutate local chats, settings, or folders.

## Web-search cleanup and single-read storage (v172)

Outcome: web-search page cleanup avoids reading chat history files when no cached web page is old enough to remove, and storage snapshot helpers read the snapshot file at most once per call under the lock. Agreed with the CEO on 2026-12-30.

* **AC-423:** WHEN `forget_unused` in `src.services.web_pages` runs (directly or via `keep`) and there are no `.json` files in `web-pages/` older than `UNUSED_DAYS` (or the folder does not exist), Testchat SHALL return immediately without reading any chat or backup files beside `TESTCHAT_DATA`; AND WHEN one or more `.json` files are older than `UNUSED_DAYS`, Testchat SHALL read all chat and backup files whose names start with the chats file's stem, abort without removing anything if any cannot be read, and remove only the old `.json` files not referenced in any of them.
* **AC-424:** WHEN `load_snapshot` or `save_snapshot` in `src.services.storage` runs against an existing snapshot file, Testchat SHALL open and read the snapshot file at most once under the lock rather than re-reading it via a second load or read helper, preserving validation, `.corrupt-*` quarantine, `.bak` rotation, revision increments, and crash-safe flushing.

## Per-chat generation state and controls (v173)

Outcome: generation state, cancellation, and token-speed reporting are isolated per conversation within a browser tab so switching chats never shows the wrong Send/Stop button, leaks token speed, blocks sending in other chats, or cancels another chat's active generation.

* **AC-425:** WHEN one chat is actively generating a reply and the user switches to another idle or completed chat (or creates a new chat), Testchat SHALL display `Send` (enabled when a ready model is selected) instead of `Stop` and SHALL allow sending a message in that chat immediately while the first chat continues generating in the background; AND WHEN the user switches back to a generating chat, Testchat SHALL display `Stop` and its live streaming reply.
* **AC-426:** WHEN the user clicks `Stop` while viewing a generating chat, Testchat SHALL abort only that chat's active stream and restore `Send` for that chat, leaving any other chat's active generation running undisturbed until it finishes or is stopped in its own view.
* **AC-427:** THE `status-tps` readout SHALL display only the currently viewed chat's token speed: live `tok/s` while that chat is generating, that chat's last completed `avg … tok/s` once finished in this tab, and empty for a chat that has not generated in this tab yet, such that a background chat's ticks or completion never overwrite the viewed chat's readout.
* **AC-428:** WHEN two chats generate replies simultaneously in the same browser tab, Testchat SHALL maintain independent stream buffers, timers, abort controllers, and live bubbles per chat so that both replies complete and persist to their own chats with their own text and without overwriting or corrupting each other.
* **AC-429:** WHILE one chat is generating, Testchat SHALL allow editing/resending, deleting a message pair, and opening "Ask again" in another idle chat, SHALL still guard those actions on the generating chat itself, SHALL abort only the deleted chat's stream if a generating chat is deleted, and SHALL migrate a thread's active stream, rewind hold, and token-speed entry if conflict reconciliation reassigns that thread's ID.
