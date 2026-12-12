# Portainer deployment

[Deutsch](PORTAINER.de.md) · [Back to README](../README.md) · [Configuration reference](CONFIGURATION.md)

## Create password files on the Docker host

Create two files on the Docker host with a different password in each, one line per file. The stack mounts both files read-only. Match the IDs in `chown` to the stack's `PUID` and `PGID`.

```bash
dir=/opt/games/no-one-survived/secrets
sudo install -d -m 0700 "$dir"
sudoedit "$dir/server_password.txt" "$dir/admin_password.txt"
sudo chown 1000:1000 "$dir/server_password.txt" "$dir/admin_password.txt"
sudo chmod 0400 "$dir/server_password.txt" "$dir/admin_password.txt"
```

## Deploy the stack

For a private GHCR package, add `ghcr.io` as a registry before deployment. Sign in with your GitHub username and a token with `read:packages`. Public packages allow anonymous pulls.

1. In Portainer, open **Stacks → Add stack → Web editor** and paste the [stack template](../examples/portainer-stack.yaml).
2. Choose a permanent stack name. With the name `no-one-survived`, the data lives in the volume `no-one-survived_data`. Renaming the stack mounts a new, empty volume. The original volume remains available.
3. Under `environment:`, set the time zone, server name and player limit. Quote numeric and boolean values. To pin a version, replace `latest` in the `image:` line with the version number without the leading `v`. This stack works without a separate `.env` file.
4. Select **Deploy the stack** and open the container log. On first startup, SteamCMD downloads the dedicated server and Wine prepares it to run.

## Check the first start

```bash
docker logs --tail 100 no-one-survived
docker exec no-one-survived nosctl status
```

Leave the container running. When the status shows `SLEEPING` and `wake_armed=true`, the first connection attempt can wake the game. Connect again once the status shows `RUNNING` or `IDLE`.

## Update the image

Read the [changelog](../CHANGELOG.md). Once everyone has left the game, run `nosctl sleep` and [back up your saves outside the Docker host](BACKUP-RESTORE.md). Change the image tag in the existing stack and recreate the container with the same stack name and volume. Then check the state with `nosctl status`.

## Second server instance

Choose a separate stack name so the second instance gets its own data volume. In the `no-one-survived` service, replace the container name and UDP ports. Update the two port variables in the existing `environment:` block.

```yaml
container_name: no-one-survived-2
ports:
  - "7778:7778/udp"
  - "27016:27016/udp"
environment:
  GAME_PORT: "7778"
  QUERY_PORT: "27016"
```
