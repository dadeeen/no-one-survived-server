from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .game import PreparationError
from .operations import (
    ProcessCleanupError,
    check_cancelled,
    terminate_process_group as _terminate_process_group,
    wait_process,
)


WINE = "/usr/bin/wine"
WINEBOOT = "/usr/bin/wineboot"
WINESERVER = "/usr/bin/wineserver"
XVFB_RUN = "/usr/bin/xvfb-run"
HEADLESS_WINE_DLL_OVERRIDES = "mscoree,mshtml,winemenubuilder.exe="


class WineError(PreparationError):
    pass


@dataclass(frozen=True, slots=True, kw_only=True)
class WineSettings:
    """Validated, game-owned paths and runtime options for a single prefix."""

    user: str
    data_dir: Path
    server_dir: Path
    home_dir: Path
    runtime_dir: Path
    state_dir: Path
    wine_prefix: Path
    steam_app_id: int | None = None
    wine_debug: str = "-all"
    use_xvfb: bool = True
    reset_wineprefix: bool = False
    reset_wineprefix_on_version_change: bool = True
    wineboot_timeout_seconds: int = 600
    server_stop_timeout_seconds: int = 90

    @property
    def wine_version_file(self) -> Path:
        return self.state_dir / "wine-version"

    def check_reset_target(self) -> None:
        # A game may add stricter rules for saves and installer files. The
        # common runtime itself must never remove its installation or data root.
        root = self.data_dir.resolve()
        prefix = self.wine_prefix.resolve()
        if (
            root == Path("/")
            or not self.data_dir.is_absolute()
            or not self.wine_prefix.is_absolute()
            or self.wine_prefix.is_symlink()
            or prefix == root
            or not prefix.is_relative_to(root)
        ):
            raise WineError(
                "Wine prefix reset requires a directory below the data root"
            )
        for path in (self.server_dir, self.state_dir, self.home_dir, self.runtime_dir):
            if path.resolve().is_relative_to(prefix):
                raise WineError(f"Refusing to reset a Wine prefix containing {path}")
        for path in (self.server_dir, self.state_dir):
            if prefix.is_relative_to(path.resolve()):
                raise WineError(f"Refusing to reset a Wine prefix inside {path}")


def wine_environment(settings: WineSettings) -> dict[str, str]:
    env = os.environ.copy()
    library_paths = [str(settings.server_dir / "linux64")]
    library_paths.extend(
        component
        for component in env.get("LD_LIBRARY_PATH", "").split(":")
        if component
    )
    env.update(
        {
            "HOME": str(settings.home_dir),
            "USER": settings.user,
            "LOGNAME": settings.user,
            "WINEPREFIX": str(settings.wine_prefix),
            "WINEARCH": "win64",
            "WINEDEBUG": settings.wine_debug,
            "WINEDLLOVERRIDES": env.get(
                "WINEDLLOVERRIDES", HEADLESS_WINE_DLL_OVERRIDES
            ),
            "XDG_RUNTIME_DIR": str(settings.runtime_dir / "xdg"),
            "LD_LIBRARY_PATH": ":".join(library_paths),
        }
    )
    if settings.steam_app_id is not None:
        env["SteamAppId"] = str(settings.steam_app_id)
    return env


def _wine_version() -> str:
    result = subprocess.run(
        [WINE, "--version"], check=True, text=True, capture_output=True, timeout=10
    )
    return result.stdout.strip()


def _stop_wineserver(env: dict[str, str]) -> None:
    try:
        subprocess.run([WINESERVER, "-k"], env=env, check=False, timeout=10)
        subprocess.run([WINESERVER, "-w"], env=env, check=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProcessCleanupError(
            "wineserver did not stop after prefix initialization"
        ) from exc


def _xvfb_wineboot_command() -> list[str]:
    script = (
        f"{WINEBOOT} --init\n"
        "wineboot_status=$?\n"
        f"{WINESERVER} -k || true\n"
        f"{WINESERVER} -w || true\n"
        'exit "$wineboot_status"\n'
    )
    return [XVFB_RUN, "-a", "/bin/sh", "-c", script]


def prepare_wine_prefix(
    settings: WineSettings,
    heartbeat: Callable[[], None] | None = None,
    cancel: threading.Event | None = None,
) -> str:
    check_cancelled(cancel)
    settings.home_dir.mkdir(parents=True, exist_ok=True)
    xdg = settings.runtime_dir / "xdg"
    xdg.mkdir(parents=True, exist_ok=True, mode=0o700)
    current_version = _wine_version()
    previous_version = None
    try:
        previous_version = settings.wine_version_file.read_text(
            encoding="utf-8"
        ).strip()
    except OSError:
        pass
    prefix_initialized = (settings.wine_prefix / "system.reg").exists()
    incomplete = settings.state_dir / "wine-incomplete"
    reset = (
        settings.reset_wineprefix
        or incomplete.exists()
        or (
            settings.reset_wineprefix_on_version_change
            and prefix_initialized
            and previous_version != current_version
        )
    )
    if reset and settings.wine_prefix.exists():
        settings.check_reset_target()
        print(
            f"[wine] Recreating prefix (previous={previous_version!r}, current={current_version!r})",
            flush=True,
        )
        shutil.rmtree(settings.wine_prefix)
    settings.wine_prefix.parent.mkdir(parents=True, exist_ok=True)
    env = wine_environment(settings)
    if not (settings.wine_prefix / "system.reg").exists():
        settings.state_dir.mkdir(parents=True, exist_ok=True)
        incomplete.touch()
        command = [WINEBOOT, "--init"]
        if settings.use_xvfb:
            command = _xvfb_wineboot_command()
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            start_new_session=True,
        )
        reader: threading.Thread | None = None
        try:
            if process.stdout is None:
                raise WineError("wineboot output pipe was not created")
            stdout = process.stdout

            def stream_output() -> None:
                for line in stdout:
                    print(f"[wineboot] {line}", end="", flush=True)

            reader = threading.Thread(
                target=stream_output, name="wineboot-output", daemon=True
            )
            reader.start()
            return_code = wait_process(
                process, settings.wineboot_timeout_seconds, heartbeat, cancel
            )
            if return_code != 0:
                raise WineError(f"wineboot --init failed with exit code {return_code}")
            if not settings.use_xvfb:
                _stop_wineserver(env)
        except BaseException as exc:
            try:
                _terminate_process_group(process)
            finally:
                _stop_wineserver(env)
            if isinstance(exc, subprocess.TimeoutExpired):
                raise WineError(
                    f"wineboot --init timed out after {settings.wineboot_timeout_seconds} seconds"
                ) from exc
            raise
        finally:
            if reader is not None and reader.ident is not None:
                reader.join(timeout=5)
            if process.stdout is not None and (reader is None or not reader.is_alive()):
                process.stdout.close()
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    settings.wine_version_file.write_text(current_version + "\n", encoding="utf-8")
    incomplete.unlink(missing_ok=True)
    return current_version
