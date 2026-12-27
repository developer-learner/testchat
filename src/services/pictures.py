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