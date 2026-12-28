"""Choose and check the folder a conversation can read."""

import base64
import json
import subprocess
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from src.services import folder_access, folder_files

router = APIRouter(prefix="/api/v1/folders")

# AppleScript's own dialogs take files or folders, never both.
_PICKER = """
ObjC.import('AppKit');
$.NSApplication.sharedApplication.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
const panel = $.NSOpenPanel.openPanel;
panel.canChooseFiles = true;
panel.canChooseDirectories = true;
panel.allowsMultipleSelection = true;
panel.prompt = 'Add';
panel.message = 'Add files to your message, or a folder this chat can read';
$.NSApp.activateIgnoringOtherApps(true);
JSON.stringify(panel.runModal == 1 ? ObjC.deepUnwrap(panel.URLs.valueForKey('path')) : []);
"""
MAX_FILES = 10
MAX_FILE_BYTES = 25 * 1024 * 1024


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


def _ask_mac() -> list[Path]:
    """Open the picker and return what was chosen; empty when cancelled."""
    if sys.platform != "darwin":
        raise HTTPException(status_code=501, detail="Only available on a Mac.")
    try:
        done = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e", _PICKER], capture_output=True, text=True, timeout=300
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(status_code=501, detail="The Mac file window did not open.") from exc
    return [Path(p) for p in json.loads(done.stdout.strip() or "[]")]


@router.post("/pick")
def pick_files_or_folder() -> dict:
    """One dialog for the + button: files to attach, or a folder to connect."""
    paths = _ask_mac()
    folders = [p for p in paths if p.is_dir()]
    files = [p for p in paths if not p.is_dir()]
    if len(folders) > 1:
        raise HTTPException(status_code=422, detail="Choose one folder. A chat can read one at a time.")
    if len(files) > MAX_FILES:
        raise HTTPException(
            status_code=422,
            detail=f"Maximum {MAX_FILES} attachments per message. To use more, choose their folder.",
        )
    folder = check_folder(FolderPath(path=str(folders[0]))) if folders else None
    if folder and not folder["files"]:
        raise HTTPException(status_code=422, detail="No readable files in that folder.")
    try:
        for p in files:
            if p.stat().st_size > MAX_FILE_BYTES:
                raise HTTPException(status_code=422, detail=f"{p.name} exceeds the 25 MiB limit")
        chosen = [{"name": p.name, "data": base64.b64encode(p.read_bytes()).decode()} for p in files]
    except OSError as exc:
        raise HTTPException(status_code=422, detail="macOS would not let Testchat read that file.") from exc
    return {"folder": folder, "files": chosen}