# ERD-DELTA v159 — Pictures

A picture model is an MFLUX command on this Mac. `picture_models` knows the two supported ones and lists those named in IMAGE_MODELS whose command exists in MFLUX_BIN (default ~/.local/bin). `pictures.draw` lets one drawing run at a time, checks free memory, and keeps the PNG as `pictures/<32 hex>.png` beside the chat history. `picture_run.run` runs the command offline and ends it on Stop or after 15 minutes.

`POST /api/v1/chat` hands a message for a picture model to `picture_reply` before any other work. The stream then holds one new SSE event, `picture` with `{"id"}`, followed by `done`; failures use the existing `error` event. Stop reaches the drawing through `llm.current_call`, as it does a chat model.

The stored reply has `picture` (the id) and the text "[Picture: <what was asked>]". That text is never drawn on the page; search and later chat models use it. `pictures.js` replaces the bubble's text with the picture wherever a reply is drawn: live, after a reload and in the compare view.

The commands are not in the VM. The tests put stand-in commands in their place; real drawings are tried on the Mac.

## Changed acceptance criteria

- AC-341: WHILE a picture model is named in IMAGE_MODELS and its command is installed, Testchat SHALL list it in the model list under its own heading, such that Testchat never picks it for the user and still picks a sole ready chat model.
- AC-342: WHEN the user sends a message to a picture model, Testchat SHALL draw it on this Mac without going online or asking a chat model and show the picture as the reply, such that the picture is still there after a reload.
- AC-343: WHILE a picture is being drawn, Testchat SHALL show how many seconds it has taken, and WHEN the user presses Stop it SHALL end the drawing, such that no reply and no unfinished file is left and the next picture can start.
- AC-344: IF a picture cannot be drawn, Testchat SHALL say so, and IF less memory is free than the model needs it SHALL say how much is needed and free before starting, such that the question stays and can be asked again.
- AC-345: WHILE one picture is being drawn, Testchat SHALL keep any other waiting, such that two are never drawn at once.
- AC-346: WHEN the user clicks a picture, Testchat SHALL show it larger until Escape or another click, and WHEN they press Save picture it SHALL download it under a name made from the request.
- AC-347: IF a stored picture is no longer on this Mac, Testchat SHALL say so in its place and offer no download.
- AC-348: WHEN the user asks again, Testchat SHALL offer picture models for a picture and chat models for words, such that several pictures can be stepped through and compared side by side.
- AC-349: IF files wait to be sent to a picture model, Testchat SHALL refuse with a reason, such that the text, the files and the chat are unchanged.
- AC-350: WHEN a chat with a picture goes on with a chat model, Testchat SHALL send the picture as the text of what was asked for.
- AC-351: Testchat SHALL serve only pictures it named itself from its pictures folder and SHALL answer 404 for anything else.

## Superseded acceptance criteria

None.

## Changed files

- `src/services/picture_models.py` — NEW
- `src/services/picture_run.py` — NEW
- `src/services/pictures.py` — NEW
- `src/api/pictures.py` — NEW
- `src/main.py` — EDIT
- `src/api/threads.py` — EDIT
- `src/api/models.py` — EDIT
- `src/api/chat.py` — EDIT
- `src/static/pictures.css` — NEW
- `src/static/pictures.js` — NEW
- `src/static/index.html` — EDIT
- `src/static/catalog.js` — EDIT
- `src/static/answers.js` — EDIT
- `src/static/threads.js` — EDIT
- `src/static/app.js` — EDIT

## Test-to-file mapping

