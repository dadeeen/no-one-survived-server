# Configuration reference

[Deutsch](CONFIGURATION.de.md) · [Back to README](../README.md)

Set game options in `.env` for Compose or in the stack's `environment:` block for Portainer. Boolean options accept `true/false`, `1/0`, `yes/no` and `on/off`.

## Docker Compose settings

| Variable | Default | Meaning |
|---|---:|---|
| `TZ` | `UTC` | Container time zone, for example `Europe/Berlin`. |
| `STACK_NAME` | `no-one-survived` | Effective Compose project name and prefix of the `data` volume. Keep stable after first deployment. |
| `IMAGE_TAG` | `latest` | To pin a release, use the full version number without the leading `v`. |
| `CONTAINER_NAME` | `no-one-survived` | Explicit container name. Must differ between instances. |
| `HOST_BIND_ADDRESS` | `0.0.0.0` | Host address used for the two published UDP ports. |
| `STOP_GRACE_PERIOD` | `180s` | Time Docker allows for shutdown. Leave room for Wine cleanup after `SERVER_STOP_TIMEOUT_SECONDS`. |
| `LOG_MAX_SIZE` / `LOG_MAX_FILES` | `10m` / `3` | Docker `json-file` log rotation. |

In Portainer, edit the equivalent image, container, port, stop-grace and logging values directly in `examples/portainer-stack.yaml`. The Portainer stack name determines the named-volume prefix.

## Lifecycle and updates

| Variable | Default | Meaning |
|---|---:|---|
| `PREPARE_ON_CONTAINER_START` | `true` | Initialize SteamCMD/Wine/configuration before entering the initial state. |
| `START_SERVER_ON_CONTAINER_START` | `true` | Start the game immediately. `.env.example` and the Portainer stack set `false` to wait for a wake request after preparation. |
| `UPDATE_ON_CONTAINER_START` | `true` | Run SteamCMD during container startup. A missing server is always installed. |
| `UPDATE_ON_WAKE` | `false` | Run SteamCMD before every wake. This increases wake latency. |
| `UPDATE_INTERVAL_SECONDS` | `0` | Periodic update interval while sleeping. `0` disables it. |
| `UPDATE_RETRY_DELAY_SECONDS` | `900` | Delay before retrying a failed initial preparation or periodic update. Initial preparation remains in the container and retries instead of causing a Docker restart loop. |
| `STEAMCMD_TIMEOUT_SECONDS` | `3600` | Maximum total runtime of one SteamCMD update attempt. |
| `VALIDATE_ON_UPDATE` | `false` | Add `validate` to SteamCMD app update. Use for repair, not every normal start. |
| `START_ON_UPDATE_FAILURE` | `false` | Start existing server files when a non-required update fails. A first installation still fails closed and retries after `UPDATE_RETRY_DELAY_SECONDS`. |
| `RESTART_ON_CRASH` | `true` | Restart an unexpectedly exited game server. |
| `CRASH_RESTART_DELAY_SECONDS` | `15` | Delay before a crash restart. |
| `MAX_CRASH_RESTARTS` | `3` | Maximum consecutive automatic crash restarts. |
| `CRASH_RESTART_RESET_SECONDS` | `600` | Reset the crash counter after this stable runtime; `0` disables reset. |

If SteamCMD or Wine preparation fails, the supervisor reports `ERROR` and retries after `UPDATE_RETRY_DELAY_SECONDS`. Fix configuration errors before restarting the container.

## Wake-on-packet

| Variable | Default | Meaning |
|---|---:|---|
| `WAKE_ON_GAME_PORT` | `true` | Listen on `GAME_PORT` while sleeping. |
| `WAKE_ON_QUERY_PORT` | `true` | Listen on `QUERY_PORT` while sleeping. |
| `WAKE_BIND_ADDRESS` | `0.0.0.0` | Local IPv4 address used by the sleeping listener. |
| `WAKE_SOURCE_POLICY` | `private` | `private`, `allowlist` or `any`; controls which IPv4 sources may wake the server. |
| `WAKE_ALLOWED_NETWORKS` | empty | Optional comma-separated IPv4 CIDRs. Added to `private`, required for `allowlist`, ignored for access decisions with `any`. |
| `WAKE_PACKET_COUNT` | `1` | Number of packets from one source IP required inside the packet window. Increase to reduce accidental wakes. |
| `WAKE_PACKET_WINDOW_SECONDS` | `5` | Time window for `WAKE_PACKET_COUNT`. |
| `WAKE_ARM_DELAY_SECONDS` | `5` | Delay after shutdown before wake packets are accepted, preventing immediate re-wake from stale traffic. |
| `WAKE_IGNORE_EMPTY_PACKETS` | `true` | Ignore zero-length UDP datagrams. |

