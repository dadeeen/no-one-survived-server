from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable


class ProcessCleanupError(RuntimeError):
    """An installer may still own the data directory. No retry is safe."""


def terminate_process_group(process: subprocess.Popen[str]) -> None:
    try:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            process.wait(timeout=10)
            return
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        # The launcher may have exited before children in its process group.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=10)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProcessCleanupError(
            f"Could not confirm termination of process group {process.pid}"
        ) from exc


class OperationCancelled(RuntimeError):
    """A shutdown interrupted a preparation operation."""


def check_cancelled(cancel: threading.Event | None) -> None:
    if cancel is not None and cancel.is_set():
        raise OperationCancelled("Preparation cancelled by shutdown")


def wait_process(
    process: subprocess.Popen[str],
    timeout: float,
    heartbeat: Callable[[], None] | None,
    cancel: threading.Event | None,
) -> int:
    deadline = time.monotonic() + timeout
    while True:
        check_cancelled(cancel)
        if heartbeat:
            heartbeat()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(process.args, timeout)
        try:
            return process.wait(timeout=min(1.0, remaining))
        except subprocess.TimeoutExpired:
            continue