* `tests/test_pictures.py::test_models_are_listed_only_when_named_and_installed` -> `src/api/models.py`
* `tests/test_pictures.py::test_a_message_becomes_a_picture` -> `src/api/chat.py`
* `tests/test_pictures.py::test_a_chat_model_is_not_asked` -> `src/api/chat.py`
* `tests/test_pictures.py::test_a_failed_drawing_says_so_and_leaves_nothing` -> `src/api/chat.py`
* `tests/test_pictures.py::test_too_little_memory_is_said_before_drawing` -> `src/api/chat.py`
* `tests/test_pictures.py::test_unknown_memory_does_not_stop_a_drawing` -> `src/api/chat.py`
* `tests/test_pictures.py::test_pictures_are_drawn_one_at_a_time` -> `src/api/chat.py`
* `tests/test_pictures.py::test_stopping_ends_the_drawing` -> `src/services/pictures.py`
* `tests/test_pictures.py::test_only_drawn_pictures_are_served` -> `src/main.py`
* `tests/test_pictures.py::test_a_picture_is_saved_with_its_chat` -> `src/api/threads.py`
* `tests/test_ui_pictures.py::test_a_picture_model_is_never_picked_for_the_user` -> `src/static/catalog.js`
* `tests/test_ui_pictures.py::test_ask_see_enlarge_save_and_reload` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_stop_ends_the_drawing` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_a_failure_says_why_and_can_be_asked_again` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_a_missing_picture_says_so` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_draw_again_with_the_other_model_and_compare` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_words_are_asked_again_of_chat_models_only` -> `src/static/answers.js`
* `tests/test_ui_pictures.py::test_files_are_refused_by_a_picture_model` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_a_chat_model_is_told_what_was_drawn` -> `src/static/app.js`
* `tests/test_ui_pictures.py::test_the_picture_is_served_to_the_page` -> `src/static/app.js`

## Task DAG

Task order: T5 (src/services/picture_models.py) -> T6 (src/services/picture_run.py) -> T7 (src/services/pictures.py) -> T8 (src/api/pictures.py) -> T9 (src/main.py) -> T10 (src/api/threads.py) -> T11 (src/api/models.py) -> T12 (src/api/chat.py) -> T13 (src/static/pictures.css) -> T14 (src/static/pictures.js) -> T15 (src/static/index.html) -> T16 (src/static/catalog.js) -> T17 (src/static/answers.js) -> T2 (src/static/threads.js) -> T1 (src/static/app.js)

`src/services/picture_run.py` depends on `src/services/picture_models.py`
`src/services/pictures.py` depends on `src/services/picture_run.py`
`src/api/pictures.py` depends on `src/services/pictures.py`
`src/main.py` depends on `src/api/pictures.py`
`src/api/threads.py` depends on `src/main.py`
`src/api/models.py` depends on `src/api/threads.py`
`src/api/chat.py` depends on `src/api/models.py`
`src/static/pictures.css` depends on `src/api/chat.py`
`src/static/pictures.js` depends on `src/static/pictures.css`
`src/static/index.html` depends on `src/static/pictures.js`
`src/static/catalog.js` depends on `src/static/index.html`
`src/static/answers.js` depends on `src/static/catalog.js`
`src/static/threads.js` depends on `src/static/answers.js`
`src/static/app.js` depends on `src/static/threads.js`

## Coder briefs (verbatim)

### T5 — src/services/picture_models.py (new)

Create src/services/picture_models.py with exactly this content. Write nothing else.

```python
"""The picture models this Mac can draw with (MFLUX commands)."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PictureModel:
    name: str
    command: str
    args: tuple[str, ...]
    needs_gb: int  # free memory to have before starting


_KNOWN = {
    "z-image-turbo": PictureModel(
        "Z-Image Turbo",
        "mflux-generate-z-image-turbo",
        (
            "--model",
            "mflux-community/z-image-turbo-mflux-bf16",
            "--base-model",
            "z-image-turbo",
        ),
        16,
    ),
    "qwen-image-2.1": PictureModel(
        "Qwen-Image-2.1", "mflux-generate-qwen-2.1", ("--steps", "40"), 26
    ),
}


def command_path(model: PictureModel) -> Path:
    folder = os.environ.get("MFLUX_BIN") or "~/.local/bin"
    return Path(folder).expanduser() / model.command


def available() -> dict[str, PictureModel]:
    """The models named in IMAGE_MODELS whose command is installed, in that order."""
    names = [n.strip() for n in os.environ.get("IMAGE_MODELS", "").split(",")]
    return {
        n: _KNOWN[n] for n in names if n in _KNOWN and command_path(_KNOWN[n]).is_file()
    }


def rows() -> list[dict]:
    return [
        {"id": model_id, "source": "image", "display_name": model.name}
        for model_id, model in available().items()
    ]
```

### T6 — src/services/picture_run.py (new)