The listener consumes the packet that triggers startup. Connect again when the game is running. See [Networking](NETWORKING.md#wake-source-policies) for allowed source addresses. The wake policy only applies while the server is asleep.

For manual wake only, set both wake ports to `false` and use `nosctl wake` or `SIGUSR1`. A wake request cancels a pending sleep confirmation. While the game is active it doesn't queue a restart.

## Automatic sleep and player detection

| Variable | Default | Meaning |
|---|---:|---|
| `AUTO_SLEEP_ENABLED` | `true` | Stop the game automatically after a period with no players. |
| `IDLE_TIMEOUT_SECONDS` | `3600` | Required continuous idle period. Minimum 60 seconds. |
| `IDLE_CHECK_INTERVAL_SECONDS` | `30` | Time between A2S queries. A gap longer than two intervals resets the idle timer. |
| `MIN_UPTIME_SECONDS` | `900` | Minimum server uptime before automatic sleep is allowed. |
| `IDLE_MIN_SUCCESSFUL_QUERIES` | `3` | Minimum consecutive successful zero-player A2S responses before sleep. |
| `A2S_TIMEOUT_SECONDS` | `2` | Local A2S query timeout in seconds. Minimum `0.1`. |
| `A2S_QUERY_HOST` | automatic | Empty selects `127.0.0.1` when `MULTIHOME=0.0.0.0`, otherwise the MultiHome address. |
| `ALLOW_LOG_ONLY_IDLE` | `false` | Estimate player counts from logs until the first readable A2S reply. Missing log entries can give a wrong count. |

By default, an A2S failure resets the [idle timer](WAKE-AND-SLEEP.md).

## Ports and process

| Variable | Default | Meaning |
|---|---:|---|
| `GAME_PORT` | `7777` | UDP game port. |
| `QUERY_PORT` | `27015` | UDP Steam query port and A2S player-count source. |
| `MULTIHOME` | `0.0.0.0` | Address passed to `-MultiHome`. |
| `SERVER_READY_TIMEOUT_SECONDS` | `300` | Time after which a live process is treated as running even if the known readiness log line changed. |
| `SERVER_STOP_TIMEOUT_SECONDS` | `90` | Grace period after SIGINT before escalation. |
| `EXTRA_SERVER_ARGS` | empty | Extra arguments parsed with shell-like quoting and appended without using a shell. |
| `USE_XVFB` | `true` | Run Wine on a virtual display with `xvfb-run -a`. |

The container publishes both ports as UDP. Host and container port numbers should remain identical because the generated `Engine.ini` and command line use the same values.

## Game configuration

Non-empty environment variables update the corresponding entries in `Game.ini`. Empty values leave existing settings in place. The container preserves unknown sections, keys and comments.

| Variable | INI key | Accepted values |
|---|---|---|
| `SERVER_NAME` | `ServerSetting.ServerName` | text |
| `SAVE_NAME` | `ServerSetting.SaveName` | text |
| `REQUIRE_PASSWORD` | `ServerSetting.NeedPassword` | boolean |
| `SERVER_PASSWORD` / `_FILE` | `ServerSetting.Password` | text/secret file |
| `ADMIN_PASSWORD` / `_FILE` | `ServerSetting.AdminPassword` | text/secret file |
| `MAP` | `ServerSetting.OpenMap` | normally `Map01` or `Map02` |
| `MAX_PLAYERS` | `ServerSetting.MaxPlayers` | 2–50 |
| `REGION` | `ServerSetting.Region` | e.g. `EU`, `NA`, `AS`, `AF`, `OC`, `SA`, `All` |
| `ZOMBIES_PER_PLAYER` | `ServerSetting.NumOfZombieSpawn` | 25–100 |
| `PVP` | `GameSettings.PVP` | boolean |
| `ZOMBIE_ATTACK` | `GameSettings.ZombieAttack` | boolean |
| `ZOMBIE_ATTACK_DAY` | `GameSettings.ZombieAttackDay` | 1–30 |
| `ATTACK_ZOMBIE_NUM` | `GameSettings.AttackZombieNum` | 1–5 |
| `ZOMBIE_NUM` | `GameSettings.ZombieNum` | 1–3 |
| `RUN_ZOMBIE_PERCENT` | `GameSettings.RunZombiePercent` | 0–1 |
| `ZOMBIE_STRENGTH` | `GameSettings.ZombieStreng` | 0–3 |
| `SPECIAL_ZOMBIE` | `GameSettings.SpecialZombie` | boolean |
| `YEAR_DAYS` | `GameSettings.YearDay` | 1–365 |
| `DAY_LENGTH` | `GameSettings.DayLength` | The game documents 45, 90 or 120 minutes. New configurations default to 120. |
| `PERMADEATH` | `GameSettings.PermanentDead` | boolean |
| `MATERIAL_AMOUNT` | `GameSettings.MaterialNum` | Integer choice 0–3 |
| `ITEM_SPAWN` | `GameSettings.ItemSpawn` | Integer days ≥ 0; 0 disables respawn |
| `VIRUS_FATALITY_RATE` | `GameSettings.VirusFatalityRate` | 0–1 |
| `NOVICE_GIFT_BAG` | `GameSettings.GiftBagForNovices` | boolean |
| `NPC_ITEM_SPAWN` | `GameSettings.NPCItemSpawn` | Integer days ≥ 1 |

For `DAY_LENGTH`, other integers from 1 to 240 produce one warning per container start. Leave it empty to keep the value from `Game.ini`.

Use `GAME_INI_OVERRIDES` for settings missing from the table.

```env
GAME_INI_OVERRIDES={"ServerSetting":{"FutureSetting":"Value"},"GameSettings":{"AnotherValue":2}}
```

The container rejects overrides of managed keys such as `Password` and `AdminPassword` regardless of case or Unreal array prefixes (`+`, `.`, `-`, `!`).

Array overrides run in JSON order after manual INI entries. Reapplying them preserves manual entries.

Section and key names must contain text. Keys cannot start with `[`, `;` or `#`.

If you use `GAME_INI_OVERRIDES_FILE`, mount the file in the container and make it readable by `PUID`.

### Passwords

Use the password files from the [setup guide](../README.md) with the Compose secrets overlay.

```bash
docker compose -f compose.yaml -f compose.secrets.yaml up -d
```

Empty password variables are treated as unset. Empty password files are rejected. With password protection enabled, set `SERVER_PASSWORD` or `SERVER_PASSWORD_FILE`, or keep a non-empty password in `Game.ini`. When creating `Game.ini`, the container generates any missing admin password and saves it with mode `0600` at `/data/state/generated-admin-password`.

## Wine and persistent paths

| Variable | Default | Meaning |
|---|---:|---|
| `DATA_DIR` | `/data` | Root of persistent data. |
| `SERVER_DIR` | `/data/server` | SteamCMD installation directory. |
| `SAVED_DIR` | `/data/saved` | Persistent WRSH `Saved` directory. |
| `STATE_DIR` | `/data/state` | Persistent update, Wine-version and generated-secret markers. |
| `STEAMCMD_DIR` | `/data/steamcmd` | Writable SteamCMD installation. |
| `WINEPREFIX` | `/data/wine` | Persistent 64-bit Wine prefix. |
| `RESET_WINEPREFIX` | `false` | Delete/recreate the prefix on this start. |
| `RESET_WINEPREFIX_ON_VERSION_CHANGE` | `true` | Recreate the prefix when `wine --version` changed. Saves are separate and retained. |
| `WINEBOOT_TIMEOUT_SECONDS` | `600` | Time to create the Wine prefix. On timeout, the supervisor stops the process group and retries after the configured delay. |
| `WINEDEBUG` | `-all` | Wine debug setting. |
| `PUID` / `PGID` | `1000` | Runtime user/group IDs. |
| `UMASK` | `0027` | Runtime file creation mask; `Game.ini` is additionally forced to `0600`. |
| `FIX_PERMISSIONS` | `true` | Apply recursive ownership once per UID/GID pair using a marker in `/data`. Accepts the same boolean spellings as the Python settings. |

**Keep `DATA_DIR=/data` with the supplied templates.** If you change it, change the volume target at the same time. For `DATA_DIR=/srv/nos`, use `data:/srv/nos`. Without that mount, recreating the container loses saves and local backups.

If you change the directory layout, use absolute paths below `DATA_DIR`. Keep `SAVED_DIR` and `SERVER_DIR` separate. The Wine prefix must not overlap the server, save, SteamCMD or state directories or contain `HOME` or `BACKUP_DIR`.

## Control and health

| Variable | Default | Meaning |
|---|---:|---|
| `RUNTIME_DIR` | `/run/nos` | Ephemeral runtime directory. Must be absolute. |
| `STATE_FILE` | `<RUNTIME_DIR>/state.json` | Absolute path to the status file. |
| `CONTROL_SOCKET` | `<RUNTIME_DIR>/control.sock` | Absolute path to the Unix socket. Existing regular files are left untouched. |
| `NOSCTL_TIMEOUT_SECONDS` | `5` | Maximum connect/read time for one `nosctl` request. Must be a positive finite number. |
| `HEALTHCHECK_MAX_HEARTBEAT_AGE` | `600` | Maximum heartbeat age in seconds before the container becomes unhealthy. |

Leave `STATE_FILE` and `CONTROL_SOCKET` empty to use their defaults. Keep both paths outside the server, save, Wine and SteamCMD directories. They must not overlap each other, the maintenance lock, update or Wine markers or the generated admin password file.

The [manual commands](WAKE-AND-SLEEP.md#manual-control) use the control socket.

`SLEEPING` is healthy. `ERROR`, `STOPPED`, an unknown state, an unreadable or invalid status file, an invalid heartbeat setting or a stale heartbeat fail the health check. Look at `wake_armed` to check UDP readiness.
