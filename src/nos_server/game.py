"""No One Survived's installation, configuration and game session factory."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from threading import Event

from game_supervisor.game import GameAdapter, Heartbeat, Publish
from game_supervisor.wine import prepare_wine_prefix

from .configuration import apply_configuration
from .server_process import ServerProcess
from .settings import Settings
from .steamcmd import ensure_saved_link, update_due, update_server


@dataclass(frozen=True, slots=True)
class NoOneSurvived(GameAdapter):
    settings: Settings

    @property
    def wake_ports(self) -> tuple[int, ...]:
        ports = []
        if self.settings.wake_on_game_port:
            ports.append(self.settings.game_port)
        if self.settings.wake_on_query_port:
            ports.append(self.settings.query_port)
        return tuple(ports)

    @property
    def session_defaults(self) -> Mapping[str, object]:
        return {
            "a2s_ok": None,
            "a2s_error": None,
            **self.stopped_status,
            "server_name": None,
            "max_players": None,
            "map": None,
        }

    @property
    def stopped_status(self) -> Mapping[str, object]:
        return {"log_players": 0}

    def needs_install(self) -> bool:
        return not self.settings.executable.exists()

    def needs_repair(self) -> bool:
        return self.settings.incomplete_update_file.exists()

    def update_due(self) -> bool:
        return update_due(self.settings)

    def update(self, heartbeat: Heartbeat, cancel: Event) -> None:
        self.ensure_directories()
        update_server(self.settings, heartbeat, cancel)

    def ensure_directories(self) -> None:
        for path in (
            self.settings.data_dir,
            self.settings.server_dir,
            self.settings.saved_dir,
            self.settings.steamcmd_dir,
            self.settings.state_dir,
            self.settings.runtime_dir,
            self.settings.home_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def prepare(self, heartbeat: Heartbeat, cancel: Event) -> Mapping[str, object]:
        self.ensure_directories()
        version = prepare_wine_prefix(self.settings.wine, heartbeat, cancel)
        return {"wine_version": version, "executable": str(self.settings.executable)}

    def configure(self) -> None:
        # A restore can replace the INI files between launches.
        ensure_saved_link(self.settings)
        applied = apply_configuration(self.settings)
        if applied:
            print("[config] Applied: " + ", ".join(applied), flush=True)

    def create_process(self, publish: Publish) -> ServerProcess:
        return ServerProcess(self.settings, publish)