Create src/services/picture_run.py with exactly this content. Write nothing else.

```python
"""Runs one drawing command, and ends it when it is no longer wanted."""

import os
import subprocess
import time
from collections.abc import Callable

TIME_LIMIT = 900.0


def run(command: list[str], stopped: Callable[[], bool]) -> bool:
    """True when the command finished without a fault."""
    # The models are on this Mac already: never go online for them.
    env = {**os.environ, "HF_HUB_OFFLINE": "1"}
    process = subprocess.Popen(
        command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    end = time.monotonic() + TIME_LIMIT
    try:
        while not stopped() and time.monotonic() < end:
            try:
                return process.wait(timeout=0.2) == 0
            except subprocess.TimeoutExpired:
                continue
        return False
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
```

### T7 — src/services/pictures.py (new)

Create src/services/pictures.py with exactly this content. Write nothing else.

```python
"""Draws one picture at a time with an MFLUX command and keeps it as a PNG."""

import os
import re
import threading
import uuid
from collections.abc import Callable
from pathlib import Path

from src.services import picture_models, picture_run

FAILED = "The picture could not be drawn. Please try again."
_one_at_a_time = threading.Lock()


class PictureError(Exception):
    """Says in plain words why there is no picture."""


def folder() -> Path:
    return Path(os.environ.get("TESTCHAT_DATA", "data/threads.json")).parent / "pictures"


def find(picture_id: str) -> Path | None:
    if not re.fullmatch(r"[0-9a-f]{32}", picture_id):
        return None
    path = folder() / f"{picture_id}.png"
    return path if path.is_file() else None


def draw(
    prompt: str,
    model_id: str,
    stopped: Callable[[], bool],
    free_gb: Callable[[], float | None],
) -> str | None:
    """Return the new picture's id, or None if the user stopped it."""
    while not _one_at_a_time.acquire(timeout=0.2):
        if stopped():
            return None
    try:
        model = picture_models.available()[model_id]
        _check_memory(model, free_gb())
        return _draw(prompt, model, stopped)
    finally:
        _one_at_a_time.release()


def _check_memory(model: picture_models.PictureModel, free: float | None) -> None:
    if free is not None and free < model.needs_gb:
        raise PictureError(
            f"{model.name} needs about {model.needs_gb} GB of free memory and "
            f"{free:.0f} GB is free. Unload a model in Vortex and try again."
        )


def _draw(
    prompt: str, model: picture_models.PictureModel, stopped: Callable[[], bool]
) -> str | None:
    folder().mkdir(parents=True, exist_ok=True)
    picture_id = uuid.uuid4().hex
    path = (folder() / f"{picture_id}.png").resolve()
    command = [str(picture_models.command_path(model)), *model.args]
    command += [f"--prompt={prompt}", "--output", str(path)]
    if picture_run.run(command, stopped) and path.is_file():
        return picture_id
    path.unlink(missing_ok=True)
    if stopped():
        return None
    raise PictureError(FAILED)
```

### T8 — src/api/pictures.py (new)

Create src/api/pictures.py with exactly this content. Write nothing else.

```python
"""Pictures: the reply that draws one, and the route that serves it."""

import json
import logging
from collections.abc import Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from src.api import status
from src.services import llm, picture_models, pictures

logger = logging.getLogger(__name__)

router = APIRouter()


def is_picture_model(model_id: str | None) -> bool:
    return model_id in picture_models.available()


def _free_gb() -> float | None:
    """None when it cannot be measured."""
    used, total = status._ram_totals()
    return total - used if used and total else None


def _event(name: str, data: dict) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


def picture_reply(prompt: str, model_id: str) -> Iterator[bytes]:
    """The chat stream for a picture: `picture` then `done`, or `error`."""
    call = llm.current_call.get()

    def stopped() -> bool:
        return call is not None and call.cancelled

    try:
        picture_id = pictures.draw(prompt, model_id, stopped, _free_gb)
    except pictures.PictureError as exc:
        yield _event("error", {"message": str(exc)})
        return
    except (OSError, KeyError):
        logger.exception("Drawing failed")
        yield _event("error", {"message": pictures.FAILED})
        return
    if picture_id is not None:
        yield _event("picture", {"id": picture_id})
        yield _event("done", {})


@router.get("/api/v1/pictures/{picture_id}")
def get_picture(picture_id: str) -> FileResponse:
    path = pictures.find(picture_id)
    if path is None:
        raise HTTPException(status_code=404, detail="picture not found")
    return FileResponse(path, media_type="image/png")
```

