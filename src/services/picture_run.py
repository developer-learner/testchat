"""Runs one drawing command, and ends it when it is no longer wanted."""

import os
import subprocess
import time
from collections.abc import Callable

TIME_LIMIT = 900.0


def run(command: list[str], stopped: Callable[[], bool]) -> bool:
    """True when the command finished without a fault."""
    # The models are on this Mac already: never go online for them.
    env = {**os.environ, "HF_HUB_OFFLINE": "1"}
    process = subprocess.Popen(
        command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    end = time.monotonic() + TIME_LIMIT
    try:
        while not stopped() and time.monotonic() < end:
            try:
                return process.wait(timeout=0.2) == 0
            except subprocess.TimeoutExpired:
                continue
        return False
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()