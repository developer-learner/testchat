"""Answer a question by letting the model look things up in a folder."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path

from src.services import folder_tools
from src.services.folder_write import Saver

MAX_ROUNDS = 25
MAX_CHARS = 150_000  # of file text per question; keeps the prompt inside the model's window


def folder_reply(
    stream: Callable[[list[dict]], Iterator[tuple[str, ...]]],
    root: Path,
    can_see: bool,
    saver: Saver | None = None,
) -> Iterator[tuple[str, ...]]:
    """`stream(followup)` makes one model call; followup is the lookups so far."""
    followup: list[dict] = []
    used = 0
    for _ in range(MAX_ROUNDS):
        calls: list[dict] = []
        said = ""
        for item in stream(followup):
            if item[0] == "tool_calls":
                calls = json.loads(item[1])
                continue
            if item[0] == "token":
                said += item[1]
            yield item
        if not calls:
            return
        followup.append({"role": "assistant", "content": said, "tool_calls": calls})
        images: list[tuple[str, str]] = []
        for call in calls:
            wanted = call["function"]
            try:
                args = json.loads(wanted["arguments"] or "{}")
            except ValueError:
                args = None
            if used >= MAX_CHARS and wanted["name"] != "save_file":
                text = "Reading limit reached. Answer from what you have already read."
            elif not isinstance(args, dict):
                wanted["arguments"] = "{}"
                text = "The arguments were not valid JSON. Try again."
            else:
                found = folder_tools.run(root, wanted["name"], args, can_see, saver)
                yield ("step", found.step)
                text = found.text
                images += found.images
            used += len(text)
            followup.append({"role": "tool", "tool_call_id": call["id"], "content": text})
        if images:
            parts: list[dict] = []
            for label, url in images:
                parts.append({"type": "text", "text": f"[Image: {label}]"})
                parts.append({"type": "image_url", "image_url": {"url": url}})
            followup.append({"role": "user", "content": parts})
    yield ("error", "This question needed too many files. Ask something narrower.")