### T9 — src/main.py (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/main.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from src.api.models import router as models_router  # noqa: E402
=======
from src.api.models import router as models_router  # noqa: E402
from src.api.pictures import router as pictures_router  # noqa: E402
>>>>>>> REPLACE
<<<<<<< SEARCH
app.include_router(models_router)
=======
app.include_router(models_router)
app.include_router(pictures_router)
>>>>>>> REPLACE
```

### T10 — src/api/threads.py (replaces)

Reply with exactly these 4 SEARCH/REPLACE blocks for src/api/threads.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from typing import Literal
=======
from typing import Annotated, Literal
>>>>>>> REPLACE
<<<<<<< SEARCH
class Answer(BaseModel):
=======
# The name of a picture in the pictures folder.
PictureId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class Answer(BaseModel):
>>>>>>> REPLACE
<<<<<<< SEARCH
    seconds: float | None = Field(default=None, ge=0)


class CopiedFrom(BaseModel):
=======
    seconds: float | None = Field(default=None, ge=0)
    picture: PictureId | None = None


class CopiedFrom(BaseModel):
>>>>>>> REPLACE
<<<<<<< SEARCH
    # The answers not on show, oldest first, and where the shown one sits
=======
    picture: PictureId | None = None
    # The answers not on show, oldest first, and where the shown one sits
>>>>>>> REPLACE
```

### T11 — src/api/models.py (replaces)

Reply with exactly these 3 SEARCH/REPLACE blocks for src/api/models.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
from src.services.models import context_limits, models_and_router
=======
from src.services import picture_models
from src.services.models import context_limits, models_and_router
>>>>>>> REPLACE
<<<<<<< SEARCH
    source: Literal["lmstudio", "router"]
=======
    source: Literal["lmstudio", "router", "image"]
>>>>>>> REPLACE
<<<<<<< SEARCH
        models=[ModelInfo(**m) for m in models],
=======
        models=[ModelInfo(**m) for m in models + picture_models.rows()],
>>>>>>> REPLACE
```

### T12 — src/api/chat.py (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/api/chat.py, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
import src.services.models as models_mod
=======
import src.services.models as models_mod
from src.api import pictures as pictures_api
>>>>>>> REPLACE
<<<<<<< SEARCH
    endpoint_override = None
=======
    if request.model and pictures_api.is_picture_model(request.model):
        return _StoppableStream(
            pictures_api.picture_reply(request.message, request.model),
            media_type="text/event-stream",
        )
    endpoint_override = None
>>>>>>> REPLACE
```

### T13 — src/static/pictures.css (new)

Create src/static/pictures.css with exactly this content. Write nothing else.

```css
/* Pictures drawn in the chat (pictures.js). */
.chat-bubble.picture { width: min(32rem, 100%); }
.picture-open { display: block; width: 100%; padding: 0; border: 0; background: none; cursor: zoom-in; }
.picture-open img { display: block; width: 100%; height: auto; border-radius: 0.5rem; background: var(--muted-bg); }
.picture-save { display: inline-block; margin-top: 0.5rem; font-size: 0.8rem; color: var(--accent); }
.picture-view { cursor: zoom-out; }
.picture-view img { max-width: calc(100vw - 3rem); max-height: calc(100vh - 3rem); border-radius: 0.5rem; }
```

### T14 — src/static/pictures.js (new)

Create src/static/pictures.js with exactly this content. Write nothing else.

