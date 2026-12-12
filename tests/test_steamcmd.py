from __future__ import annotations

import io
import os
import subprocess
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from game_supervisor import steamcmd
from nos_server.settings import Settings
from nos_server.steamcmd import UpdateError, update_server


class FakeProcess:
    def __init__(
        self,
        return_code: int = 0,
        timeout: bool = False,
        output: list[str] | None = None,
    ) -> None:
        self.stdout = io.StringIO("".join(output or ["output\n"]))
        self.pid = 12345
        self.args = ["steamcmd"]
        self.return_code = return_code
        self.timeout = timeout
        self.wait_timeouts: list[float | int | None] = []

    def wait(self, timeout: float | int | None = None) -> int:
        self.wait_timeouts.append(timeout)
        if self.timeout:
            raise subprocess.TimeoutExpired("steamcmd", timeout)
        return self.return_code

    def kill(self) -> None:
        pass


class SteamCmdTests(unittest.TestCase):
    def _settings(self, directory: str) -> Settings:
        with patch.dict(
            os.environ,
            {
                "DATA_DIR": directory,
                "RUNTIME_DIR": f"{directory}/runtime",
                "STEAMCMD_TIMEOUT_SECONDS": "120",
            },
            clear=True,
        ):
            settings = Settings.from_env()
        settings.steamcmd_dir.mkdir(parents=True)
        (settings.steamcmd_dir / "steamcmd.sh").touch()
        settings.executable.parent.mkdir(parents=True)
        settings.executable.touch()
        return settings

    def test_update_uses_safe_decoding_and_configured_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = self._settings(directory)
            process = FakeProcess()
            with patch(
                "game_supervisor.steamcmd.subprocess.Popen", return_value=process
            ) as popen:
                update_server(settings)

            kwargs = popen.call_args.kwargs
            command = popen.call_args.args[0]
            self.assertEqual(command[command.index("+app_update") + 1], "2329680")
            self.assertEqual(
                command[command.index("+@sSteamCmdForcePlatformType") + 1], "windows"
            )
            self.assertEqual(settings.server_saved_path.resolve(), settings.saved_dir)
            self.assertEqual(kwargs["encoding"], "utf-8")
            self.assertEqual(kwargs["errors"], "replace")
            self.assertTrue(kwargs["start_new_session"])
            self.assertEqual(process.wait_timeouts, [1.0])
            self.assertTrue(settings.update_attempt_stamp.exists())
            self.assertTrue(settings.update_stamp.exists())

    def test_another_app_uses_its_own_platform_and_retry_marker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = self._settings(directory)
            app = replace(
                settings.steam,
                app_id=123,
                platform="linux",
                executable=settings.server_dir / "native-game",
            )
            failed = FakeProcess(
                8, output=["Failed to install app '123' (Missing configuration)\n"]
            )
            with (
                patch(
                    "game_supervisor.steamcmd.subprocess.Popen",
                    side_effect=[failed, FakeProcess()],
                ) as start,
                patch(
                    "game_supervisor.steamcmd.time.sleep",
                    side_effect=lambda _: app.executable.touch(),
                ),
            ):
                steamcmd.update_server(app)
            self.assertEqual(start.call_count, 2)
            command = start.call_args.args[0]
            self.assertIn("+app_info_update", command)
            self.assertEqual(command[command.index("+app_update") + 1], "123")
            self.assertEqual(
                command[command.index("+@sSteamCmdForcePlatformType") + 1], "linux"
            )
            self.assertFalse(settings.server_saved_path.is_symlink())

    def test_missing_configuration_refreshes_metadata_and_retries_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = self._settings(directory)
            settings.executable.unlink()
            first = FakeProcess(
                return_code=8,
                output=[
                    "ERROR! Failed to install app '2329680' (Missing configuration)\n"
                ],
            )
            second = FakeProcess()

            def start_process(*args: object, **kwargs: object) -> FakeProcess:
                del args, kwargs
                if first.wait_timeouts:
                    settings.executable.touch()
                    return second
                return first

            with (
                patch(
                    "game_supervisor.steamcmd.subprocess.Popen",
                    side_effect=start_process,
                ) as popen,
                patch("game_supervisor.steamcmd.time.sleep") as sleep,
            ):
                update_server(settings)

            self.assertEqual(popen.call_count, 2)
            sleep.assert_called_once_with(30)
            first_command = popen.call_args_list[0].args[0]
            second_command = popen.call_args_list[1].args[0]
            self.assertNotIn("+app_info_update", first_command)
            metadata_index = second_command.index("+app_info_update")
            self.assertEqual(second_command[metadata_index + 1], "1")
            self.assertLess(metadata_index, second_command.index("+app_update"))
            self.assertTrue(settings.update_stamp.exists())

    def test_unrelated_failure_does_not_use_metadata_retry(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = self._settings(directory)
            settings.executable.unlink()
            process = FakeProcess(return_code=8, output=["ERROR! Network failure\n"])
            with (
                patch(
                    "game_supervisor.steamcmd.subprocess.Popen", return_value=process
                ) as popen,
                patch("game_supervisor.steamcmd.time.sleep") as sleep,
            ):
                with self.assertRaises(UpdateError):
                    update_server(settings)

            popen.assert_called_once()
            sleep.assert_not_called()

    def test_timeout_is_reported_as_update_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            settings = self._settings(directory)
            process = FakeProcess(timeout=True)
            with (
                patch(
                    "game_supervisor.steamcmd.subprocess.Popen", return_value=process
                ),
                patch("game_supervisor.steamcmd._terminate_process_group") as terminate,
                patch(
                    "game_supervisor.operations.time.monotonic", side_effect=[0, 121]
                ),
            ):
                with self.assertRaises(UpdateError):
                    update_server(settings)
        terminate.assert_called_once_with(process)


if __name__ == "__main__":
    unittest.main()
