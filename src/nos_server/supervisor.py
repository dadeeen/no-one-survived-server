"""Container entry point for No One Survived."""

from __future__ import annotations

import sys

from game_supervisor.supervisor import Supervisor as GameSupervisor

from .game import NoOneSurvived
from .settings import Settings, SettingsError


class Supervisor(GameSupervisor):
    def __init__(self, settings: Settings) -> None:
        super().__init__(NoOneSurvived(settings))


def main() -> int:
    try:
        settings = Settings.from_env()
    except SettingsError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    try:
        supervisor = Supervisor(settings)
    except OSError as exc:
        print(
            f"Configuration error: cannot initialise state file "
            f"{settings.state_file}: {exc}",
            file=sys.stderr,
        )
        return 2
    return supervisor.run()


if __name__ == "__main__":
    sys.exit(main())