```javascript
// Pictures drawn by a picture model: shown in the reply and larger on click.
// The reply's stored text is what search finds and chat models later see.
window.Pictures = (function () {
  const box = document.createElement('div');
  box.className = 'modal-overlay picture-view';
  box.dataset.testid = 'picture-view';
  box.hidden = true;
  const large = document.createElement('img');
  box.appendChild(large);
  document.body.appendChild(box);

  function close() { box.hidden = true; }
  box.addEventListener('click', close);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && !box.hidden) { e.stopImmediatePropagation(); close(); }
  }, true);

  function isModel(id) {
    return Array.from(document.getElementById('model-select').options).some(function (o) {
      return o.value === id && o.dataset.picture === 'true';
    });
  }

  function textFor(prompt) { return '[Picture: ' + prompt + ']'; }

  function fileName(text) {
    const words = text.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
    return (words.slice(0, 6).join('-') || 'picture') + '.png';
  }

  // Replaces the bubble's text with the picture.
  function show(bubble, reply) {
    const asked = reply.content.replace(/^\[Picture: |\]$/g, '');
    const url = '/api/v1/pictures/' + reply.picture;
    const open = document.createElement('button');
    open.type = 'button';
    open.className = 'picture-open';
    open.title = 'See it larger';
    const img = document.createElement('img');
    img.dataset.testid = 'reply-picture';
    img.width = img.height = 1024;   // keeps its place while it loads
    img.alt = asked;
    img.src = url;
    open.appendChild(img);
    open.addEventListener('click', function () { large.src = url; large.alt = asked; box.hidden = false; });
    const save = document.createElement('a');
    save.className = 'picture-save';
    save.dataset.testid = 'picture-save';
    save.href = url;
    save.download = fileName(asked);
    save.textContent = 'Save picture';
    img.addEventListener('error', function () {
      bubble.classList.remove('picture');
      open.replaceWith('This picture is no longer on this Mac.');
      save.remove();
    });
    bubble.classList.add('picture');
    bubble.replaceChildren(open, save);
  }

  return { isModel: isModel, textFor: textFor, show: show };
})();
```

### T15 — src/static/index.html (replaces)

Reply with exactly these 2 SEARCH/REPLACE blocks for src/static/index.html, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
</head>
=======
  <link rel="stylesheet" href="/static/pictures.css">
</head>
>>>>>>> REPLACE
<<<<<<< SEARCH
  <script src="/static/folder.js"></script>
=======
  <script src="/static/folder.js"></script>
  <script src="/static/pictures.js"></script>
>>>>>>> REPLACE
```

### T16 — src/static/catalog.js (replaces)

Reply with exactly these 5 SEARCH/REPLACE blocks for src/static/catalog.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
    const localModels = [];
=======
    const localModels = [];
    const pictureModels = models.filter(function (m) { return m.source === 'image'; });
>>>>>>> REPLACE
<<<<<<< SEARCH
      } else {
        localModels.push(models[i]);
=======
      } else if (models[i].source !== 'image') {
        localModels.push(models[i]);
>>>>>>> REPLACE
<<<<<<< SEARCH
    modelSelect.appendChild(localGroup);
=======
    modelSelect.appendChild(localGroup);
    if (pictureModels.length) addPictureGroup(pictureModels);
>>>>>>> REPLACE
<<<<<<< SEARCH
  }

  // A copied chat keeps talking to the model its original was using.
=======
  }

  // Models that draw. Never picked for the user: a chat starts with words.
  function addPictureGroup(models) {
    const group = document.createElement('optgroup');
    group.label = 'Pictures \u00B7 this machine';
    models.forEach(function (m) {
      const option = document.createElement('option');
      option.value = m.id;
      option.textContent = buildLabel(m);
      option.dataset.loaded = 'true';
      option.dataset.picture = 'true';
      group.appendChild(option);
    });
    modelSelect.appendChild(group);
  }

  // A copied chat keeps talking to the model its original was using.
>>>>>>> REPLACE
<<<<<<< SEARCH
    const enabled = getEnabledOptions();
=======
    const enabled = getEnabledOptions().filter(function (o) { return !o.dataset.picture; });
>>>>>>> REPLACE
```

### T17 — src/static/answers.js (replaces)

Reply with exactly these 8 SEARCH/REPLACE blocks for src/static/answers.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
  const FIELDS = ['content', 'ts', 'model', 'sources', 'steps', 'context', 'seconds'];
=======
  const FIELDS = ['content', 'ts', 'model', 'sources', 'steps', 'context', 'seconds', 'picture'];
>>>>>>> REPLACE
<<<<<<< SEARCH
    const words = window.MD.stripThink(answer.content).split(/\s+/).filter(Boolean).length;
