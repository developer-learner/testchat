"""Snapshot persistence: M8 compatibility plus M33 revision envelopes.

M24 (AC-78/AC-82): corrupt snapshots are quarantined, never destroyed;
every save keeps the previous snapshot as <file>.bak.
"""
import fcntl
import json
import logging
import os
import shutil

import pytest

import src.services.storage as storage_mod
from src.services.storage import (
    delete_thread_snapshot,
    load_snapshot,
    save_snapshot,
    save_thread_snapshot,
    save_versioned_snapshot,
)

SAMPLE = [
    {"id": 1, "title": "First chat", "messages": [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "Hello there"},
    ], "model": "alpha-model", "locked": True},
    {"id": 2, "title": "New Chat", "messages": [], "model": "", "locked": False},
]


def _use(tmp_path, monkeypatch, name="threads.json"):
    path = tmp_path / name
    monkeypatch.setenv("TESTCHAT_DATA", str(path))
    return path


def test_roundtrip_preserves_snapshot(tmp_path, monkeypatch):
    _use(tmp_path, monkeypatch)
    save_snapshot(SAMPLE)
    assert load_snapshot() == SAMPLE


def test_missing_file_loads_empty(tmp_path, monkeypatch):
    _use(tmp_path, monkeypatch)
    assert load_snapshot() == []


def test_corrupt_file_loads_empty(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)
    path.write_text("{not valid json!!")
    assert load_snapshot() == []


def test_save_creates_parent_directory(tmp_path, monkeypatch):
    _use(tmp_path, monkeypatch, name="nested/dir/threads.json")
    save_snapshot(SAMPLE)
    assert load_snapshot() == SAMPLE


def test_save_overwrites_atomically(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)
    save_snapshot(SAMPLE)
    save_snapshot([])
    assert load_snapshot() == []
    # the stored artifact is plain JSON, one document, no temp residue.
    # M24 amendment: the deliberate .bak rotation artifact (AC-82) is the
    # ONLY residue allowed beside the data file.
    assert json.loads(path.read_text()) == {"revision": 2, "threads": []}
    residue = sorted(f for f in os.listdir(tmp_path) if f != "threads.json")
    assert residue == ["threads.json.bak"]


# AC-78 [M24 — corrupt history is quarantined, never destroyed]
def test_corrupt_snapshot_is_quarantined(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)
    garbage = "{not valid json!!"
    path.write_text(garbage)
    assert load_snapshot() == []
    # the unreadable file moved aside — bytes preserved, original gone
    assert not path.exists()
    quarantined = sorted(tmp_path.glob("threads.json.corrupt-*"))
    assert len(quarantined) == 1
    assert quarantined[0].read_text() == garbage
    # the save that used to destroy the evidence now leaves it intact
    save_snapshot(SAMPLE)
    assert quarantined[0].read_text() == garbage
    assert load_snapshot() == SAMPLE


# AC-82 [M24 — every save keeps the previous snapshot as .bak]
def test_save_rotates_previous_snapshot_to_bak(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)
    bak = tmp_path / "threads.json.bak"
    save_snapshot(SAMPLE)
    save_snapshot([])
    assert json.loads(path.read_text()) == {"revision": 2, "threads": []}
    assert json.loads(bak.read_text()) == {"revision": 1, "threads": SAMPLE}
    save_snapshot(SAMPLE)
    # rotation overwrites: .bak always holds exactly the previous snapshot
    assert json.loads(bak.read_text()) == {"revision": 2, "threads": []}


# AC-75 + AC-82 correction [v73 — failed backup means failed save]
def test_backup_rotation_failure_preserves_primary_and_is_logged(
    tmp_path, monkeypatch, caplog
):
    path = _use(tmp_path, monkeypatch)
    bak = tmp_path / "threads.json.bak"
    save_snapshot(SAMPLE)
    primary_before = path.read_bytes()

    backup_error = OSError("backup rotation denied")

    def fail_backup_copy(primary, backup):
        raise backup_error

    monkeypatch.setattr(shutil, "copy2", fail_backup_copy)
    with caplog.at_level(logging.WARNING):
        with pytest.raises(OSError) as excinfo:
            save_snapshot([])

    assert excinfo.value is backup_error
    assert path.read_bytes() == primary_before
    assert json.loads(path.read_text())["revision"] == 1
    assert not bak.exists()
    log_text = "\n".join(record.getMessage() for record in caplog.records)
    assert str(path) in log_text
    assert str(bak) in log_text
    assert "backup rotation denied" in log_text


