# Bereitstellung mit Portainer

[English](PORTAINER.md) · [Zurück zur README](../README.de.md) · [Konfigurationsreferenz](CONFIGURATION.de.md)

## Passwortdateien auf dem Docker-Host anlegen

Lege auf dem Docker-Host zwei Dateien mit je einem eigenen, einzeiligen Passwort an. Der Stack bindet die Dateien schreibgeschützt ein. Die IDs bei `chown` müssen zu `PUID` und `PGID` im Stack passen.

```bash
dir=/opt/games/no-one-survived/secrets
sudo install -d -m 0700 "$dir"
sudoedit "$dir/server_password.txt" "$dir/admin_password.txt"
sudo chown 1000:1000 "$dir/server_password.txt" "$dir/admin_password.txt"
sudo chmod 0400 "$dir/server_password.txt" "$dir/admin_password.txt"
```

## Stack bereitstellen

Für ein privates GHCR-Paket vor dem Deployment `ghcr.io` als Registry hinterlegen. Zur Anmeldung dienen der GitHub-Benutzername und ein Token mit `read:packages`. Öffentliche Pakete sind ohne Anmeldung zugänglich.

1. In Portainer **Stacks → Add stack → Web editor** öffnen und die [Stack-Vorlage](../examples/portainer-stack.yaml) einfügen.
2. Einen dauerhaften Stacknamen wählen. Beim Namen `no-one-survived` liegen die Daten im Volume `no-one-survived_data`. Nach einer Umbenennung bindet Portainer ein neues, leeres Volume ein. Das bisherige Volume bleibt erhalten.
3. Unter `environment:` Zeitzone, Servername und Spielerlimit anpassen. Zahlen und boolesche Werte in Anführungszeichen setzen. Für eine feste Version in der Zeile `image:` `latest` durch die Versionsnummer ohne führendes `v` ersetzen. Der Stack funktioniert ohne separate `.env`-Datei.
4. **Deploy the stack** wählen und das Containerprotokoll öffnen. Beim ersten Start lädt SteamCMD den Dedicated Server herunter und Wine bereitet den Start vor.

## Ersten Start prüfen

```bash
docker logs --tail 100 no-one-survived
docker exec no-one-survived nosctl status
```

Lass den Container laufen. Bei `SLEEPING` und `wake_armed=true` kann der erste Verbindungsversuch den Server wecken. Sobald der Status `RUNNING` oder `IDLE` zeigt, verbinde dich erneut.

## Image aktualisieren

Im [Changelog](../CHANGELOG.md) nach Änderungen schauen. Sobald alle Spieler die Welt verlassen haben, den Server mit `nosctl sleep` stoppen und ein [Backup außerhalb des Docker-Hosts sichern](BACKUP-RESTORE.de.md). Den Image-Tag im bestehenden Stack ändern und den Container mit demselben Stacknamen und Volume neu erstellen. Anschließend den Zustand mit `nosctl status` prüfen.

## Zweite Serverinstanz

Für die zweite Instanz einen eigenen Stacknamen wählen, damit sie ein eigenes Datenvolume erhält. Im Dienst `no-one-survived` den Containernamen und die UDP-Ports ersetzen. Die beiden Portvariablen im vorhandenen `environment:`-Block anpassen.

```yaml
container_name: no-one-survived-2
ports:
  - "7778:7778/udp"
  - "27016:27016/udp"
environment:
  GAME_PORT: "7778"
  QUERY_PORT: "27016"
```
