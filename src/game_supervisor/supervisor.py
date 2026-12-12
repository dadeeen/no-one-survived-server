from __future__ import annotations

import signal
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor

from .control import ControlServer
from .game import (
    GameAdapter,
    GameProcess,
    PlayerSample,
    PreparationError,
    SleepReason,
    UpdateError,
)
from .idle import IdleTracker
from .maintenance import DataLock
from .operations import OperationCancelled
from .settings import SettingsError
from .state import StateStore, game_fields
from .wake import WakeEvent, WakeListener


class Supervisor:
    def __init__(self, game: GameAdapter) -> None:
        self.game = game
        self.settings = settings = game.settings
        self.state = StateStore(settings.state_file, game.session_defaults)
        self.shutdown_event = threading.Event()
        self.wake_event = threading.Event()
        self.sleep_event = threading.Event()
        self.control = ControlServer(settings.control_socket, self.dispatch_control)
        self.server: GameProcess | None = None
        self.prepared = False
        self.data_lock = DataLock(settings.maintenance_lock)
        self._source_lock = threading.Lock()
        self._source: GameProcess | None = None
        # Commands also arrive from signal handlers on the monitor thread.
        self._sleep_lock = threading.RLock()
        self._sleep_cancel: threading.Event | None = None
        self._sleep_committed = False
        self._auto_sleep_suspended = False
        self.last_stop_monotonic = 0.0
        self.crash_restarts = 0
        self._start_in_progress = False
        self._waiting_for_wake = False

    def _request_wake(self) -> dict[str, object]:
        current = self.state.snapshot().get("state")
        with self._sleep_lock:
            if self._sleep_cancel is not None:
                self._sleep_cancel.set()
                return {"ok": True, "message": "sleep cancelled"}
            if (
                not self._sleep_committed
                and not self._waiting_for_wake
                and (
                    self._start_in_progress
                    or current in {"STARTING", "RUNNING", "IDLE"}
                )
            ):
                return {
                    "ok": True,
                    "message": "server already active",
                    "state": current,
                }
            self.wake_event.set()
        return {"ok": True, "message": "wake requested"}

    def _request_sleep(self) -> dict[str, object]:
        status = self.state.snapshot()
        current = status.get("state")
        with self._sleep_lock:
            if self._sleep_cancel is not None:
                return {"ok": True, "message": "sleep already pending"}
            if (
                self._sleep_committed
                or self._waiting_for_wake
                or status.get("recovery_required")
                or current == "STOPPING"
                or (current == "SLEEPING" and not self._start_in_progress)
            ):
                return {
                    "ok": True,
                    "message": "server already sleeping",
                    "state": current,
                }
            self.sleep_event.set()
        return {"ok": True, "message": "sleep requested"}

    def dispatch_control(self, command: str) -> dict[str, object]:
        if command == "status":
            return {"ok": True, **self.state.snapshot()}
        if command == "wake":
            return self._request_wake()
        if command == "sleep":
            return self._request_sleep()
        return {"ok": False, "error": f"unknown command: {command}"}

    def install_signal_handlers(self) -> None:
        def shutdown(signum: int, _frame: object) -> None:
            print(f"[supervisor] Received signal {signum}; shutting down", flush=True)
            self.shutdown_event.set()
            if self._sleep_cancel is not None:
                self._sleep_cancel.set()
            self.wake_event.set()
            self.sleep_event.set()

        def wake(_signum: int, _frame: object) -> None:
            response = self._request_wake()
            print(f"[supervisor] SIGUSR1 {response['message']}", flush=True)

        def sleep(_signum: int, _frame: object) -> None:
            response = self._request_sleep()
            print(f"[supervisor] SIGUSR2 {response['message']}", flush=True)

        signal.signal(signal.SIGTERM, shutdown)
        signal.signal(signal.SIGINT, shutdown)
        signal.signal(signal.SIGUSR1, wake)
        signal.signal(signal.SIGUSR2, sleep)

    @property
    def _preparation_cancel(self) -> threading.Event:
        # A shutdown signal sets both events. A manual sleep cancels work only
        # when it is being done for a pending start.
        return self.sleep_event if self._start_in_progress else self.shutdown_event

    def perform_update(self, required: bool = False) -> bool:
        self.state.set_state("UPDATING", last_error=None)
        try:
            self.game.update(self.state.touch, self._preparation_cancel)
            print("[update] Server files are ready", flush=True)
            return True
        except UpdateError as exc:
            print(f"[update] ERROR: {exc}", flush=True)
            self.state.update(last_error=str(exc))
            if required or not self.settings.start_on_update_failure:
                raise
            print(
                "[update] Continuing with existing files because START_ON_UPDATE_FAILURE=true",
                flush=True,
            )
            return False

    def prepare(self, update: bool = False) -> None:
        with self.data_lock.hold(self._preparation_cancel, self.state.touch):
            self.state.set_state("PREPARING", last_error=None)
            needs_install = self.game.needs_install()
            if update or needs_install or self._update_needs_repair():
                self.perform_update(required=needs_install)
            details = self.game.prepare(self.state.touch, self._preparation_cancel)
            self.game.configure()
            self.state.update(**game_fields(details))
            self.prepared = True

    def prepare_initial(
        self, update: bool, context: str = "Initial preparation"
    ) -> bool:
        attempt = 0
        while not self.shutdown_event.is_set():
            try:
                self.prepare(update=update)
                return True
            except (
                PreparationError,
                OSError,
                subprocess.SubprocessError,
            ) as exc:
                attempt += 1
                delay = self.settings.update_retry_delay_seconds
                print(
                    f"[supervisor] {context} failed: {exc}; "
                    f"retrying in {delay}s (attempt {attempt})",
                    file=sys.stderr,
                    flush=True,
                )
                self.state.set_state(
                    "ERROR",
                    last_error=str(exc),
                    pid=None,
                    startup_retry_attempt=attempt,
                    retry_in_seconds=delay,
                )
                if self._preparation_cancel.wait(delay):
                    return False
        return False

    def _publish(self, source: GameProcess, fields: Mapping[str, object]) -> None:
        # A late reader from a previous launch must not update this session.
        with self._source_lock:
            if source is self._source:
                self.state.update(**game_fields(fields))

    def _set_source(self, source: GameProcess | None) -> None:
        with self._source_lock:
            self._source = source

    def _cancel_start_if_sleep_requested(self) -> bool:
        if not self.sleep_event.is_set() and not self.shutdown_event.is_set():
            return False
        self.sleep_event.clear()
        self.state.set_state(
            "SLEEPING",
            players=0,
            pid=None,
            ready=False,
            wake_source=None,
        )
        print("[supervisor] Start cancelled by sleep request", flush=True)
        return True

    def start_server(self, wake_source: str | None = None) -> bool:
        if self.server is not None:
            raise RuntimeError("Previous game process has not been cleaned up")
        self._start_in_progress = True
        try:
            self.wake_event.clear()
            if self._cancel_start_if_sleep_requested():
                return False
            if not self.prepared:
                # prepare() checks for a missing installation under its own
                # lock. Release that lock between retries so restores can run.
                if not self.prepare_initial(update=False, context="Wake preparation"):
                    self._cancel_start_if_sleep_requested()
                    return False
            with self.data_lock.hold(self.sleep_event, self.state.touch):
                if self._cancel_start_if_sleep_requested():
                    return False
                return self._start_server(wake_source)
        except OperationCancelled:
            if self._cancel_start_if_sleep_requested():
                return False
            raise
        except UpdateError as exc:
            self._start_in_progress = False
            delay = self.settings.update_retry_delay_seconds
            print(
                f"[update] Wake cancelled after update failure: {exc}; "
                f"returning to sleep for at least {delay}s",
                file=sys.stderr,
                flush=True,
            )
            self.state.set_state(
                "ERROR",
                last_error=str(exc),
                pid=None,
                retry_in_seconds=delay,
            )
            self.shutdown_event.wait(delay)
            return False
        finally:
            self._start_in_progress = False

    def _start_server(self, wake_source: str | None = None) -> bool:
        if self.settings.update_on_wake or self._update_needs_repair():
            self.perform_update(required=False)
        self.game.configure()
        if self._cancel_start_if_sleep_requested():
            return False
        self.wake_event.clear()
        self._auto_sleep_suspended = False
        self.state.set_state(
            "STARTING",
            players=None,
            wake_armed=False,
            sleep_blocked=False,
            auto_sleep_suspended=False,
            ready=False,
            wake_source=wake_source,
            last_error=None,
        )
        server = self.game.create_process(self._publish)
        if self._cancel_start_if_sleep_requested():
            server.close()
            return False
        # Retain ownership before spawning: start or status publication may fail
        # after a child exists. Only a completed stop may release this reference.
        self.data_lock.try_acquire()
        self.server = server
        try:
            self._set_source(server)
            pid = server.start()
            self.state.update(pid=pid)
            print(f"[supervisor] Server started with PID {pid}", flush=True)
        except BaseException as exc:
            try:
                self.stop_server("failed start", preserve_state=True)
            except Exception as cleanup_exc:
                exc.add_note(f"Failed-start cleanup failed: {cleanup_exc}")
                # These errors would otherwise let the wake loop resume with a
                # potentially live child still holding the data lock.
                if isinstance(exc, (UpdateError, OperationCancelled)):
                    raise RuntimeError("Game launch cleanup failed") from exc
            raise
        return True

    def stop_server(self, reason: str, *, preserve_state: bool = False) -> None:
        server = self.server
        if server is None:
            return
        try:
            if not preserve_state:
                self.state.set_state("STOPPING", stop_reason=reason)
            print(f"[supervisor] Stopping server: {reason}", flush=True)
        finally:
            # Status/logging failures must not prevent cleanup. If stop fails,
            # keep both the server reference and its lock for a later attempt.
            self._set_source(None)
            return_code = server.stop()
            self.data_lock.release()
            if self.server is server:
                self.server = None
            server.close()
            self.last_stop_monotonic = time.monotonic()
            self.state.update(
                pid=None,
                players=0,
                **game_fields(self.game.stopped_status),
                ready=False,
                last_exit_code=return_code,
                stop_reason=reason,
            )
        print(f"[supervisor] Server stopped with exit code {return_code}", flush=True)

    def _confirm_sleep(self, server: GameProcess) -> SleepReason | None:
        cancel = threading.Event()
        with self._sleep_lock:
            if self.shutdown_event.is_set():
                return None
            self._sleep_cancel = cancel
            # A manual request may have arrived during the final idle query.
            # Consume it before asking the game to save, even if the save fails.
            reason: SleepReason = "idle"
            if self.sleep_event.is_set():
                self.sleep_event.clear()
                reason = "manual"

        # Saving can take time. Control requests must remain usable throughout.
        allowed = False
        try:
            allowed = server.confirm_sleep(reason, self.state.touch, cancel)
        except Exception as exc:
            # An uncertain save must never be retried automatically.
            self._auto_sleep_suspended = True
            self.state.update(auto_sleep_suspended=True)
            print(
                f"[sleep] Game could not confirm sleep ({type(exc).__name__})",
                file=sys.stderr,
                flush=True,
            )
        finally:
            with self._sleep_lock:
                # After this transition a wake queues a restart instead of
                # acknowledging a cancellation that can no longer take effect.
                self._sleep_committed = allowed is True
                self._sleep_cancel = None
                if self.shutdown_event.is_set() or cancel.is_set():
                    self._sleep_committed = False
        return reason if self._sleep_committed else None

    def _sample(self, server: GameProcess) -> PlayerSample:
        try:
            sample = server.observe_players()
        except Exception as exc:
            print(
                f"[monitor] Player observation failed ({type(exc).__name__})",
                file=sys.stderr,
                flush=True,
            )
            return PlayerSample(None)
        if not isinstance(sample, PlayerSample):
            return PlayerSample(None)
        if sample.players is not None and (
            type(sample.players) is not int or sample.players < 0
        ):
            return PlayerSample(None)
        return sample

    def monitor_server(self) -> str:
        server = self.server
        if server is None:
            raise RuntimeError("monitor_server called without a server process")
        started = time.monotonic()
        next_query = started
        idle = IdleTracker(self.settings, started)
        ready_deadline = started + self.settings.server_ready_timeout_seconds

        while not self.shutdown_event.is_set():
            self.state.touch()
            return_code = server.poll()
            if return_code is not None:
                self._set_source(None)
                server.stop()
                self.data_lock.release()
                server.close()
                self.server = None
                self.state.update(
                    pid=None,
                    ready=False,
                    last_exit_code=return_code,
                    **game_fields(self.game.stopped_status),
                )
                if self.sleep_event.is_set() and not self.shutdown_event.is_set():
                    self.sleep_event.clear()
                    self.last_stop_monotonic = time.monotonic()
                    self.state.set_state(
                        "SLEEPING", players=0, stop_reason="manual sleep request"
                    )
                    return "sleep"
                return "crash"

            now = time.monotonic()
            if (
                self.crash_restarts
                and self.settings.crash_restart_reset_seconds > 0
                and now - started >= self.settings.crash_restart_reset_seconds
            ):
                self.crash_restarts = 0
                self.state.update(crash_restarts=0)
            ready = server.ready.is_set()
            if ready or now >= ready_deadline:
                if self.state.snapshot().get("state") != "IDLE":
                    self.state.set_state(
                        "RUNNING", ready=ready, readiness_timeout=not ready
                    )
                else:
                    self.state.update(ready=ready, readiness_timeout=not ready)

            due = False
            if now >= next_query and not self.sleep_event.is_set():
                next_query = now + self.settings.idle_check_interval_seconds
                sample = self._sample(server)
                due = idle.observe(sample, time.monotonic())
                self.state.update(**game_fields(sample.details))
                if sample.players is None:
                    if self.state.snapshot()["state"] == "IDLE":
                        self.state.set_state("RUNNING", players=None)
                    else:
                        self.state.update(players=None)
                elif not sample.estimated:
                    if sample.players > 0:
                        self.state.set_state(
                            "RUNNING",
                            players=sample.players,
                            ready=True,
                            sleep_blocked=False,
                        )
                    else:
                        self.state.set_state("IDLE", players=0, ready=ready)
            if self.sleep_event.is_set() or (due and not self._auto_sleep_suspended):
                reason = self._confirm_sleep(server)
                if reason is not None:
                    self.stop_server(
                        "manual sleep request" if reason == "manual" else "idle timeout"
                    )
                    return "sleep"
                idle.reset()
                self.state.set_state("RUNNING", players=None, sleep_blocked=True)
                next_query = (
                    time.monotonic() + self.settings.idle_check_interval_seconds
                )
            time.sleep(1)

        self.stop_server("container shutdown")
        return "shutdown"

    def wait_for_wake(self) -> str:
        with self._sleep_lock:
            self._waiting_for_wake = True
            self._sleep_committed = False
        try:
            return self._wait_for_wake()
        finally:
            self._waiting_for_wake = False

    def _wait_for_wake(self) -> str:
        self.sleep_event.clear()
        if self.settings.wake_arm_delay_seconds > 0 and self.last_stop_monotonic:
            deadline = self.last_stop_monotonic + self.settings.wake_arm_delay_seconds
            while not self.shutdown_event.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                self.state.set_state(
                    "SLEEPING", wake_armed=False, arm_in_seconds=round(remaining, 1)
                )
                if self.wake_event.wait(min(0.25, remaining)):
                    if self.shutdown_event.is_set():
                        return "shutdown"
                    self.wake_event.clear()
                    print("[wake] Manual wake requested during arm delay", flush=True)
                    return "manual"
        if self.shutdown_event.is_set():
            return "shutdown"
        if self.wake_event.is_set():
            self.wake_event.clear()
            print("[wake] Manual wake requested", flush=True)
            return "manual"

        ports = list(self.game.wake_ports)
        print(
            f"[wake] Sleeping; listening on UDP ports {ports or 'none (manual wake only)'}",
            flush=True,
        )
        extra_networks = ",".join(self.settings.wake_allowed_networks) or "none"
        print(
            f"[wake] Source policy={self.settings.wake_source_policy}; "
            f"additional networks={extra_networks}",
            flush=True,
        )
        listener = WakeListener(
            self.settings.wake_bind_address,
            ports,
            self.settings.wake_source_policy,
            self.settings.wake_allowed_networks,
            self.settings.wake_packet_count,
            self.settings.wake_packet_window_seconds,
            self.settings.wake_ignore_empty_packets,
        )

        try:
            listener.open()
            self.state.set_state(
                "SLEEPING",
                wake_armed=bool(ports),
                arm_in_seconds=0,
                wake_ports=ports,
                players=0,
                pid=None,
            )
            while not self.shutdown_event.is_set():
                self.state.touch()
                event = None
                if self.game.update_due():
                    with self.data_lock.try_hold() as acquired:
                        if acquired:
                            event = self._periodic_update(listener)
                    self.state.set_state(
                        "SLEEPING",
                        wake_armed=bool(ports) and event is None,
                        wake_ports=ports,
                    )
                if event is None:
                    event = listener.wait(self.wake_event, timeout=5.0)
                if self.shutdown_event.is_set():
                    return "shutdown"
                if self.wake_event.is_set():
                    self.wake_event.clear()
                    print("[wake] Manual wake requested", flush=True)
                    return "manual"
                if event:
                    source = f"{event.source_ip}:{event.source_port} -> UDP/{event.local_port}"
                    print(
                        f"[wake] Accepted wake packet from {source} "
                        f"({event.packet_size} bytes)",
                        flush=True,
                    )
                    self.state.update(wake_source=source)
                    return source
            return "shutdown"
        finally:
            listener.close()
            self.state.update(wake_armed=False)

    def _periodic_update(self, listener: WakeListener) -> WakeEvent | None:
        # Reading the backlog only after a long update would count packets
        # minutes apart as if they arrived in the same short wake window.
        finished = threading.Event()

        def listen() -> WakeEvent | None:
            while not finished.is_set() and not self.wake_event.is_set():
                event = listener.wait(self.wake_event, timeout=0.25)
                if event is not None:
                    return event
            return None

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = None
            if listener.ports and listener.packet_count > 1:
                pending = pool.submit(listen)
            try:
                self.perform_update(required=False)
            except UpdateError as exc:
                print(
                    f"[update] Periodic update failed: {exc}; remaining asleep",
                    file=sys.stderr,
                    flush=True,
                )
            else:
                self.game.configure()
            finally:
                finished.set()
            return pending.result() if pending is not None else None

    def _update_needs_repair(self) -> bool:
        return self.game.needs_repair() and not self.settings.start_on_update_failure

    def _wait_for_crash_recovery(self, message: str) -> bool:
        with self._sleep_lock:
            self._waiting_for_wake = True
            self.wake_event.clear()
            self.sleep_event.clear()
        self.state.set_state(
            "ERROR",
            last_error=message,
            crash_restarts=self.crash_restarts,
            recovery_required=True,
            wake_armed=False,
            pid=None,
        )
        # Keep the supervisor and control socket alive: Docker's restart policy
        # must not silently reset the crash budget.
        while not self.shutdown_event.is_set():
            self.state.touch()
            if self.wake_event.wait(1.0):
                if self.shutdown_event.is_set():
                    return False
                self.wake_event.clear()
                self.crash_restarts = 0
                self.state.update(crash_restarts=0, recovery_required=False)
                self._waiting_for_wake = False
                return True
        return False

    def run(self) -> int:
        self.install_signal_handlers()
        try:
            self.control.start()
            update = (
                self.settings.update_on_container_start or self.game.needs_install()
            )
            if self.settings.prepare_on_container_start or update:
                if not self.prepare_initial(update):
                    self.state.set_state("STOPPED", pid=None, players=0, ready=False)
                    return 0
            start_now = self.settings.start_server_on_container_start
            wake_source: str | None = "container start" if start_now else None

            while not self.shutdown_event.is_set():
                if not start_now:
                    wake_source = self.wait_for_wake()
                    if wake_source == "shutdown":
                        break
                if not self.start_server(wake_source):
                    start_now = False
                    continue
                result = self.monitor_server()
                if result == "shutdown":
                    break
                if result == "crash":
                    self.crash_restarts += 1
                    message = (
                        "server exited unexpectedly "
                        f"(restart {self.crash_restarts}/"
                        f"{self.settings.max_crash_restarts})"
                    )
                    print(f"[supervisor] {message}", flush=True)
                    if (
                        not self.settings.restart_on_crash
                        or self.crash_restarts > self.settings.max_crash_restarts
                    ):
                        if not self._wait_for_crash_recovery(message):
                            break
                        start_now = True
                        wake_source = "manual crash recovery"
                        continue
                    self.shutdown_event.wait(self.settings.crash_restart_delay_seconds)
                    start_now = True
                    wake_source = "crash restart"
                    continue
                self.crash_restarts = 0
                start_now = False
            self.state.set_state("STOPPED", pid=None, players=0, ready=False)
            return 0
        except OperationCancelled:
            self.state.set_state("STOPPED", pid=None, players=0, ready=False)
            return 0
        except (
            SettingsError,
            PreparationError,
            OSError,
            subprocess.SubprocessError,
        ) as exc:
            print(f"[supervisor] FATAL: {exc}", file=sys.stderr, flush=True)
            traceback.print_exc()
            self.state.set_state("ERROR", last_error=str(exc), pid=None)
            return 1
        except Exception as exc:
            print(f"[supervisor] UNEXPECTED FATAL: {exc}", file=sys.stderr, flush=True)
            traceback.print_exc()
            self.state.set_state("ERROR", last_error=f"unexpected: {exc}", pid=None)
            return 1
        finally:
            if self.server is not None:
                preserve_state = self.state.snapshot().get("state") == "ERROR"
                try:
                    self.stop_server("supervisor exit", preserve_state=preserve_state)
                except Exception as exc:
                    print(
                        f"[supervisor] Cleanup failed: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    if preserve_state:
                        self.state.update(cleanup_error=str(exc), pid=None)
                    else:
                        self.state.set_state(
                            "ERROR", last_error=f"cleanup failed: {exc}", pid=None
                        )
            self.control.stop()
