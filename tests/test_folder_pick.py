"""What the + button's Mac window hands to the app (AC-291, AC-294).

Surface gate (INV-4): src.main:app only. A stand-in `osascript` on PATH prints
the choice in the shape the real window returned on 2026-12-22: a JSON list of
absolute paths, empty when cancelled.
"""
import base64
import json
import sys

import pytest
from fastapi.testclient import TestClient

from src.main import app

CLIENT = TestClient(app)


@pytest.fixture
def pick(tmp_path, monkeypatch):
    """pick(*names) chooses those files or folders under tmp_path."""
    tools = tmp_path / "tools"
    tools.mkdir()
    script = tools / "osascript"
    script.write_text(f'#!/bin/sh\n/bin/cat "{tools}/answer.json"\n')
    script.chmod(0o755)
    monkeypatch.setenv("PATH", str(tools))
    monkeypatch.setattr(sys, "platform", "darwin")
    (tmp_path / "house").mkdir()
    (tmp_path / "house" / "lease.txt").write_text("Rent 1840")
    (tmp_path / "café note.md").write_text("Sky-92 é")

    def choose(*names: str):
        (tools / "answer.json").write_text(json.dumps([str(tmp_path / n) for n in names]))
        return CLIENT.post("/api/v1/folders/pick")

    return choose


def test_files_and_a_folder_come_back_together(pick, tmp_path):
    """AC-291."""
    got = pick("café note.md", "house").json()
    assert got["folder"]["path"] == str((tmp_path / "house").resolve())
    assert [f["name"] for f in got["files"]] == ["café note.md"]
    assert base64.b64decode(got["files"][0]["data"]).decode() == "Sky-92 é"


def test_cancelling_returns_nothing(pick):
    """AC-291."""
    got = pick()
    assert got.status_code == 200
    assert got.json() == {"folder": None, "files": []}


def test_choices_that_cannot_be_used_say_why(pick, tmp_path):
    """AC-294."""
    (tmp_path / "empty").mkdir()
    (tmp_path / "big.txt").write_bytes(b"x" * (25 * 1024 * 1024 + 1))
    many = [f"n{i}.txt" for i in range(11)]
    for name in many:
        (tmp_path / name).write_text("n")
    for names, reason in (
        (("house", "empty"), "one folder"),
        (("empty",), "No readable files"),
        (("big.txt",), "25 MiB"),
        (many, "Maximum 10"),
    ):
        refused = pick(*names)
        assert refused.status_code == 422, names
        assert reason in refused.json()["detail"]


def test_other_systems_are_told_it_is_unavailable(pick, monkeypatch):
    """AC-292."""
    monkeypatch.setattr(sys, "platform", "linux")
    assert pick("house").status_code == 501
