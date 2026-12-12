from __future__ import annotations

import os
import signal
import socket
import tempfile
import time
import unittest
from typing import Any
from unittest.mock import patch

from game_supervisor.a2s import A2SError, ServerInfo
from nos_server.server_process import ServerProcess
from nos_server.settings import Settings
from nos_server.steamcmd import UpdateError
from nos_server.supervisor import Supervisor


class FakeState:
    def __init__(self) -> None:
        self.states: list[str] = []
        self.values: dict[str, Any] = {}

    def set_state(self, state: str, **values: Any) -> None:
        self.states.append(state)
        self.values.update(values)

    def update(self, **values: Any) -> None:
        self.values.update(values)

    def touch(self, minimum_interval: float = 5.0) -> None:
        del minimum_interval

    def snapshot(self) -> dict[str, Any]:
        return {
            "state": self.states[-1] if self.states else "INITIALIZING",
            **self.values,
        }


class SupervisorTests(unittest.TestCase):
    def test_signals_use_same_idempotency_as_control_commands(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {"DATA_DIR": directory, "RUNTIME_DIR": f"{directory}/runtime"},
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            state = FakeState()
            supervisor.state = state  # type: ignore[assignment]
            with patch("game_supervisor.supervisor.signal.signal") as register:
                supervisor.install_signal_handlers()
            handlers = {call.args[0]: call.args[1] for call in register.call_args_list}

            state.set_state("RUNNING")
            handlers[signal.SIGUSR1](signal.SIGUSR1, None)
            self.assertFalse(supervisor.wake_event.is_set())

            state.set_state("SLEEPING")
            handlers[signal.SIGUSR2](signal.SIGUSR2, None)
            self.assertFalse(supervisor.sleep_event.is_set())

    def test_manual_wake_is_not_lost_during_arm_delay(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "WAKE_ARM_DELAY_SECONDS": "30",
                    "WAKE_ON_GAME_PORT": "false",
                    "WAKE_ON_QUERY_PORT": "false",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            supervisor.last_stop_monotonic = time.monotonic()
            supervisor.wake_event.set()
            started = time.monotonic()
            result = supervisor.wait_for_wake()
        self.assertEqual(result, "manual")
        self.assertLess(time.monotonic() - started, 1.0)

    def test_wake_command_does_not_queue_while_server_is_active(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {"DATA_DIR": directory, "RUNTIME_DIR": f"{directory}/runtime"},
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            state = FakeState()
            state.set_state("RUNNING")
            supervisor.state = state  # type: ignore[assignment]
            response = supervisor.dispatch_control("wake")
        self.assertTrue(response["ok"])
        self.assertEqual(response["message"], "server already active")
        self.assertFalse(supervisor.wake_event.is_set())

    def test_wake_during_wake_update_is_not_queued_for_later(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "UPDATE_ON_WAKE": "true",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            supervisor.prepared = True
            responses: list[dict[str, object]] = []

            def update(*_args: object, **_kwargs: object) -> bool:
                supervisor.state.set_state("UPDATING")
                responses.append(supervisor.dispatch_control("wake"))
                return True

            with (
                patch.object(supervisor, "perform_update", side_effect=update),
                patch("nos_server.game.ensure_saved_link"),
                patch("nos_server.game.apply_configuration"),
                patch("nos_server.game.ServerProcess") as server_process,
            ):
                server_process.return_value.start.return_value = 123
                started = supervisor.start_server("manual")

        self.assertTrue(started)
        self.assertEqual(responses[0]["message"], "server already active")
        self.assertFalse(supervisor.wake_event.is_set())

    def test_manual_sleep_is_consumed_before_immediate_wake(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "WAKE_ARM_DELAY_SECONDS": "30",
                    "WAKE_ON_GAME_PORT": "false",
                    "WAKE_ON_QUERY_PORT": "false",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            supervisor.server = ServerProcess(Settings.from_env())
            supervisor.server.ready.set()
            supervisor.sleep_event.set()
            self.assertEqual(supervisor.monitor_server(), "sleep")
            self.assertFalse(supervisor.sleep_event.is_set())

            supervisor.wake_event.set()
            self.assertEqual(supervisor.wait_for_wake(), "manual")
            self.assertFalse(supervisor.sleep_event.is_set())

    def test_initial_update_failure_retries_without_exiting(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "UPDATE_RETRY_DELAY_SECONDS": "5",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            with (
                patch.object(
                    supervisor,
                    "prepare",
                    side_effect=[UpdateError("Steam unavailable"), None],
                ) as prepare,
                patch.object(
                    supervisor.shutdown_event, "wait", return_value=False
                ) as wait,
            ):
                result = supervisor.prepare_initial(update=True)
        self.assertTrue(result)
        self.assertEqual(prepare.call_count, 2)
        wait.assert_called_once_with(5)

    def test_wake_time_update_failure_returns_to_sleep(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "UPDATE_ON_WAKE": "true",
                    "UPDATE_RETRY_DELAY_SECONDS": "5",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            supervisor.prepared = True
            with (
                patch.object(
                    supervisor,
                    "perform_update",
                    side_effect=UpdateError("Steam unavailable"),
                ),
                patch.object(
                    supervisor.shutdown_event, "wait", return_value=False
                ) as wait,
            ):
                result = supervisor.start_server("test wake")
            snapshot = supervisor.state.snapshot()
        self.assertFalse(result)
        self.assertIsNone(supervisor.server)
        self.assertEqual(snapshot["state"], "ERROR")
        wait.assert_called_once_with(5)

    def test_wake_during_failed_wake_update_backoff_is_preserved(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "UPDATE_ON_WAKE": "true",
                    "UPDATE_RETRY_DELAY_SECONDS": "5",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            supervisor.prepared = True

            def request_wake_during_backoff(_seconds: float) -> bool:
                response = supervisor.dispatch_control("wake")
                self.assertEqual(response["message"], "wake requested")
                return False

            with (
                patch.object(
                    supervisor,
                    "perform_update",
                    side_effect=UpdateError("Steam unavailable"),
                ),
                patch.object(
                    supervisor.shutdown_event,
                    "wait",
                    side_effect=request_wake_during_backoff,
                ),
            ):
                result = supervisor.start_server("test wake")

        self.assertFalse(result)
        self.assertTrue(supervisor.wake_event.is_set())

    def test_periodic_update_failure_keeps_sleeping(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "WAKE_ON_GAME_PORT": "false",
                    "WAKE_ON_QUERY_PORT": "false",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())

            def stop_after_wait(*_args: object, **_kwargs: object) -> None:
                supervisor.shutdown_event.set()

            with (
                patch("nos_server.game.update_due", return_value=True),
                patch.object(
                    supervisor,
                    "perform_update",
                    side_effect=UpdateError("Steam unavailable"),
                ),
                patch(
                    "game_supervisor.supervisor.WakeListener.wait",
                    side_effect=stop_after_wait,
                ),
            ):
                result = supervisor.wait_for_wake()
            snapshot = supervisor.state.snapshot()
        self.assertEqual(result, "shutdown")
        self.assertEqual(snapshot["state"], "SLEEPING")

    def test_periodic_update_keeps_wake_socket_bound(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            query_port = probe.getsockname()[1]
        game_port = query_port + 1 if query_port < 65535 else query_port - 1
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "GAME_PORT": str(game_port),
                    "QUERY_PORT": str(query_port),
                    "WAKE_BIND_ADDRESS": "127.0.0.1",
                    "WAKE_ON_GAME_PORT": "false",
                    "WAKE_ON_QUERY_PORT": "true",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            socket_was_bound = False

            def update(*_args: object, **_kwargs: object) -> bool:
                nonlocal socket_was_bound
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as competing:
                    try:
                        competing.bind(("127.0.0.1", query_port))
                    except OSError:
                        socket_was_bound = True
                return True

            def stop_after_wait(*_args: object, **_kwargs: object) -> None:
                supervisor.shutdown_event.set()

            with (
                patch("nos_server.game.update_due", return_value=True),
                patch.object(supervisor, "perform_update", side_effect=update),
                patch("nos_server.game.ensure_saved_link"),
                patch("nos_server.game.apply_configuration"),
                patch(
                    "game_supervisor.supervisor.WakeListener.wait",
                    side_effect=stop_after_wait,
                ),
            ):
                result = supervisor.wait_for_wake()

        self.assertEqual(result, "shutdown")
        self.assertTrue(socket_was_bound)

    def test_control_start_failure_is_reported_as_error(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "PREPARE_ON_CONTAINER_START": "false",
                    "UPDATE_ON_CONTAINER_START": "false",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            with (
                patch.object(supervisor, "install_signal_handlers"),
                patch.object(
                    supervisor.control,
                    "start",
                    side_effect=OSError("control socket unavailable"),
                ),
            ):
                result = supervisor.run()
            snapshot = supervisor.state.snapshot()
        self.assertEqual(result, 1)
        self.assertEqual(snapshot["state"], "ERROR")
        self.assertIn("control socket unavailable", str(snapshot["last_error"]))

    def test_monitor_uses_configured_a2s_host_and_keeps_idle_state(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "A2S_QUERY_HOST": "127.0.0.2",
                    "AUTO_SLEEP_ENABLED": "false",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            state = FakeState()
            supervisor.state = state  # type: ignore[assignment]
            supervisor.server = ServerProcess(Settings.from_env())
            supervisor.server.ready.set()
            sleep_calls = 0

            def stop_after_second_loop(_seconds: float) -> None:
                nonlocal sleep_calls
                sleep_calls += 1
                if sleep_calls >= 2:
                    supervisor.shutdown_event.set()

            info = ServerInfo(
                1, "Test", "Map01", "WRSH", "NoS", 1963370, 0, 8, 0, 1963370
            )
            with (
                patch(
                    "nos_server.server_process.query_info", return_value=info
                ) as query,
                patch(
                    "game_supervisor.supervisor.time.sleep",
                    side_effect=stop_after_second_loop,
                ),
            ):
                result = supervisor.monitor_server()
        self.assertEqual(result, "shutdown")
        query.assert_called_once_with("127.0.0.2", 27015, 2.0)
        idle_index = state.states.index("IDLE")
        self.assertNotIn("RUNNING", state.states[idle_index + 1 :])
        self.assertIsNone(state.values.get("a2s_error"))

    def test_unconfirmed_empty_log_does_not_hide_readiness_or_timeout(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "ALLOW_LOG_ONLY_IDLE": "true",
                    "AUTO_SLEEP_ENABLED": "false",
                    "SERVER_READY_TIMEOUT_SECONDS": "30",
                },
                clear=True,
            ),
        ):
            for ready in (True, False):
                with self.subTest(ready=ready):
                    supervisor = Supervisor(Settings.from_env())
                    supervisor.state.set_state("STARTING")
                    server = ServerProcess(Settings.from_env())
                    supervisor.server = server
                    now = 0

                    def tick(seconds):
                        nonlocal now
                        if now == 0:
                            if ready:
                                server.ready.set()
                            now = 1 if ready else 30
                            return
                        status = supervisor.state.snapshot()
                        self.assertEqual(status["state"], "RUNNING")
                        self.assertEqual(status["ready"], ready)
                        self.assertEqual(status["readiness_timeout"], not ready)
                        self.assertIsNone(status["players"])
                        supervisor.shutdown_event.set()

                    with (
                        patch(
                            "nos_server.server_process.query_info",
                            side_effect=A2SError("timeout"),
                        ),
                        patch(
                            "game_supervisor.supervisor.time.monotonic",
                            side_effect=lambda: now,
                        ),
                        patch(
                            "game_supervisor.supervisor.time.sleep", side_effect=tick
                        ),
                    ):
                        self.assertEqual(supervisor.monitor_server(), "shutdown")

    def test_foreign_a2s_app_disables_idle_and_log_fallback(self) -> None:
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                {
                    "DATA_DIR": directory,
                    "RUNTIME_DIR": f"{directory}/runtime",
                    "ALLOW_LOG_ONLY_IDLE": "true",
                    "IDLE_TIMEOUT_SECONDS": "60",
                    "MIN_UPTIME_SECONDS": "0",
                    "IDLE_MIN_SUCCESSFUL_QUERIES": "1",
                },
                clear=True,
            ),
        ):
            supervisor = Supervisor(Settings.from_env())
            state = FakeState()
            supervisor.state = state  # type: ignore[assignment]
            supervisor.server = ServerProcess(Settings.from_env())
            supervisor.server.ready.set()
            now = 0.0
            observed_errors = []

            def tick(_seconds: float) -> None:
                nonlocal now
                observed_errors.append(state.values["a2s_error"])
                now += 60
                if now >= 240:
                    supervisor.shutdown_event.set()

            foreign = ServerInfo(
                1, "Other server", "Map", "Other", "Other", 730, 0, 8, 0, 730
            )
            with (
                patch(
                    "nos_server.server_process.query_info",
                    side_effect=[
                        foreign,
                        foreign,
                        A2SError("timeout"),
                        A2SError("timeout"),
                    ],
                ),
                patch(
                    "game_supervisor.supervisor.time.monotonic", side_effect=lambda: now
                ),
                patch("game_supervisor.supervisor.time.sleep", side_effect=tick),
            ):
                self.assertEqual(supervisor.monitor_server(), "shutdown")
            self.assertEqual(observed_errors[:2], ["Unexpected A2S AppID 730"] * 2)
            self.assertNotIn("IDLE", state.states)
            self.assertIs(state.values["a2s_ok"], False)


if __name__ == "__main__":
    unittest.main()
