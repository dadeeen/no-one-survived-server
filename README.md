# No One Survived on Docker

[Deutsch](README.de.md) · [Portainer](docs/PORTAINER.md) · [Configuration](docs/CONFIGURATION.md) · [Networking](docs/NETWORKING.md) · [Troubleshooting](docs/TROUBLESHOOTING.md)

The first connection attempt wakes the **No One Survived** dedicated server. Connect again once it's running. After an hour with no players, the container stops the game and Wine, then waits for the next UDP packet.

## First start with Docker Compose

You'll need an x86-64 Linux host (`linux/amd64`) with Docker Compose v2. Allow time and disk space for SteamCMD to download the Windows server on first start. For Portainer, follow the [stack setup guide](docs/PORTAINER.md).

```bash
git clone https://github.com/dadeeen/no-one-survived-server.git
cd no-one-survived-server
cp .env.example .env
install -d -m 0700 secrets
(umask 077 && touch secrets/server_password.txt secrets/admin_password.txt)
```

1. Open both files in an editor and put a different password in each, one line per file. Keep the admin password private.
2. Set `SERVER_NAME` and `TZ` in `.env`. Use `HOST_BIND_ADDRESS=127.0.0.1` for a local test. The template publishes UDP ports `7777` and `27015` on all IPv4 addresses.
3. If you changed `PUID` or `PGID`, adjust the IDs below before starting the container.

```bash
sudo chown 1000:1000 secrets/server_password.txt secrets/admin_password.txt
docker compose -f compose.yaml -f compose.secrets.yaml up -d
docker logs --tail 50 no-one-survived
docker exec no-one-survived nosctl status
```

Once `nosctl status` shows **`SLEEPING` and `"wake_armed": true`**, connect to the host IP or refresh a Steam favorite to wake the server. The first attempt may time out. Wait for `RUNNING` or `IDLE` and connect again.

By default, private networks can wake the server. `WAKE_SOURCE_POLICY` only controls wake requests. Use a firewall and a server password to restrict access to the running game. See [Networking](docs/NETWORKING.md) for LAN and VPN setups.

## Running the server

| Task | Command |
|---|---|
| Check status and player count | `docker exec no-one-survived nosctl status` |
| Start the game | `docker exec no-one-survived nosctl wake` |
| Stop the game | `docker exec no-one-survived nosctl sleep` |

**`nosctl sleep` disconnects anyone still playing.** Check the player count and give everyone time to leave first. No One Survived doesn't tell the supervisor when a save has completed. To change how long an empty server stays up, set `IDLE_TIMEOUT_SECONDS`. See [how the player check works](docs/WAKE-AND-SLEEP.md).

The data volume holds saves, logs and INI files under `/data/saved`. Keep `STACK_NAME` unchanged so Compose reuses that volume. Before upgrading, [back up your world off the Docker host](docs/BACKUP-RESTORE.md).

## Build locally

With the `.env` file from the first step, build the image from this checkout.

```bash
docker compose -f compose.yaml -f compose.build.yaml build
```

[Architecture and other games](docs/ARCHITECTURE.md#adding-another-game) · [Tests](docs/LOCAL-CI.md) · [Upstream sources](docs/UPSTREAM.md) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

This unofficial project is independent of Cat Play Studio, Steam and Valve. The project code uses the [MIT license](LICENSE). Debian, Wine, SteamCMD and the game have their own terms. The image contains no game files.
