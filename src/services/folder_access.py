"""Which folders may be connected, and which names inside stay blocked."""

import os
from pathlib import Path

CLUTTER = {"node_modules", "__pycache__", "venv", "site-packages"}
SECRET_STEMS = {
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "password", "passwords", "secret", "secrets", "credentials",
}
SECRET_ENDINGS = (".env", ".pem", ".key", ".p12", ".pfx", ".kdbx", ".keychain-db")


def blocked(name: str) -> bool:
    """Hidden, clutter, or likely to hold passwords or keys."""
    low = name.lower()
    return (
        low.startswith(".")
        or low in CLUTTER
        or low.endswith(SECRET_ENDINGS)
        or low.split(".")[0] in SECRET_STEMS
    )


def open_folder(text: str) -> Path:
    """Return the real folder for a path the user chose, or raise ValueError."""
    path = Path(text.strip()).expanduser()
    if not path.is_absolute() or not path.is_dir():
        raise ValueError(f"Folder not found: {text.strip()}")
    root = path.resolve()
    if Path.home().resolve().is_relative_to(root):
        raise ValueError("That covers your whole home folder. Choose a folder inside it.")
    if any(part.startswith(".") for part in root.parts):
        raise ValueError("Hidden folders cannot be connected.")
    try:
        os.listdir(root)
    except OSError as exc:
        raise ValueError(
            "macOS is not letting Testchat read this folder. Allow it in System "
            "Settings > Privacy & Security > Files and Folders."
        ) from exc
    return root