=======
    if (answer.picture) return parts.join('');
    const words = window.MD.stripThink(answer.content).split(/\s+/).filter(Boolean).length;
>>>>>>> REPLACE
<<<<<<< SEARCH
  function readyModels() {
=======
  // A picture is asked again of picture models, words of the others.
  function readyModels(reply) {
    const pictures = reply ? !!reply.picture : window.Pictures.isModel(el('model-select').value);
>>>>>>> REPLACE
<<<<<<< SEARCH
      return o.value && o.dataset.loaded === 'true' && !o.parentElement.disabled;
=======
      return o.value && o.dataset.loaded === 'true' && !o.parentElement.disabled && !!o.dataset.picture === pictures;
>>>>>>> REPLACE
<<<<<<< SEARCH
    const known = JSON.stringify(readyModels());
=======
    const known = JSON.stringify(readyModels(reply));
>>>>>>> REPLACE
<<<<<<< SEARCH
      const now = JSON.stringify(readyModels());
=======
      const now = JSON.stringify(readyModels(reply));
>>>>>>> REPLACE
<<<<<<< SEARCH
    const models = readyModels();
=======
    const models = readyModels(reply);
>>>>>>> REPLACE
<<<<<<< SEARCH
      column.append(head, body);
=======
      if (answer.picture) window.Pictures.show(text, answer);
      column.append(head, body);
>>>>>>> REPLACE
```

### T2 — src/static/threads.js (replaces)

Reply with exactly these 1 SEARCH/REPLACE blocks for src/static/threads.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
        copySource = MD.stripThink(content);
=======
        copySource = MD.stripThink(content);
        if (msg.picture) window.Pictures.show(bubble, msg);
>>>>>>> REPLACE
```

### T1 — src/static/app.js (replaces)

Reply with exactly these 7 SEARCH/REPLACE blocks for src/static/app.js, copied exactly, in order. Change nothing else.

```
<<<<<<< SEARCH
            return;
          }
        }
=======
            return;
          }
        }
        const drawing = window.Pictures.isModel(again ? again.model.id : modelSelect.value);
        if (drawing && pending.length) {
          composerError('A picture model cannot use files. Remove them, or pick a chat model.');
          return;
        }
>>>>>>> REPLACE
<<<<<<< SEARCH
        tpsTimer = setInterval(function () {
=======
        tpsTimer = setInterval(function () {
          if (drawing) {
            if (!streamEnded) replyBubble.textContent = 'Drawing… ' + Math.round((Date.now() - streamStartMs) / 1000) + ' s';
            return;
          }
>>>>>>> REPLACE
<<<<<<< SEARCH
        replyBubble.textContent = 'thinking...';
=======
        replyBubble.textContent = drawing ? 'Drawing…' : 'thinking...';
        if (drawing) statusTps.textContent = '';
>>>>>>> REPLACE
<<<<<<< SEARCH
        const steps = currentThread.folder ? [] : undefined;
=======
        let picture;
        const steps = currentThread.folder && !drawing ? [] : undefined;
>>>>>>> REPLACE
<<<<<<< SEARCH
            } else if (eventType === 'token') {
=======
            } else if (eventType === 'picture') {
              picture = JSON.parse(dataStr).id;
              replyText = window.Pictures.textFor(message);
            } else if (eventType === 'token') {
>>>>>>> REPLACE
<<<<<<< SEARCH
              var am = { role: 'assistant', content: replyText, ts: now, model: streamModel || '', steps, context: contextUse, seconds: (Date.now() - streamStartMs) / 1000 };
=======
              var am = { role: 'assistant', content: replyText, ts: now, model: streamModel || '', steps, context: contextUse, seconds: (Date.now() - streamStartMs) / 1000, picture };
>>>>>>> REPLACE
<<<<<<< SEARCH
              Threads.addBubbleChrome(replyBubble, MD.stripThink(replyText), now, streamModel || '', doneAt);
=======
              if (picture) window.Pictures.show(replyBubble, am);
              Threads.addBubbleChrome(replyBubble, MD.stripThink(replyText), now, streamModel || '', doneAt);
>>>>>>> REPLACE
```
