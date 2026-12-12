"""Optional SteamCMD installation and retry handling for a single dedicated app."""

from __future__ import annotations

import math
import os
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .game import UpdateError
from .operations import (
    check_cancelled,
    terminate_process_group as _terminate_process_group,
    wait_process,
)


MISSING_CONFIGURATION_RETRY_DELAY_SECONDS = 30


@dataclass(frozen=True, slots=True, kw_only=True)
class SteamInstallation:
    app_id: int
    platform: Literal["windows", "linux"]
    steamcmd_dir: Path
    server_dir: Path
    state_dir: Path
    executable: Path
    steamcmd_timeout_seconds: int = 3600
    validate_on_update: bool = False
    update_interval_seconds: int = 0
    update_retry_delay_seconds: int = 900

    @property
    def update_stamp(self) -> Path:
        return self.state_dir / "last-update"

    @property
    def update_attempt_stamp(self) -> Path:
        return self.state_dir / "last-update-attempt"

    @property
    def incomplete_update_file(self) -> Path:
        return self.state_dir / "update-incomplete"


def _write_timestamp(path: Path, timestamp: float | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    value = time.time() if timestamp is None else timestamp
    path.write_text(f"{value:.6f}\n", encoding="ascii")


def _read_timestamp(path: Path) -> float | None:
    try:
        value = float(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _steamcmd_command(
    settings: SteamInstallation, *, refresh_metadata: bool
) -> list[str]:
    steamcmd = settings.steamcmd_dir / "steamcmd.sh"
    command = [
        str(steamcmd),
        "+@sSteamCmdForcePlatformType",
        settings.platform,
        "+force_install_dir",
        str(settings.server_dir),
        "+login",
        "anonymous",
    ]
    if refresh_metadata:
        command.extend(["+app_info_update", "1"])
    command.extend(["+app_update", str(settings.app_id)])
    if settings.validate_on_update:
        command.append("validate")
    command.append("+quit")
    return command


def _run_steamcmd(
    settings: SteamInstallation,
    heartbeat: Callable[[], None] | None,
    *,
    refresh_metadata: bool,
    cancel: threading.Event | None = None,
) -> tuple[int, bool]:
    check_cancelled(cancel)
    command = _steamcmd_command(settings, refresh_metadata=refresh_metadata)
    if refresh_metadata:
        print(
            f"[update] Refreshing Steam metadata and retrying app {settings.app_id}",
            flush=True,
        )
    else:
        print(f"[update] Running SteamCMD for app {settings.app_id}", flush=True)
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=os.environ.copy(),
        start_new_session=True,
    )
    reader: threading.Thread | None = None
    try:
        if process.stdout is None:
            raise UpdateError("SteamCMD output pipe was not created")
        stdout = process.stdout
        marker = f"Failed to install app '{settings.app_id}' (Missing configuration)"
        missing_configuration = threading.Event()

        def stream_output() -> None:
            for line in stdout:
                print(f"[steamcmd] {line}", end="", flush=True)
                if marker in line:
                    missing_configuration.set()

        reader = threading.Thread(
            target=stream_output, name="steamcmd-output", daemon=True
        )
        reader.start()
        # Run heartbeats in the waiting thread so callback failures take the
        # same cleanup path as a timeout or cancellation, even with noisy output.
        return_code = wait_process(
            process, settings.steamcmd_timeout_seconds, heartbeat, cancel
        )
    except BaseException as exc:
        _terminate_process_group(process)
        if isinstance(exc, subprocess.TimeoutExpired):
            raise UpdateError(
                f"SteamCMD timed out after {settings.steamcmd_timeout_seconds} seconds"
            ) from exc
        raise
    finally:
        if reader is not None and reader.ident is not None:
            reader.join(timeout=5)
        if process.stdout is not None and (reader is None or not reader.is_alive()):
            process.stdout.close()
    return return_code, missing_configuration.is_set()


def _update_server(
    settings: SteamInstallation,
    heartbeat: Callable[[], None] | None = None,
    cancel: threading.Event | None = None,
    *,
    after_install: Callable[[], None] | None = None,
) -> None:
    check_cancelled(cancel)
    steamcmd = settings.steamcmd_dir / "steamcmd.sh"
    if not steamcmd.exists():
        raise UpdateError(f"SteamCMD not found at {steamcmd}")
    settings.server_dir.mkdir(parents=True, exist_ok=True)
    _write_timestamp(settings.update_attempt_stamp)
    settings.incomplete_update_file.touch()
    return_code, missing_configuration = _run_steamcmd(
        settings,
        heartbeat,
        refresh_metadata=False,
        cancel=cancel,
    )
    if after_install:
        after_install()
    if missing_configuration and not settings.executable.exists():
        print(
            "[update] Steam app configuration is not available yet; "
            f"retrying once in {MISSING_CONFIGURATION_RETRY_DELAY_SECONDS}s",
            flush=True,
        )
        if cancel is None:
            time.sleep(MISSING_CONFIGURATION_RETRY_DELAY_SECONDS)
        elif cancel.wait(MISSING_CONFIGURATION_RETRY_DELAY_SECONDS):
            check_cancelled(cancel)
        return_code, _ = _run_steamcmd(
            settings,
            heartbeat,
            refresh_metadata=True,
            cancel=cancel,
        )
        if after_install:
            after_install()
    if return_code != 0 or not settings.executable.exists():
        raise UpdateError(
            f"SteamCMD failed (exit {return_code}); expected executable missing: {settings.executable}"
        )
    _write_timestamp(settings.update_stamp)
    settings.incomplete_update_file.unlink(missing_ok=True)


def update_server(
    settings: SteamInstallation,
    heartbeat: Callable[[], None] | None = None,
    cancel: threading.Event | None = None,
    *,
    after_install: Callable[[], None] | None = None,
) -> None:
    try:
        _update_server(settings, heartbeat, cancel, after_install=after_install)
    except UpdateError:
        _write_timestamp(settings.update_attempt_stamp)
        raise
    except (OSError, subprocess.SubprocessError) as exc:
        _write_timestamp(settings.update_attempt_stamp)
        raise UpdateError(f"SteamCMD operation failed: {exc}") from exc


def update_due(settings: SteamInstallation, now: float | None = None) -> bool:
    if settings.update_interval_seconds <= 0:
        return False
    current = time.time() if now is None else now
    last_success = _read_timestamp(settings.update_stamp)
    last_attempt = _read_timestamp(settings.update_attempt_stamp)
    if last_success is not None and last_success > current:
        last_success = None
    if last_attempt is not None and last_attempt > current:
        last_attempt = None

    if (
        last_success is not None
        and current - last_success < settings.update_interval_seconds
    ):
        return False
    if (
        last_attempt is not None
        and (last_success is None or last_attempt > last_success)
        and current - last_attempt < settings.update_retry_delay_seconds
    ):
        return False
    return True
