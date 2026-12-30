import fcntl
import json
import logging
import os
import shutil
import tempfile
import threading
import time

logger = logging.getLogger(__name__)

DEFAULT_PATH = "data/threads.json"

_lock = threading.Lock()


class SnapshotConflict(Exception):
    def __init__(self, current_revision: int):
        super().__init__("revision conflict")
        self.current_revision = current_revision


class SnapshotUnavailableError(Exception):
    pass


def _data_path() -> str:
    return os.environ.get("TESTCHAT_DATA", DEFAULT_PATH)


def _read_raw(path: str) -> dict | None:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, ValueError, OSError):
        return None
    return data if isinstance(data, dict) else None


def _read_any(path: str) -> object | None:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError, ValueError, OSError):
        return None


def _extract_threads(data: dict) -> list[dict]:
    threads = data.get("threads")
    if not isinstance(threads, list):
        logger.warning("Snapshot at %s has no threads list", _data_path())
        return []
    return threads


def _quarantine_corrupt(path: str, *, must_succeed: bool) -> None:
    """Move a corrupt snapshot aside to a timestamped .corrupt-* file.

    When the move fails and `must_succeed` is set, raise
    SnapshotUnavailableError rather than let the caller load an empty list
    over a primary that is still on disk.
    """
    stamp = time.strftime("%Y%m%d-%H%M%S")
    corrupt_path = f"{path}.corrupt-{stamp}"
    try:
        os.rename(path, corrupt_path)
    except OSError as rename_exc:
        logger.warning(
            "Could not quarantine corrupt snapshot: primary=%s corrupt=%s error=%s",
            path,
            corrupt_path,
            rename_exc,
        )
        if must_succeed:
            raise SnapshotUnavailableError from rename_exc


def load_versioned_snapshot(validator=None) -> tuple[list[dict], int]:
    path = _data_path()
    with _lock:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return [], 0
        except (json.JSONDecodeError, ValueError, OSError):
            # Corrupt primary — quarantine and load empty.
            _quarantine_corrupt(path, must_succeed=True)
            return [], 0
        if validator is not None:
            try:
                result = validator(data)
            except Exception:
                logger.warning("Snapshot validation failed")
                result = False
            if result is False:
                _quarantine_corrupt(path, must_succeed=True)
                return [], 0
        if isinstance(data, list):
            # Legacy raw list — treat as revision 0.
            return data, 0
        if isinstance(data, dict):
            if "revision" in data:
                revision = data["revision"]
                if not isinstance(revision, int) or revision < 0:
                    logger.warning("Snapshot at %s has invalid revision", path)
                    revision = 0
                return _extract_threads(data), revision
            # Legacy raw list (no revision key) — treat as revision 0.
            return _extract_threads(data), 0
        # Unreadable shape — quarantine and load empty.
        _quarantine_corrupt(path, must_succeed=True)
        return [], 0


def load_snapshot(validator=None) -> list[dict]:
    path = _data_path()
    with _lock:
        try:
            with open(path, "r", encoding="utf-8") as f:
                raw = f.read()
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            _quarantine_corrupt(path, must_succeed=False)
            return []
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            _quarantine_corrupt(path, must_succeed=False)
            return []
        if validator is not None:
            try:
                result = validator(data)
            except ValueError:
                result = False
            if result is False:
                _quarantine_corrupt(path, must_succeed=False)
                return []
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return _extract_threads(data)
        _quarantine_corrupt(path, must_succeed=False)
        return []


def _read_threads_for_write(path: str) -> tuple[list[dict], int]:
    if not os.path.exists(path):
        return [], 0
    data = _read_any(path)
    if isinstance(data, list):
        return list(data), 0
    if isinstance(data, dict) and isinstance(data.get("threads"), list):
        rev = data.get("revision")
        if isinstance(rev, int) and rev >= 0:
            return list(data["threads"]), rev
        return list(data["threads"]), 0
    raise SnapshotUnavailableError()


