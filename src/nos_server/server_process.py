from __future__ import annotations

import re
import shlex
import threading

from game_supervisor.a2s import A2SError, query_info
from game_supervisor.game import Heartbeat, PlayerSample, Publish, SleepReason
from game_supervisor.wine_process import WineProcess

from .settings import DEDICATED_APP_ID, GAME_APP_ID, Settings


READY_RE = re.compile(
    r"LogSteamSocketsAPI: Verbose: SteamSockets API: Log AuthStatus .*:\s+OK\s+\(OK\)"
)
JOIN_RE = re.compile(
    r"LogNet: Login request: \?Name=(?P<name>.+?) userId:.*\[(?P<id>.+?)]"
)
LEAVE_RE = re.compile(
    r"UChannel::Close: Sending CloseBunch\..*UniqueId:.*\[(?P<id>.+?)]"
)


class ServerProcess(WineProcess):
    """WRSH arguments, log events and A2S policy for a single launch."""

    def __init__(self, settings: Settings, publish: Publish | None = None) -> None:
        arguments = [
            "WRSH",
            "-server",
            "-stdout",
            "-FullStdOutLogOutput",
            f"-Port={settings.game_port}",
            f"-QueryPort={settings.query_port}",
            f"-MultiHome={settings.bind_address}",
            *shlex.split(settings.extra_server_args),
        ]
        super().__init__(settings.wine, settings.executable, arguments)
        self.settings = settings
        self._publish = publish
        self._allow_log_fallback = settings.allow_log_only_idle
        self._players_lock = threading.Lock()
        self._log_players: set[str] = set()

    def _handle_output_line(self, line: str) -> None:
        super()._handle_output_line(line)
        if READY_RE.search(line):
            self.ready.set()
        join = JOIN_RE.search(line)
        leave = LEAVE_RE.search(line) if not join else None
        with self._players_lock:
            if join:
                self._log_players.add(join.group("id"))
            elif leave:
                self._log_players.discard(leave.group("id"))
            else:
                return
            count = len(self._log_players)
        if self._publish:
            self._publish(self, {"log_players": count})

    def observe_players(self) -> PlayerSample:
        try:
            info = query_info(
                self.settings.a2s_query_host,
                self.settings.query_port,
                self.settings.a2s_timeout_seconds,
            )
            # Even a foreign reply disables the less reliable log fallback.
            self._allow_log_fallback = False
            if not any(
                info.matches_app_id(app_id)
                for app_id in (GAME_APP_ID, DEDICATED_APP_ID)
            ):
                raise A2SError(f"Unexpected A2S AppID {info.app_id}")
        except (A2SError, OSError) as exc:
            error = {"a2s_ok": False, "a2s_error": str(exc)}
            if self._allow_log_fallback:
                with self._players_lock:
                    return PlayerSample(len(self._log_players), error, estimated=True)
            return PlayerSample(None, error)
        return PlayerSample(
            info.players,
            {
                "max_players": info.max_players,
                "server_name": info.name,
                "map": info.map_name,
                "a2s_ok": True,
                "a2s_error": None,
            },
        )

    def confirm_sleep(
        self, reason: SleepReason, heartbeat: Heartbeat, cancel: threading.Event
    ) -> bool:
        # Manual sleep is an administrative override. WRSH uses graceful stop.
        return not cancel.is_set()
