"""Contracts between a container's supervisor, game adapter and running game."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from threading import Event
from typing import Literal, Protocol

from .settings import SupervisorSettings


class PreparationError(RuntimeError):
    """Preparation can be retried after releasing the maintenance lock."""


class UpdateError(PreparationError):
    """Installation or update failed."""


@dataclass(frozen=True, slots=True)
class PlayerSample:
    """None always breaks idle continuity. Estimates require explicit opt-in."""

    players: int | None
    details: Mapping[str, object] = field(default_factory=dict)
    estimated: bool = False


type SleepReason = Literal["idle", "manual"]
type Heartbeat = Callable[[], None]
type Publish = Callable[["GameProcess", Mapping[str, object]], None]


class GameProcess(Protocol):
    """One launch. stop() must raise if any owned process may still be alive."""

    ready: Event

    def start(self) -> int: ...
    def poll(self) -> int | None: ...
    def stop(self) -> int | None: ...
    def close(self) -> None: ...

    def observe_players(self) -> PlayerSample: ...

    def confirm_sleep(
        self, reason: SleepReason, heartbeat: Heartbeat, cancel: Event
    ) -> bool:
        """Only True permits stop. Return False for a veto, raise on uncertain saves."""
        ...


@dataclass(frozen=True, slots=True)
class GameAdapter(ABC):
    """One game per supervisor. Only read-only probes may run outside its lock."""

    settings: SupervisorSettings

    @property
    @abstractmethod
    def wake_ports(self) -> tuple[int, ...]:
        """Return the UDP ports to own while sleeping, or () for manual wake."""

    @property
    def session_defaults(self) -> Mapping[str, object]:
        """Additional status fields reset before every launch."""
        return {}

    @property
    def stopped_status(self) -> Mapping[str, object]:
        """Clear live counters on exit while retaining the last diagnostics."""
        return {}

    def needs_install(self) -> bool:
        return False

    def needs_repair(self) -> bool:
        return False

    def update_due(self) -> bool:
        return False

    def update(self, heartbeat: Heartbeat, cancel: Event) -> None:
        raise UpdateError("This game has no built-in updater")

    def prepare(self, heartbeat: Heartbeat, cancel: Event) -> Mapping[str, object]:
        """Initialize the runtime once and return public status fields."""
        return {}

    def configure(self) -> None:
        """Reapply configuration after preparation, a sleeping update or restore."""

    @abstractmethod
    def create_process(self, publish: Publish) -> GameProcess:
        """Construct a fresh session without starting a child yet."""
