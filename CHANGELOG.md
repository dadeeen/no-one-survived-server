# Changelog

## [Unreleased]

## [0.2.2] - 2026-12-24

- Rebuilt the image with Debian security updates for Samba, Winbind and the shadow utilities. Recreate the container with the new image to apply the updates. Existing settings and data volumes are compatible.
- Image checks now reject reports without a Debian package scan. The logs show the advisory IDs for blocking findings and critical findings that have no published fix.
- Updated mypy to 2.5.0 and Ruff to 0.17.8. Building the Python package now requires setuptools 84.1.0 or later.

## [0.2.1] - 2026-12-15

- Rebuilt the 0.2.0 image with updated Debian packages. The supervisor code was unchanged.

## [0.2.0] - 2026-12-12

Existing Compose and Portainer setups can reuse their settings and `/data` volume. If you store backups inside `WINEPREFIX`, move the archives and update `BACKUP_DIR` before upgrading. The server now rejects that layout because a Wine reset would delete the backups.

- The wake listener now binds its UDP ports exclusively. Packet counts respect the wake window even during scheduled updates.
- A sleep request received as the game exits no longer cancels the next wake. Manual and automatic sleep requests that arrive together trigger a single stop.
- Gaps longer than two polling intervals reset the idle timer. Servers using log-based player counts now leave `STARTING` even when A2S is unavailable.
- If SteamCMD or Wine setup fails to stop, the supervisor shuts down with the maintenance lock held.
- Wake, idle detection and crash recovery moved to the [`game_supervisor` package](src/game_supervisor/supervisor.py). The [No One Survived adapter](src/nos_server/game.py) handles the game's settings, launch arguments and player queries.

## [0.1.7] - 2026-12-08

- Rebuilt the server image with Debian security updates. CI now builds without cached layers before scanning the image.

## [0.1.6] - 2026-12-03

- Restored saves use the configured server settings on the next wake. Idle detection ignores replies from other games.
- Backup rotation keeps the new archive. Restore and save migration stop before replacing a mount point.
- INI updates preserve UTF-16 encoding and manual array entries. Password-protected servers require a configured password at startup.
- New configurations default to 120 minutes per day. Existing overrides such as `DAY_LENGTH=60` pass through with one warning per container start.

## [0.1.5] - 2026-11-15

- Interrupted restores roll back when possible and leave recoverable files in place if rollback fails. The backup script rejects symbolic links and special files, stores hard-linked files as regular files and checks retention limits before pruning.
- Runtime paths can no longer overlap maintenance locks, update markers or generated secrets. INI overrides reject invalid keys and attempts to bypass managed settings with Unreal array operators.
- Health checks reject invalid states and recover after clock changes. Invalid update timestamps no longer postpone updates.
- Fixed socket cleanup after a failed wake listener start and handling of user and group IDs with leading zeroes.
- Image builds apply Debian updates. Publication stops on invalid scan reports or fixable high and critical vulnerabilities.

## [0.1.4] - 2026-09-12

- A failed save migration can be retried without losing the original files. Backups and restores now share a lock with installation, updates and the running game.
- The supervisor cleans up after failed starts and interrupted updates, keeps the lock until the game stops and requires a repair after update failures by default.
- After repeated crashes, `nosctl wake` starts the game again. A sleep request can cancel a start waiting for maintenance.
- Fixed A2S endpoint checks, material and respawn settings, and Compose port overrides.
- Local integration tests bind to loopback. Scheduled image scans check for vulnerabilities.

## [0.1.3] - 2026-09-03

- Reject destructive persistent-path overlaps, including Wine-prefix and save/server collisions.
- Keep manual and signal wake/sleep requests idempotent across startup, updates and sleep transitions.
- Bind UDP wake sockets before periodic Steam updates so wake packets are not missed during updates.
- Treat startup retry states as retryable in the Linux integration test.
- Honor custom `SAVED_DIR` locations in backup and restore helpers.
- Correct documented container release-tag examples to match published SemVer tags.

## [0.1.2] - 2026-08-14

- Container release tags use numeric versions without the leading `v`.
- The publish workflow pins the Debian image and Wine package for the release build and creates the GitHub release automatically.

## [0.1.1] - 2026-07-21

- SteamCMD waits for the retry delay even after a long failed update. Sleep requests during startup are honored.
- Simplified the deployment examples and reduced the configuration details written to logs.

## [0.1.0] - 2026-07-17

- Initial release with SteamCMD installation, Wine, persistent saves, UDP wake, A2S idle detection and manual control via `nosctl` or signals.
- Includes Compose and Portainer examples, backup and restore scripts, and English and German documentation.
