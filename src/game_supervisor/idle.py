"""Consecutive empty observations for one game session."""

from dataclasses import dataclass

from .game import PlayerSample
from .settings import SupervisorSettings


@dataclass(slots=True)
class IdleTracker:
    settings: SupervisorSettings
    started: float
    empty_since: float | None = None
    last_empty: float | None = None
    confirmed: int = 0

    def reset(self) -> None:
        self.empty_since = self.last_empty = None
        self.confirmed = 0

    def observe(self, sample: PlayerSample, now: float) -> bool:
        if type(sample.players) is not int or sample.players != 0:
            self.reset()
            return False

        # A long pause cannot prove the server stayed empty in the meantime.
        interval = self.settings.idle_check_interval_seconds
        if (
            self.last_empty is not None
            and not 0 <= now - self.last_empty <= 2 * interval
        ):
            self.reset()
        if self.empty_since is None:
            self.empty_since = now
        self.last_empty = now
        self.confirmed = 0 if sample.estimated else self.confirmed + 1
        return (
            self.settings.auto_sleep_enabled
            and now - self.started >= self.settings.min_uptime_seconds
            and now - self.empty_since >= self.settings.idle_timeout_seconds
            and (
                sample.estimated
                or self.confirmed >= self.settings.idle_min_successful_queries
            )
        )