# AC-75 correction [v73 — cleanup diagnostics cannot mask the save error]
def test_cleanup_failure_does_not_mask_original_save_error(
    tmp_path, monkeypatch, caplog
):
    path = _use(tmp_path, monkeypatch)
    primary_error = OSError("primary replace failed")
    cleanup_error = OSError("temp cleanup failed")
    cleanup_paths = []

    def fail_primary_replace(source, destination):
        raise primary_error

    def fail_temp_unlink(temp_path):
        cleanup_paths.append(os.fspath(temp_path))
        raise cleanup_error

    monkeypatch.setattr(storage_mod.os, "replace", fail_primary_replace)
    monkeypatch.setattr(storage_mod.os, "unlink", fail_temp_unlink)
    with caplog.at_level(logging.WARNING):
        with pytest.raises(OSError) as excinfo:
            save_snapshot(SAMPLE)

    assert excinfo.value is primary_error
    assert not path.exists()
    assert len(cleanup_paths) == 1
    log_text = "\n".join(record.getMessage() for record in caplog.records)
    assert cleanup_paths[0] in log_text
    assert "temp cleanup failed" in log_text


# AC-82 boundary [M24 — nothing to rotate on the very first save]
def test_first_save_creates_no_bak(tmp_path, monkeypatch):
    _use(tmp_path, monkeypatch)
    save_snapshot(SAMPLE)
    assert not (tmp_path / "threads.json.bak").exists()


def test_env_path_is_read_at_call_time(tmp_path, monkeypatch):
    a = _use(tmp_path, monkeypatch, name="a.json")
    save_snapshot(SAMPLE)
    monkeypatch.setenv("TESTCHAT_DATA", str(tmp_path / "b.json"))
    assert load_snapshot() == []          # b.json: nothing saved yet
    monkeypatch.setenv("TESTCHAT_DATA", str(a))
    assert load_snapshot() == SAMPLE      # a.json still intact


# AC-161 [v99 — a quarantine rename failure is surfaced, never reported
# healthy-empty: broken storage must read as unavailable, not as an empty
# history, or the browser treats corruption as a clean slate]
def test_quarantine_rename_failure_is_unavailable(tmp_path, monkeypatch):
    path = _use(tmp_path, monkeypatch)

    def _validator(data):
        if not isinstance(data, dict):
            raise ValueError("no envelope")
        threads = data.get("threads")
        if not isinstance(threads, list):
            raise ValueError("threads not a list")
        return all(
            isinstance(t, dict) and t.get("role") != "system" for t in threads
        )

    def _failing_rename(src, dst):
        raise OSError("simulated quarantine rename failure")

    monkeypatch.setattr(storage_mod.os, "rename", _failing_rename)

    # unreadable JSON
    path.write_text("{not valid json!!")
    with pytest.raises(storage_mod.SnapshotUnavailableError):
        storage_mod.load_versioned_snapshot()

    # validator raises
    path.write_text('{"revision": 0, "threads": "nope"}')
    with pytest.raises(storage_mod.SnapshotUnavailableError):
        storage_mod.load_versioned_snapshot(validator=_validator)

    # validator returns False
    path.write_text('{"revision": 0, "threads": [{"role": "system"}]}')
    with pytest.raises(storage_mod.SnapshotUnavailableError):
        storage_mod.load_versioned_snapshot(validator=_validator)

    # unreadable shape
    path.write_text('"just a string"')
    with pytest.raises(storage_mod.SnapshotUnavailableError):
        storage_mod.load_versioned_snapshot()

    # the corrupt primary was never silently moved — it stays put
    assert path.exists()


# AC-309..AC-311 [v153 — saves survive a power cut]
FULL_FLUSH = 51  # macOS F_FULLFSYNC; set explicitly so Linux runs the same path
WRITERS = {
    "one chat": lambda: save_thread_snapshot({**SAMPLE[0], "title": "Edited"}, 0),
    "delete": lambda: delete_thread_snapshot(2, 0),
    "whole history": lambda: save_versioned_snapshot([SAMPLE[0]], 1),
}


