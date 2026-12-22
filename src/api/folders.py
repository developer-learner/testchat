"""Choose and check the folder a conversation can read."""

import subprocess
import sys

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.services import folder_access, folder_files

router = APIRouter(prefix="/api/v1/folders")

_DIALOG = 'POSIX path of (choose folder with prompt "Choose a folder Testchat can read")'


class FolderPath(BaseModel):
    path: str


@router.post("/check")
def check_folder(body: FolderPath) -> dict:
    try:
        root = folder_access.open_folder(body.path)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    names, more = folder_files.list_files(root)
    return {"path": str(root), "name": root.name, "files": len(names), "more": more}


@router.post("/choose")
def choose_folder() -> dict:
    """Open the Mac's own folder dialog; path is null when it is cancelled."""
    if sys.platform != "darwin":
        raise HTTPException(status_code=501, detail="Type the folder path instead.")
    try:
        done = subprocess.run(
            ["osascript", "-e", "activate", "-e", _DIALOG],
            capture_output=True, text=True, timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(status_code=501, detail="Type the folder path instead.") from exc
    return {"path": done.stdout.strip() or None}