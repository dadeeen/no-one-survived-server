# Waking the server and automatic sleep

[Deutsch](WAKE-AND-SLEEP.de.md) · [Back to README](../README.md) · [Configuration](CONFIGURATION.md)

## Why do I need to connect twice?

While the game sleeps, the supervisor listens on the game and query UDP ports. On the first allowed packet, it releases both ports and launches Wine and `WRSHServer.exe`. The game never sees that first packet. Wait for `nosctl status` to show `RUNNING` or `IDLE` and connect again.

After a stop, the supervisor waits five seconds by default so late packets won't immediately wake the game. The status already shows `SLEEPING` during that delay. Look for `"wake_armed": true` to see when the listener has bound all selected ports.

- The [wake source policy](NETWORKING.md#wake-source-policies) checks the source IPv4 address seen by the container.
- Empty packets don't count when `WAKE_IGNORE_EMPTY_PACKETS=true`.
- Set `WAKE_PACKET_COUNT=2` to require two packets from the same IP within `WAKE_PACKET_WINDOW_SECONDS` (five seconds by default). This filters out isolated requests.

## When does the server go to sleep?

Every 30 seconds the supervisor checks the player count on the local Steam query port. `IDLE` means the game is still running with no players. With the default settings, all three conditions must hold before it stops.

| Condition | Default |
|---|---|
| Minimum uptime since launch | 15 minutes |
| Continuously empty since the first zero count | 60 minutes |
| Consecutive successful A2S queries reporting zero players | At least 3 |

The timer resets if a player returns, a query times out, a reply is invalid or comes from another game, or the gap between checks exceeds two intervals.

`ALLOW_LOG_ONLY_IDLE=true` allows an estimate based on join and leave messages until the first readable A2S reply. This bypasses the minimum number of successful queries. Missing log entries can give a wrong count. Even a readable reply from another game disables this fallback until the next launch.

## Manual control

```bash
docker exec no-one-survived nosctl status
docker exec no-one-survived nosctl wake
docker exec no-one-survived nosctl sleep
```

`nosctl wake` works during the delay after a stop. For manual wake only, set both `WAKE_ON_GAME_PORT` and `WAKE_ON_QUERY_PORT` to `false`. In that case `wake_armed` stays off.

**`nosctl sleep` ends an active session even if people are playing.** Wait for everyone to leave the world first. No One Survived doesn't tell the supervisor when a save has completed. If a start is pending, `sleep` cancels it. The signals `SIGUSR1` and `SIGUSR2` correspond to `wake` and `sleep`.

## Updates, maintenance and crashes

The template updates the game at container startup. `UPDATE_ON_WAKE=true` runs SteamCMD before each game launch. Set `UPDATE_INTERVAL_SECONDS` above zero to schedule updates during sleep. By default an interrupted update requires a successful repair before the next start, even with `UPDATE_ON_WAKE=false`.

A start waits for an active [backup or restore](BACKUP-RESTORE.md). Scheduled updates wait until maintenance finishes. Leave the shared lock file `/data/.nos-maintenance.lock` in the volume.

If automatic restarts are disabled or exhausted, a crash leaves the supervisor in `ERROR` with `recovery_required=true`. The health check fails and UDP wake stays off. Check the logs, then use `nosctl wake` to start the game and reset the crash counter.
