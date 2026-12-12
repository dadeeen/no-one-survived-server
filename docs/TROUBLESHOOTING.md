# Troubleshooting

[Deutsch](TROUBLESHOOTING.de.md) · [Back to README](../README.md)

Start with the current status and the last few log entries.

```bash
docker exec no-one-survived nosctl status
docker logs --tail 100 no-one-survived
```

## The container is healthy but the server is missing

`SLEEPING` is a normal state. Start the game with `docker exec no-one-survived nosctl wake`. Wait for `RUNNING` or `IDLE` and try connecting again.

## Manual wake works but connecting doesn't wake the game

1. Check `wake_armed` and `wake_ports` while the server is `SLEEPING`. The delay after a stop may still be active. Disabling both wake ports leaves only manual wake.
2. Compare `docker port no-one-survived` with `GAME_PORT` and `QUERY_PORT`. Both require UDP and matching firewall rules.
3. Compare the [allowed source networks](NETWORKING.md#wake-source-policies) with the IP that reaches the container after NAT or VPN routing. Send enough packets to meet `WAKE_PACKET_COUNT`. Only accepted requests appear in the logs.

## The server wakes up immediately

Steam favorites and monitoring can poll the query port regularly. Look for `[wake] Accepted wake packet` to see the source and destination port. Try a longer delay with `WAKE_ARM_DELAY_SECONDS=15` or increase `WAKE_PACKET_COUNT` to `2`.

## An empty server never sleeps

Check `players`, `a2s_ok`, `a2s_error` and `state_since`. A failed query resets the [idle timer](WAKE-AND-SLEEP.md). Verify the host and UDP port used for A2S.

## SteamCMD reports an error

Review the SteamCMD output and check free disk space and internet access. For a damaged installation, try an update with `VALIDATE_ON_UPDATE=true`, then reset the option. `START_ON_UPDATE_FAILURE=true` allows startup with existing files if an update fails. The initial install must succeed.

## Wine won't start after an image change

Set `RESET_WINEPREFIX=true` to recreate the prefix on the next start. Remove the option afterwards. Saves live separately under `/data/saved`.

## File permission errors

```bash
docker exec no-one-survived id nos
docker exec no-one-survived ls -ldn /data /data/saved
```

Compare the numeric IDs with `PUID` and `PGID`. If the IDs match but the files belong to the wrong user, remove the corresponding `/data/.ownership-*` marker and recreate the container.

## The game keeps crashing

When `recovery_required=true`, the supervisor waits for a manual start. Check game updates, the Wine version, `Game.ini` and free memory. Use these commands to capture the container log and find the game logs.

```bash
docker logs no-one-survived > nos-container.log 2>&1
docker exec no-one-survived find /data/saved/Logs -maxdepth 1 -type f -printf '%f\n'
```

Remove private information before sharing logs. After fixing the problem, run `nosctl wake` to start the game again.

## There are two Saved directories

When `/data/saved` already contains data, the supervisor moves an extra `WRSH/Saved` directory to `/data/state/orphaned-server-saved-<suffix>`. Compare the saves and [back them up](BACKUP-RESTORE.md) before deleting anything.
