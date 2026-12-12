from __future__ import annotations

import ipaddress
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from game_supervisor.settings import (
    SettingsError as SettingsError,
    SupervisorSettings,
    env_bool,
    env_int,
)
from game_supervisor.steamcmd import SteamInstallation
from game_supervisor.wine import WineSettings


GAME_APP_ID = 1963370
DEDICATED_APP_ID = 2329680


def env_float(name: str, default: float, minimum: float | None = None) -> float:
    raw = os.getenv(name)
    try:
        value = default if raw is None or raw == "" else float(raw)
    except ValueError as exc:
        raise SettingsError(f"{name} must be a number, got {raw!r}") from exc
    if not math.isfinite(value):
        raise SettingsError(f"{name} must be a finite number, got {raw!r}")
    if minimum is not None and value < minimum:
        raise SettingsError(f"{name} must be >= {minimum}, got {value}")
    return value


def read_secret(name: str) -> str | None:
    file_name = os.getenv(f"{name}_FILE")
    direct = os.getenv(name)
    if file_name and direct not in (None, ""):
        raise SettingsError(f"Set only one of {name} and {name}_FILE")
    if file_name:
        path = Path(file_name)
        try:
            value = path.read_text(encoding="utf-8").rstrip("\r\n")
        except OSError as exc:
            raise SettingsError(f"Cannot read {name}_FILE at {path}: {exc}") from exc
        if not value.strip():
            raise SettingsError(f"{name}_FILE at {path} must not be empty")
        return value
    if direct is None or direct == "":
        return None
    return direct