def _watch_disk(monkeypatch, *, full_flush_error=None):
    """Record, in order, what is flushed (with its size then) and swapped."""
    events = []
    real_fsync, real_fcntl, real_replace = os.fsync, fcntl.fcntl, os.replace

    def note(kind, fd):
        info = os.fstat(fd)
        events.append((kind, info.st_ino, info.st_size))

    def fsync(fd):
        note("flush", fd)
        real_fsync(fd)

    def control(fd, command, *args):
        if command != FULL_FLUSH:
            return real_fcntl(fd, command, *args)
        if full_flush_error is not None:
            raise full_flush_error
        note("full flush", fd)
        return 0

    def replace(source, destination):
        info = os.stat(source)
        events.append(("swap", info.st_ino, info.st_size))
        real_replace(source, destination)

    monkeypatch.setattr(fcntl, "F_FULLFSYNC", FULL_FLUSH, raising=False)
    monkeypatch.setattr(fcntl, "fcntl", control)
    monkeypatch.setattr(os, "fsync", fsync)
    monkeypatch.setattr(os, "replace", replace)
    return events


@pytest.mark.parametrize("writer", WRITERS)
def test_save_reaches_the_drive_before_the_swap(tmp_path, monkeypatch, writer):
    """AC-309: new history and backup are on the drive before either is used."""
    path = _use(tmp_path, monkeypatch)
    save_snapshot(SAMPLE)
    events = _watch_disk(monkeypatch)
    WRITERS[writer]()

    new, bak, folder = path.stat(), (tmp_path / "threads.json.bak").stat(), tmp_path.stat()
    swap = events.index(("swap", new.st_ino, new.st_size))
    before, after = events[:swap], events[swap + 1:]
    # The full flush empties the drive's own cache, so it must come last.
    assert before[-1] == ("full flush", new.st_ino, new.st_size)
    assert ("flush", bak.st_ino, bak.st_size) in before
    assert folder.st_ino in [inode for _, inode, _ in after]


def test_drive_without_full_flush_uses_the_ordinary_one(tmp_path, monkeypatch):
    """AC-311."""
    path = _use(tmp_path, monkeypatch)
    events = _watch_disk(monkeypatch, full_flush_error=OSError("not supported"))
    save_snapshot(SAMPLE)
    new = path.stat()
    assert events.index(("flush", new.st_ino, new.st_size)) < events.index(
        ("swap", new.st_ino, new.st_size)
    )
    assert load_snapshot() == SAMPLE


def test_failed_flush_fails_the_save_and_keeps_the_history(tmp_path, monkeypatch):
    """AC-310."""
    path = _use(tmp_path, monkeypatch)
    save_snapshot(SAMPLE)
    before = path.read_bytes()
    error = OSError("drive refused the flush")
    _watch_disk(monkeypatch, full_flush_error=error)

    def refuse(fd):
        raise error

    monkeypatch.setattr(os, "fsync", refuse)
    with pytest.raises(OSError) as excinfo:
        save_snapshot([])
    assert excinfo.value is error
    assert path.read_bytes() == before
    assert list(tmp_path.glob("*.tmp")) == []


def test_failed_folder_flush_is_logged_not_reported(tmp_path, monkeypatch, caplog):
    """AC-311: the new history is already in place, so the save has worked."""
    _use(tmp_path, monkeypatch)
    folder = tmp_path.stat().st_ino
    _watch_disk(monkeypatch)
    watched_fsync = os.fsync

    def refuse_folder(fd):
        if os.fstat(fd).st_ino == folder:
            raise OSError("folder flush refused")
        watched_fsync(fd)

    monkeypatch.setattr(os, "fsync", refuse_folder)
    with caplog.at_level(logging.WARNING):
        save_snapshot(SAMPLE)
    assert load_snapshot() == SAMPLE
    assert "folder flush refused" in caplog.text


def test_load_and_save_snapshot_read_file_once(tmp_path, monkeypatch):
    """AC-424: load_snapshot and save_snapshot each read the snapshot file at most once."""
    import builtins

    path = _use(tmp_path, monkeypatch)
    save_snapshot(SAMPLE)

    real_open = builtins.open
    read_opens: list[str] = []

    def counting_open(file, mode="r", *args, **kwargs):
        if isinstance(file, (str, os.PathLike)) and os.fspath(file) == str(path) and mode in ("r", "rt"):
            read_opens.append(mode)
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", counting_open)

    read_opens.clear()
    got = load_snapshot(validator=lambda data: isinstance(data, dict))
    assert got == SAMPLE
    assert len(read_opens) == 1, f"load_snapshot read snapshot {len(read_opens)} times (expected 1)"

    read_opens.clear()
    save_snapshot(SAMPLE)
    assert len(read_opens) == 1, f"save_snapshot read snapshot {len(read_opens)} times (expected 1)"
    assert json.loads(path.read_text())["revision"] == 2
