"""The record of every file a model wrote: one JSON line for each."""

import json
import os
from datetime import datetime
from pathlib import Path


def log_path() -> Path:
    history = Path(os.environ.get("TESTCHAT_DATA", "data/threads.json"))
    return history.with_name("written-files.jsonl")


def add(file: Path, model: str, chat: int | None, question: str) -> None:
    entry = {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "model": model,
        "chat": chat,
        "question": question[:200],
        "file": str(file),
    }
    log_path().parent.mkdir(parents=True, exist_ok=True)
    with open(log_path(), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")