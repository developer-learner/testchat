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
    "qwen-image-2.1-turbo": PictureModel(
        "Qwen-Image-2.1 Turbo",
        "mflux-generate-qwen-2.1",
        ("--model", "qwen-image-2.1-turbo", "--steps", "8"),
        26,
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