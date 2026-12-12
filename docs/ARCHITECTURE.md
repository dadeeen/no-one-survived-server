# Architecture

[Deutsch](ARCHITECTURE.de.md) · [Back to README](../README.md)

Each container manages one game server. While the game sleeps, the supervisor listens on its UDP ports. It releases those ports before starting the game. This works without access to the Docker socket.

## Where the code lives

- The [supervisor](../src/game_supervisor/supervisor.py) handles UDP wake, commands over a Unix socket, idle time, the data lock and crash recovery.
- The [No One Survived adapter](../src/nos_server/game.py) knows the Steam IDs, INI files and path to `WRSHServer.exe`. The [game process](../src/nos_server/server_process.py) reads the logs and queries the player count over A2S.
- [SteamCMD](../src/game_supervisor/steamcmd.py), [Wine](../src/game_supervisor/wine.py), [Wine process management](../src/game_supervisor/wine_process.py) and [A2S](../src/game_supervisor/a2s.py) are independent. A native Linux game can skip all four.

The image's [entry point](../src/nos_server/supervisor.py) selects No One Survived. Another game needs its own entry point and runtime.

## Adding another game

The smallest working example is the [simulated Linux server test](../tests/test_native_game.py). It starts a real child process on one local UDP port. A player rejoins during a save and the test checks that the server stays up. You can run it on Linux with Python 3.13 and no game files.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -p test_native_game.py -v
```

1. Give each instance its own status file, control socket and maintenance lock in [`SupervisorSettings`](../src/game_supervisor/settings.py). Use `with_environment()` to read the common options.
2. Implement [`GameAdapter`](../src/game_supervisor/game.py). Return the UDP ports from `wake_ports`, or `()` for manual wake only. Have `create_process()` return a fresh `GameProcess` for every launch. Spawn the child in `start()`.
3. Return a `PlayerSample` from `observe_players()`. If the count is unknown, `PlayerSample(None)` resets the idle timer.
4. Use `confirm_sleep()` to decide whether to stop. If the game offers a save API, check for players before and after the save. Return `False` if a player joins or the request is cancelled. Raise an exception if the save outcome is unknown. This suspends automatic attempts for the rest of that session. No One Survived doesn't provide a save acknowledgment.
5. Make `stop()` terminate all children, even after a partial start. If any may still be alive, raise an error so the supervisor keeps the data lock. Use `close()` to release remaining resources.

Call `game_supervisor.supervisor.Supervisor(adapter).run()` from the game's Python entry point. The supervisor imports no game modules.

## Saves and updates

SteamCMD installs the server under `/data/server`. The `WRSH/Saved` link points to `/data/saved`, outside the installation and Wine prefix. Migration only switches to the new copy once it's complete. Conflicting directories are [kept separately](TROUBLESHOOTING.md).

Installation, the running game, [backup and restore](BACKUP-RESTORE.md) share a lock. Before every launch, `configure()` reapplies the settings, including after a restore.
