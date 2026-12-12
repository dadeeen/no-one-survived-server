from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HEARTBEAT_WRITE_INTERVAL_SECONDS = 5.0
SUPERVISOR_FIELDS = frozenset(
    "self ok state state_since heartbeat pid players ready last_error wake_source "
    "wake_armed wake_ports arm_in_seconds sleep_blocked auto_sleep_suspended "
    "last_exit_code stop_reason readiness_timeout crash_restarts recovery_required "
    "retry_in_seconds startup_retry_attempt cleanup_error".split()
)


def game_fields(fields: Mapping[str, object]) -> dict[str, object]:
    """Keep optional game diagnostics separate from the supervisor's own status."""
    result: dict[str, object] = {}
    for key, value in fields.items():
        if not isinstance(key, str) or key in SUPERVISOR_FIELDS:
            print("[status] Ignoring a reserved game status key", file=sys.stderr)
            continue
        try:
            # Copy mutable values too. A later adapter change must not make
            # future status writes (including an ERROR report) impossible.
            result[key] = json.loads(json.dumps(value, allow_nan=False))
        except (TypeError, ValueError, RecursionError):
            print("[status] Ignoring a non-JSON game status value", file=sys.stderr)
    return result


class StateStore:
    def __init__(
        self, path: Path, session_defaults: Mapping[str, object] | None = None
    ) -> None:
        self.path = path
        self._session_defaults = game_fields(session_defaults or {})
        self._lock = threading.RLock()
        now = time.time()
        self._data: dict[str, Any] = {
            "state": "INITIALIZING",
            "state_since": now,
            "heartbeat": now,
            "pid": None,
            "players": None,
            "ready": False,
            "last_error": None,
            "wake_source": None,
            **self._session_defaults,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._write_locked()

    def _write_locked(self) -> None:
        descriptor, temporary_name = tempfile.mkstemp(
            dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp"
        )
        temporary = Path(temporary_name)
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                descriptor = -1
                handle.write(json.dumps(self._data, indent=2, sort_keys=True) + "\n")
                handle.flush()
            os.replace(temporary, self.path)
        except BaseException:
            if descriptor >= 0:
                os.close(descriptor)
            temporary.unlink(missing_ok=True)
            raise

    def set_state(self, state: str, **values: Any) -> None:
        with self._lock:
            now = time.time()
            changed = False
            if self._data.get("state") != state:
                self._data["state"] = state
                self._data["state_since"] = now
                changed = True
            if state == "STARTING":
                values = {**self._session_defaults, **values}
            if state != "ERROR":
                for key in ("retry_in_seconds", "startup_retry_attempt"):
                    if key in self._data:
                        self._data.pop(key)
                        changed = True
            for key, value in values.items():
                if key not in self._data or self._data[key] != value:
                    self._data[key] = value
                    changed = True
            heartbeat_age = now - float(self._data.get("heartbeat", 0))
            if (
                changed
                or heartbeat_age < 0
                or heartbeat_age >= HEARTBEAT_WRITE_INTERVAL_SECONDS
            ):
                self._data["heartbeat"] = now
                self._write_locked()

    def update(self, **values: Any) -> None:
        with self._lock:
            now = time.time()
            changed = False
            for key, value in values.items():
                if key not in self._data or self._data[key] != value:
                    self._data[key] = value
                    changed = True
            heartbeat_age = now - float(self._data.get("heartbeat", 0))
            if (
                changed
                or heartbeat_age < 0
                or heartbeat_age >= HEARTBEAT_WRITE_INTERVAL_SECONDS
            ):
                self._data["heartbeat"] = now
                self._write_locked()

    def touch(self, minimum_interval: float = HEARTBEAT_WRITE_INTERVAL_SECONDS) -> None:
        with self._lock:
            now = time.time()
            if 0 <= now - float(self._data.get("heartbeat", 0)) < minimum_interval:
                return
            self._data["heartbeat"] = now
            self._write_locked()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return dict(self._data)