def read_json_object(name: str) -> dict[str, Any]:
    raw = read_secret(name)
    if raw is None or raw.strip() == "":
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SettingsError(f"{name} must contain valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise SettingsError(f"{name} must be a JSON object")
    return value


@dataclass(frozen=True, slots=True)
class Settings(SupervisorSettings):
    data_dir: Path
    server_dir: Path
    saved_dir: Path
    wine_prefix: Path
    backup_dir: Path
    steamcmd_dir: Path
    state_dir: Path
    runtime_dir: Path
    home_dir: Path

    game_port: int
    query_port: int
    bind_address: str

    update_interval_seconds: int
    steamcmd_timeout_seconds: int
    validate_on_update: bool

    a2s_timeout_seconds: float
    a2s_query_host: str
    allow_log_only_idle: bool

    wake_on_game_port: bool
    wake_on_query_port: bool

    server_stop_timeout_seconds: int
    extra_server_args: str

    reset_wineprefix: bool
    reset_wineprefix_on_version_change: bool
    wineboot_timeout_seconds: int
    wine_debug: str
    use_xvfb: bool

    game_ini: Path
    engine_ini: Path
    template_game_ini: Path
    template_engine_ini: Path

    @classmethod
    def from_env(cls) -> "Settings":
        data = Path(os.getenv("DATA_DIR", "/data"))
        runtime = Path(os.getenv("RUNTIME_DIR", "/run/nos"))
        if not data.is_absolute():
            raise SettingsError("DATA_DIR must be an absolute path")
        if not runtime.is_absolute():
            raise SettingsError("RUNTIME_DIR must be an absolute path")
        server = Path(os.getenv("SERVER_DIR", str(data / "server")))
        saved = Path(os.getenv("SAVED_DIR", str(data / "saved")))
        state = Path(os.getenv("STATE_DIR", str(data / "state")))
        game_port = env_int("GAME_PORT", 7777, 1, 65535)
        query_port = env_int("QUERY_PORT", 27015, 1, 65535)
        if game_port == query_port:
            raise SettingsError("GAME_PORT and QUERY_PORT must be different")
        bind_address = os.getenv("MULTIHOME", "0.0.0.0")
        try:
            ipaddress.IPv4Address(bind_address)
        except ipaddress.AddressValueError as exc:
            raise SettingsError(f"MULTIHOME must be an IPv4 address: {exc}") from exc
        automatic_a2s_host = "127.0.0.1" if bind_address == "0.0.0.0" else bind_address
        configured_a2s_host = os.getenv("A2S_QUERY_HOST", "").strip()
        a2s_query_host = configured_a2s_host or automatic_a2s_host
        try:
            ipaddress.IPv4Address(a2s_query_host)
        except ipaddress.AddressValueError as exc:
            raise SettingsError(
                f"A2S_QUERY_HOST must be an IPv4 address: {exc}"
            ) from exc
        return cls(
            data_dir=data,
            maintenance_lock=data / ".nos-maintenance.lock",
            server_dir=server,
            saved_dir=saved,
            wine_prefix=Path(os.getenv("WINEPREFIX", str(data / "wine"))),
            backup_dir=Path(os.getenv("BACKUP_DIR") or data / "backups"),
            steamcmd_dir=Path(os.getenv("STEAMCMD_DIR", str(data / "steamcmd"))),
            state_dir=state,
            runtime_dir=runtime,
            home_dir=Path(os.getenv("HOME", str(data / "home"))),
            game_port=game_port,
            query_port=query_port,
            bind_address=bind_address,
            start_server_on_container_start=True,
            update_on_container_start=True,
            wake_bind_address="0.0.0.0",
            update_interval_seconds=env_int("UPDATE_INTERVAL_SECONDS", 0, 0),
            steamcmd_timeout_seconds=env_int("STEAMCMD_TIMEOUT_SECONDS", 3600, 60),
            validate_on_update=env_bool("VALIDATE_ON_UPDATE", False),
            a2s_timeout_seconds=env_float("A2S_TIMEOUT_SECONDS", 2.0, 0.1),
            a2s_query_host=a2s_query_host,
            allow_log_only_idle=env_bool("ALLOW_LOG_ONLY_IDLE", False),
            wake_on_game_port=env_bool("WAKE_ON_GAME_PORT", True),
            wake_on_query_port=env_bool("WAKE_ON_QUERY_PORT", True),
            server_stop_timeout_seconds=env_int("SERVER_STOP_TIMEOUT_SECONDS", 90, 10),
            extra_server_args=os.getenv("EXTRA_SERVER_ARGS", ""),
            reset_wineprefix=env_bool("RESET_WINEPREFIX", False),
            reset_wineprefix_on_version_change=env_bool(
                "RESET_WINEPREFIX_ON_VERSION_CHANGE", True
            ),
            wineboot_timeout_seconds=env_int("WINEBOOT_TIMEOUT_SECONDS", 600, 30),
            wine_debug=os.getenv("WINEDEBUG", "-all"),
            use_xvfb=env_bool("USE_XVFB", True),
            state_file=runtime / "state.json",
            control_socket=runtime / "control.sock",
            game_ini=saved / "Config" / "WindowsServer" / "Game.ini",
            engine_ini=saved / "Config" / "WindowsServer" / "Engine.ini",
            template_game_ini=Path(
                os.getenv("GAME_INI_TEMPLATE", "/opt/nos/config/Game.ini.example")
            ),
            template_engine_ini=Path(
                os.getenv("ENGINE_INI_TEMPLATE", "/opt/nos/config/Engine.ini.example")
            ),
        ).with_environment()

    def __post_init__(self) -> None:
        # dataclasses.replace() also runs this when shared overrides are applied.
        SupervisorSettings.__post_init__(self)
        data_root = self.data_dir.resolve(strict=False)
        if data_root == Path("/"):
            raise SettingsError("DATA_DIR must be an absolute path other than /")
        persistent_paths = {
            "SERVER_DIR": self.server_dir,
            "SAVED_DIR": self.saved_dir,
            "WINEPREFIX": self.wine_prefix,
            "STEAMCMD_DIR": self.steamcmd_dir,
            "STATE_DIR": self.state_dir,
            "HOME": self.home_dir,
        }
        for name, path in persistent_paths.items():
            if not path.is_absolute():
                raise SettingsError(f"{name} must be an absolute path")
            resolved = path.resolve(strict=False)
            if resolved == data_root or not resolved.is_relative_to(data_root):
                raise SettingsError(
                    f"{name} must be located below DATA_DIR ({data_root})"
                )
        resolved_server = self.server_dir.resolve(strict=False)
        resolved_saved = self.saved_dir.resolve(strict=False)
        resolved_wine = self.wine_prefix.resolve(strict=False)
        resolved_steamcmd = self.steamcmd_dir.resolve(strict=False)
        resolved_state = self.state_dir.resolve(strict=False)
        resolved_home = self.home_dir.resolve(strict=False)

        def overlaps(left: Path, right: Path) -> bool:
            return (
                left == right
                or left.is_relative_to(right)
                or right.is_relative_to(left)
            )

        if overlaps(resolved_saved, resolved_server):
            raise SettingsError("SAVED_DIR must not overlap SERVER_DIR")
        for name, protected in (
            ("SERVER_DIR", resolved_server),
            ("SAVED_DIR", resolved_saved),
            ("STEAMCMD_DIR", resolved_steamcmd),
            ("STATE_DIR", resolved_state),
        ):
            if overlaps(resolved_wine, protected):
                raise SettingsError(f"WINEPREFIX must not overlap {name}")
        if self.backup_dir.resolve(strict=False).is_relative_to(resolved_wine):
            raise SettingsError("WINEPREFIX must not contain BACKUP_DIR")
        if resolved_home == resolved_wine or resolved_home.is_relative_to(
            resolved_wine
        ):
            raise SettingsError("WINEPREFIX must not contain HOME")
        runtime_root = self.runtime_dir.resolve(strict=False)
        if not self.runtime_dir.is_absolute() or runtime_root == Path("/"):
            raise SettingsError("RUNTIME_DIR must be an absolute path other than /")
        runtime_paths = {
            "STATE_FILE": self.state_file,
            "CONTROL_SOCKET": self.control_socket,
        }
        protected_runtime_roots = {
            "SERVER_DIR": self.server_dir.resolve(strict=False),
            "SAVED_DIR": self.saved_dir.resolve(strict=False),
            "WINEPREFIX": self.wine_prefix.resolve(strict=False),
            "STEAMCMD_DIR": self.steamcmd_dir.resolve(strict=False),
        }
        for name, path in runtime_paths.items():
            resolved = path.resolve(strict=False)
            for protected_name, protected_root in protected_runtime_roots.items():
                if resolved.is_relative_to(protected_root):
                    raise SettingsError(
                        f"{name} must not be located below {protected_name} "
                        f"({protected_root})"
                    )
        protected_runtime_files = {
            "the update timestamp": self.update_stamp,
            "the update-attempt timestamp": self.update_attempt_stamp,
            "the incomplete-update marker": self.incomplete_update_file,
            "the Wine-version marker": self.wine_version_file,
            "the incomplete-Wine marker": self.state_dir / "wine-incomplete",
            "the generated admin password": (
                self.state_dir / "generated-admin-password"
            ),
        }
        for name, path in runtime_paths.items():
            resolved = path.resolve(strict=False)
            for protected_name, protected_path in protected_runtime_files.items():
                if overlaps(resolved, protected_path.resolve(strict=False)):
                    raise SettingsError(f"{name} must not overlap {protected_name}")

    @property
    def executable(self) -> Path:
        return self.server_dir / "WRSH" / "Binaries" / "Win64" / "WRSHServer.exe"

    @property
    def server_saved_path(self) -> Path:
        return self.server_dir / "WRSH" / "Saved"

    @property
    def steam(self) -> SteamInstallation:
        return SteamInstallation(
            app_id=DEDICATED_APP_ID,
            platform="windows",
            server_dir=self.server_dir,
            state_dir=self.state_dir,
            steamcmd_dir=self.steamcmd_dir,
            executable=self.executable,
            steamcmd_timeout_seconds=self.steamcmd_timeout_seconds,
            validate_on_update=self.validate_on_update,
            update_interval_seconds=self.update_interval_seconds,
            update_retry_delay_seconds=self.update_retry_delay_seconds,
        )

    @property
    def update_stamp(self) -> Path:
        return self.steam.update_stamp

    @property
    def update_attempt_stamp(self) -> Path:
        return self.steam.update_attempt_stamp

    @property
    def incomplete_update_file(self) -> Path:
        return self.steam.incomplete_update_file

    @property
    def wine_version_file(self) -> Path:
        return self.wine.wine_version_file

    @property
    def wine(self) -> WineSettings:
        return WineSettings(
            user="nos",
            data_dir=self.data_dir,
            steam_app_id=GAME_APP_ID,
            server_dir=self.server_dir,
            home_dir=self.home_dir,
            runtime_dir=self.runtime_dir,
            state_dir=self.state_dir,
            wine_prefix=self.wine_prefix,
            wine_debug=self.wine_debug,
            use_xvfb=self.use_xvfb,
            reset_wineprefix=self.reset_wineprefix,
            reset_wineprefix_on_version_change=self.reset_wineprefix_on_version_change,
            wineboot_timeout_seconds=self.wineboot_timeout_seconds,
            server_stop_timeout_seconds=self.server_stop_timeout_seconds,
        )
