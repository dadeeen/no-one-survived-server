# No One Survived mit Docker

[English](README.md) · [Portainer](docs/PORTAINER.de.md) · [Konfiguration](docs/CONFIGURATION.de.md) · [Netzwerk](docs/NETWORKING.de.md) · [Fehlerbehebung](docs/TROUBLESHOOTING.de.md)

Der erste Verbindungsversuch weckt den Dedicated Server von **No One Survived**. Sobald er läuft, verbindest du dich noch einmal. Bleibt die Welt eine Stunde lang leer, beendet der Container den Spielserver und Wine. Der Container selbst läuft weiter und wartet auf das nächste UDP-Paket.

## Erster Start mit Docker Compose

Du brauchst einen Linux-Host mit x86-64-Prozessor (`linux/amd64`) und Docker Compose v2. Plane für den ersten Start Zeit und Platz für den Download des Windows-Servers über SteamCMD ein. Für Portainer gibt es eine [eigene Anleitung mit Stack-Vorlage](docs/PORTAINER.de.md).

```bash
git clone https://github.com/dadeeen/no-one-survived-server.git
cd no-one-survived-server
cp .env.example .env
install -d -m 0700 secrets
(umask 077 && touch secrets/server_password.txt secrets/admin_password.txt)
```

1. Schreib in jede der beiden Dateien ein eigenes Passwort. Eine Zeile pro Datei genügt. Das Admin-Passwort bleibt bei dir.
2. Stell in `.env` den `SERVER_NAME` und die Zeitzone `TZ` ein. Mit `HOST_BIND_ADDRESS=127.0.0.1` erreichst du den Server nur auf dem Host. Die Vorlage veröffentlicht UDP `7777` und `27015` auf allen IPv4-Adressen.
3. Passe die IDs im folgenden Befehl an, falls du `PUID` oder `PGID` geändert hast. Starte dann den Container.

```bash
sudo chown 1000:1000 secrets/server_password.txt secrets/admin_password.txt
docker compose -f compose.yaml -f compose.secrets.yaml up -d
docker logs --tail 50 no-one-survived
docker exec no-one-survived nosctl status
```

Sobald `nosctl status` **`SLEEPING` und `"wake_armed": true`** meldet, kannst du den Server über die IP des Hosts oder einen Steam-Favoriten wecken. Der erste Versuch kann mit einem Timeout enden. Warte auf `RUNNING` oder `IDLE` und verbinde dich erneut.

Standardmäßig dürfen private Netze den Server wecken. `WAKE_SOURCE_POLICY` regelt nur das Aufwecken. Begrenze den Zugang zum laufenden Spiel über Firewall und Serverpasswort. Die [Netzwerkanleitung](docs/NETWORKING.de.md) erklärt die Einstellungen für LAN und VPN.

## Im laufenden Betrieb

| Aufgabe | Befehl |
|---|---|
| Status und Spielerzahl prüfen | `docker exec no-one-survived nosctl status` |
| Spielserver starten | `docker exec no-one-survived nosctl wake` |
| Spielserver stoppen | `docker exec no-one-survived nosctl sleep` |

**`nosctl sleep` trennt auch verbundene Spieler.** Prüfe vorher die Spielerzahl und lass alle die Welt verlassen. No One Survived bestätigt dem Supervisor keinen abgeschlossenen Speichervorgang. Für den automatischen Schlaf kannst du `IDLE_TIMEOUT_SECONDS` anpassen. [So funktioniert die Spielerabfrage](docs/WAKE-AND-SLEEP.de.md).

Spielstände, Logs und INI-Dateien liegen im Volume unter `/data/saved`. Behalte `STACK_NAME` bei, damit Compose dasselbe Volume einbindet. Sichere deine Welt vor einem Update auch [außerhalb des Docker-Hosts](docs/BACKUP-RESTORE.de.md).

## Selbst bauen

Mit der oben angelegten `.env` kannst du das Image lokal bauen.

```bash
docker compose -f compose.yaml -f compose.build.yaml build
```

[Architektur und weitere Spiele](docs/ARCHITECTURE.de.md#ein-weiteres-spiel-anbinden) · [Tests](docs/LOCAL-CI.de.md) · [Paketquellen](docs/UPSTREAM.de.md) · [Changelog](CHANGELOG.md) · [Sicherheit](SECURITY.de.md)

Inoffizielles Projekt ohne Verbindung zu Cat Play Studio, Steam oder Valve. Der Projektcode steht unter der [MIT-Lizenz](LICENSE). Für Debian, Wine, SteamCMD und das Spiel gelten deren eigene Bedingungen. Das Image enthält keine Spieldateien.
