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