def _flush_to_disk(fd: int, *, drive: bool = False) -> None:
    """Push a file's written bytes to the drive.

    Plain fsync reaches the drive. On macOS that is only the drive's volatile
    cache; with `drive=True`, F_FULLFSYNC then commits the drive's whole cache,
    which is what survives a power cut. It covers every file already fsynced,
    so one full flush per save is enough. Falls back to fsync where
    F_FULLFSYNC is missing (Linux) or refused by the filesystem.
    """
    full_fsync = getattr(fcntl, "F_FULLFSYNC", None) if drive else None
    if full_fsync is not None:
        try:
            fcntl.fcntl(fd, full_fsync)
            return
        except OSError:
            pass
    os.fsync(fd)


def _flush_path_to_disk(path: str) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        _flush_to_disk(fd)
    finally:
        os.close(fd)


def _flush_dir_to_disk(directory: str) -> None:
    """Make a rename inside `directory` durable. The new contents are already
    on disk, so a failure here is logged rather than reported as a failed save."""
    try:
        _flush_path_to_disk(directory or ".")
    except OSError as exc:
        logger.warning("Could not flush directory: dir=%s error=%s", directory, exc)


def _thread_revision(thread: dict) -> int:
    rev = thread.get("revision")
    if isinstance(rev, int) and rev >= 0:
        return rev
    return 0


def _write_threads_locked(path: str, threads: list[dict], revision: int) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    payload = {"revision": revision, "threads": threads}
    fd, tmp_path = tempfile.mkstemp(dir=parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            bak_path = f"{path}.bak"
            if os.path.exists(path):
                try:
                    shutil.copy2(path, bak_path)
                    _flush_path_to_disk(bak_path)
                except OSError as exc:
                    logger.warning(
                        "Could not back up snapshot: primary=%s backup=%s error=%s",
                        path,
                        bak_path,
                        exc,
                    )
                    raise
            # One drive-level flush, last: it commits the new snapshot and the
            # backup fsynced above before the rename can expose either.
            _flush_to_disk(f.fileno(), drive=True)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError as cleanup_exc:
            logger.warning(
                "temp cleanup failed: temp=%s error=%s",
                tmp_path,
                cleanup_exc,
            )
        raise
    _flush_dir_to_disk(parent)


def _save_versioned_snapshot_locked(threads: list[dict], expected_revision: int) -> int:
    path = _data_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    data = _read_raw(path)
    current_revision = 0
    if data is not None:
        rev = data.get("revision")
        if isinstance(rev, int) and rev >= 0:
            current_revision = rev
    if current_revision != expected_revision:
        raise SnapshotConflict(current_revision)
    new_revision = current_revision + 1
    _write_threads_locked(path, threads, new_revision)
    return new_revision


def save_thread_snapshot(thread: dict, expected_revision: int) -> int:
    with _lock:
        path = _data_path()
        threads, envelope = _read_threads_for_write(path)
        index = None
        for i, t in enumerate(threads):
            if t.get("id") == thread["id"]:
                index = i
                break
        current = _thread_revision(threads[index]) if index is not None else 0
        if current != expected_revision:
            raise SnapshotConflict(current)
        stored = {**thread, "revision": current + 1}
        if index is not None:
            threads[index] = stored
        else:
            threads.append(stored)
        _write_threads_locked(path, threads, envelope + 1)
        return current + 1


def delete_thread_snapshot(thread_id: int, expected_revision: int) -> bool:
    with _lock:
        path = _data_path()
        threads, envelope = _read_threads_for_write(path)
        index = None
        for i, t in enumerate(threads):
            if t.get("id") == thread_id:
                index = i
                break
        if index is None:
            return False
        current = _thread_revision(threads[index])
        if current != expected_revision:
            raise SnapshotConflict(current)
        del threads[index]
        _write_threads_locked(path, threads, envelope + 1)
        return True


def save_versioned_snapshot(threads: list[dict], expected_revision: int) -> int:
    with _lock:
        return _save_versioned_snapshot_locked(threads, expected_revision)


def save_snapshot(threads: list[dict]) -> None:
    with _lock:
        path = _data_path()
        data = _read_any(path)
        current = 0
        if isinstance(data, dict):
            rev = data.get("revision")
            if isinstance(rev, int) and rev >= 0:
                current = rev
        _write_threads_locked(path, threads, current + 1)


def quarantine_files() -> list[str]:
    parent, name = os.path.split(_data_path())
    try:
        return sorted(
            f for f in os.listdir(parent or ".") if f.startswith(name + ".corrupt-")
        )
    except OSError:
        return []  # no data directory yet means nothing is quarantined
