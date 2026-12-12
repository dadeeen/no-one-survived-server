"""Run a native game, the real supervisor and UDP listener on one local port."""

from __future__ import annotations

import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from queue import Queue
from unittest.mock import Mock, patch

from game_supervisor.game import (
    GameAdapter,
    Heartbeat,
    PlayerSample,
    Publish,
    SleepReason,
)
from game_supervisor.maintenance import DataLock
from game_supervisor.settings import SupervisorSettings
from game_supervisor.supervisor import Supervisor
from game_supervisor.wake import WakeListener

FIXTURE = Path(__file__).parent / "fixtures" / "linux_server.py"


def request(port: int, command: bytes) -> bytes:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
        client.bind(("127.0.0.1", 0))
        client.settimeout(2)
        client.connect(("127.0.0.1", port))
        client.send(command)
        return client.recv(128)


class NativeProcess:
    def __init__(self, port: int) -> None:
        self.port = port
        self.ready = threading.Event()
        self.child: subprocess.Popen[bytes] | None = None

    def start(self) -> int:
        self.child = subprocess.Popen(
            [sys.executable, "-I", str(FIXTURE), str(self.port)],
            stdout=subprocess.PIPE,
        )
        output = self.child.stdout
        assert output is not None
        if not select.select([output], [], [], 5)[0] or output.readline() != b"ready\n":
            raise RuntimeError("Native game did not acquire the UDP port")
        self.ready.set()
        return self.child.pid

    def poll(self) -> int | None:
        return self.child.poll() if self.child else None

    def stop(self) -> int | None:
        if self.child is None:
            return None
        self.child.terminate()
        try:
            return self.child.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.child.kill()
            return self.child.wait(timeout=3)

    def close(self) -> None:
        if self.child and self.child.stdout:
            self.child.stdout.close()

    def observe_players(self) -> PlayerSample:
        count = int(request(self.port, b"players"))
        occupied = request(self.port, b"list") != b"empty"
        return PlayerSample(max(count, int(occupied)))

    def confirm_sleep(
        self, reason: SleepReason, heartbeat: Heartbeat, cancel: threading.Event
    ) -> bool:
        if self.observe_players().players != 0 or cancel.is_set():
            return False
        if request(self.port, b"save") != b"saved":
            return False
        heartbeat()
        return not cancel.is_set() and self.observe_players().players == 0


@dataclass(frozen=True, slots=True)
class NativeGame(GameAdapter):
    port: int

    @property
    def wake_ports(self) -> tuple[int, ...]:
        return (self.port,)

    def create_process(self, publish: Publish) -> NativeProcess:
        return NativeProcess(self.port)


class NativeGameTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.settings = SupervisorSettings(
            state_file=root / "state.json",
            control_socket=root / "control.sock",
            maintenance_lock=root / "maintenance.lock",
            wake_arm_delay_seconds=0,
            idle_check_interval_seconds=1,
            idle_timeout_seconds=1,
            idle_min_successful_queries=2,
            min_uptime_seconds=0,
            restart_on_crash=False,
        )

    def test_wake_during_save_cancels_sleep_even_if_adapter_returns_true(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        server = Mock()
        observed = []

        def saving(reason, heartbeat, cancel):
            heartbeat()
            response = supervisor.dispatch_control("wake")
            observed.append((reason, response["message"], cancel.is_set()))
            return True

        server.confirm_sleep.side_effect = saving
        self.assertIsNone(supervisor._confirm_sleep(server))
        self.assertEqual(observed, [("idle", "sleep cancelled", True)])
        self.assertFalse(supervisor.state.snapshot().get("auto_sleep_suspended"))
        self.assertFalse(supervisor.wake_event.is_set())
        self.assertFalse(supervisor.sleep_event.is_set())

    def test_sleep_in_flight_when_save_begins_is_not_replayed(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        supervisor.state.set_state("IDLE")
        server = Mock()
        reading = threading.Event()
        saving = threading.Event()
        snapshot = supervisor.state.snapshot

        def delayed_status():
            reading.set()
            saving.wait(3)
            return snapshot()

        def lose_reply(reason, heartbeat, cancel):
            saving.set()
            command.result(timeout=3)
            raise TimeoutError("save response lost")

        server.confirm_sleep.side_effect = lose_reply
        with (
            ThreadPoolExecutor(max_workers=1) as pool,
            patch.object(supervisor.state, "snapshot", side_effect=delayed_status),
        ):
            command = pool.submit(supervisor.dispatch_control, "sleep")
            self.assertTrue(reading.wait(3))
            self.assertIsNone(supervisor._confirm_sleep(server))
            response = command.result(timeout=3)
        self.assertEqual(response["message"], "sleep already pending")
        self.assertFalse(supervisor.sleep_event.is_set())
        self.assertTrue(snapshot()["auto_sleep_suspended"])

    def test_wake_after_confirmation_restarts_the_game(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        supervisor.state.set_state("IDLE")
        server = Mock()
        server.confirm_sleep.return_value = True
        self.assertEqual(supervisor._confirm_sleep(server), "idle")
        response = supervisor.dispatch_control("wake")
        self.assertEqual(response["message"], "wake requested")
        self.assertTrue(supervisor.wake_event.is_set())

    def test_cancel_during_process_creation_never_spawns_a_child(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        server = Mock()

        def create(publish):
            supervisor.dispatch_control("sleep")
            return server

        with patch.object(NativeGame, "create_process", side_effect=create):
            self.assertFalse(supervisor.start_server())
        server.start.assert_not_called()
        server.close.assert_called_once()
        self.assertIsNone(supervisor.server)
        other = DataLock(self.settings.maintenance_lock)
        self.addCleanup(other.release)
        self.assertTrue(other.try_acquire())

    def test_sleep_from_before_a_crash_cannot_block_recovery(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        supervisor.state.set_state("RUNNING")
        previous = supervisor.state.snapshot()

        def issue_commands(timeout):
            with patch.object(supervisor.state, "snapshot", return_value=previous):
                supervisor.dispatch_control("sleep")
                supervisor.dispatch_control("wake")
            self.assertTrue(supervisor.wake_event.is_set())
            return True

        with patch.object(supervisor.wake_event, "wait", side_effect=issue_commands):
            self.assertTrue(supervisor._wait_for_crash_recovery("test"))
        self.assertFalse(supervisor.sleep_event.is_set())

    def test_invalid_game_diagnostics_cannot_corrupt_status_or_stop(self) -> None:
        class BadStatusGame(NativeGame):
            session_defaults = {"state": "IDLE", "pid": 42}
            stopped_status = {"players": 22, "last_map": "world"}

        supervisor = Supervisor(BadStatusGame(self.settings, 12345))
        server = Mock()
        server.stop.return_value = 0
        supervisor.server = server
        supervisor._set_source(server)
        details = {"names": ["one"]}
        supervisor._publish(
            server, {"players": 1, "world_path": Path("world"), "info": details}
        )
        details["names"].append(Path("invalid"))
        status = supervisor.state.snapshot()
        self.assertEqual(status["state"], "INITIALIZING")
        self.assertIsNone(status["pid"])
        self.assertIsNone(status["players"])
        self.assertNotIn("world_path", status)
        self.assertEqual(status["info"], {"names": ["one"]})
        supervisor.stop_server("test")
        supervisor.state.set_state("ERROR", last_error="test")
        status = supervisor.state.snapshot()
        self.assertEqual(status["players"], 0)
        self.assertEqual(status["last_map"], "world")
        self.assertEqual(status["state"], "ERROR")

    def test_empty_game_with_zero_length_is_still_stopped(self) -> None:
        class EmptyGame(NativeProcess):
            def __len__(self):
                return 0

        supervisor = Supervisor(NativeGame(self.settings, 12345))
        server = EmptyGame(12345)
        supervisor.server = server
        self.assertTrue(supervisor.data_lock.try_acquire())
        self.addCleanup(supervisor.data_lock.release)
        with patch.object(server, "stop", return_value=0) as stop:
            supervisor.stop_server("idle timeout")
        stop.assert_called_once()
        self.assertIsNone(supervisor.server)
        other = DataLock(self.settings.maintenance_lock)
        self.addCleanup(other.release)
        self.assertTrue(other.try_acquire())

    def test_sleep_during_final_idle_query_requests_only_one_save(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        server = Mock()
        server.ready.is_set.return_value = True
        server.poll.return_value = None
        server.stop.return_value = 0
        supervisor.server = server
        now = 0

        def observe():
            if now == 1:
                supervisor.dispatch_control("sleep")
            return PlayerSample(0)

        def tick(seconds: int) -> None:
            nonlocal now
            now += seconds
            if now >= 4:
                supervisor.shutdown_event.set()

        server.observe_players.side_effect = observe
        server.confirm_sleep.side_effect = TimeoutError("save response lost")
        with (
            patch("game_supervisor.supervisor.time.monotonic", side_effect=lambda: now),
            patch("game_supervisor.supervisor.time.sleep", side_effect=tick),
        ):
            self.assertEqual(supervisor.monitor_server(), "shutdown")
        server.confirm_sleep.assert_called_once()
        self.assertEqual(server.confirm_sleep.call_args.args[0], "manual")
        self.assertTrue(supervisor.state.snapshot()["auto_sleep_suspended"])
        self.assertFalse(supervisor.sleep_event.is_set())

    def test_response_lost_after_save_never_repeats_automatic_save(self) -> None:
        supervisor = Supervisor(NativeGame(self.settings, 12345))
        server = Mock()
        server.ready = threading.Event()
        server.ready.set()
        server.poll.return_value = None
        server.stop.return_value = 0
        server.observe_players.return_value = PlayerSample(0)
        server.confirm_sleep.side_effect = TimeoutError("lost response")
        supervisor.server = server
        now = 0

        def tick(seconds: int) -> None:
            nonlocal now
            now += seconds
            if now == 6:
                self.assertTrue(supervisor.state.snapshot()["auto_sleep_suspended"])
                server.stop.assert_not_called()
                supervisor.shutdown_event.set()

        with (
            patch("game_supervisor.supervisor.time.monotonic", side_effect=lambda: now),
            patch("game_supervisor.supervisor.time.sleep", side_effect=tick),
        ):
            self.assertEqual(supervisor.monitor_server(), "shutdown")
        server.confirm_sleep.assert_called_once()
        server.stop.assert_called_once()

    def test_periodic_update_preserves_the_udp_packet_window(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        supervisor = Supervisor(NativeGame(self.settings, port))
        listener = WakeListener(
            "127.0.0.1", [port], packet_count=2, packet_window_seconds=1
        )
        listener.open()
        self.addCleanup(listener.close)
        recorded = Queue()
        original_record = listener._record_packet

        def record(source, now):
            accepted = original_record(source, now)
            recorded.put(accepted)
            return accepted

        def update(**kwargs):
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.bind(("127.0.0.1", 0))
                client.connect(("127.0.0.1", port))
                client.send(b"old")
                self.assertFalse(recorded.get(timeout=3))
                time.sleep(1.1)
                client.send(b"first")
                self.assertFalse(recorded.get(timeout=3))
                client.send(b"second")
                self.assertTrue(recorded.get(timeout=3))
            return True

        with (
            patch.object(listener, "_record_packet", side_effect=record),
            patch.object(supervisor, "perform_update", side_effect=update),
        ):
            event = supervisor._periodic_update(listener)
        self.assertIsNotNone(event)
        self.assertEqual(event.local_port, port)

    def test_core_loads_without_any_game_or_optional_runtime(self) -> None:
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import sys, game_supervisor.supervisor\n"
                "for name in ('nos_server', 'game_supervisor.wine', "
                "'game_supervisor.wine_process', 'game_supervisor.steamcmd', "
                "'game_supervisor.a2s'):\n"
                "    if name in sys.modules: raise RuntimeError(name)",
            ],
            check=True,
            timeout=10,
        )

    def test_wake_save_recheck_and_reuse_one_udp_port(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        supervisor = Supervisor(NativeGame(self.settings, port))
        other = DataLock(self.settings.maintenance_lock)
        self.addCleanup(other.release)
        result = []
        thread = threading.Thread(target=lambda: result.append(supervisor.run()))

        def wait_for(**fields: object) -> dict[str, object]:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                status = supervisor.state.snapshot()
                if all(status.get(key) == value for key, value in fields.items()):
                    return status
                if not thread.is_alive() or status["state"] == "ERROR":
                    break
                time.sleep(0.02)
            self.fail(f"Expected {fields}, got {supervisor.state.snapshot()}")

        def udp_wake() -> dict[str, object]:
            wait_for(state="SLEEPING", wake_armed=True, wake_ports=[port])
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.bind(("127.0.0.1", 0))
                client.sendto(b"join", ("127.0.0.1", port))
            return wait_for(state="RUNNING", players=1, ready=True, wake_armed=False)

        # Python only installs process-wide signal handlers on the main thread.
        with patch.object(supervisor, "install_signal_handlers"):
            thread.start()
            try:
                first = udp_wake()
                self.assertIn(f"UDP/{port}", str(first["wake_source"]))
                self.assertNotIn("a2s_ok", first)
                self.assertNotIn("wine_version", first)
                self.assertFalse(other.try_acquire())

                self.assertEqual(request(port, b"return-on-save"), b"ok")
                wait_for(state="RUNNING", sleep_blocked=True)
                self.assertEqual(request(port, b"saves"), b"1")
                self.assertEqual(request(port, b"players"), b"1")
                self.assertFalse(other.try_acquire())

                self.assertEqual(request(port, b"leave"), b"ok")
                wait_for(state="SLEEPING", wake_armed=True, stop_reason="idle timeout")
                self.assertTrue(other.try_acquire())
                other.release()

                second = udp_wake()
                self.assertNotEqual(first["pid"], second["pid"])
                supervisor.dispatch_control("sleep")
                wait_for(state="RUNNING", sleep_blocked=True)
                self.assertEqual(request(port, b"saves"), b"0")
                self.assertEqual(request(port, b"leave"), b"ok")
                supervisor.dispatch_control("sleep")
                wait_for(state="SLEEPING", stop_reason="manual sleep request")
            finally:
                supervisor.shutdown_event.set()
                supervisor.wake_event.set()
                thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result, [0])
        self.assertEqual(supervisor.state.snapshot()["state"], "STOPPED")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", port))
