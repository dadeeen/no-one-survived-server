# Konfigurationsreferenz

[English](CONFIGURATION.md) · [Zurück zur README](../README.de.md)

Bei Compose gehören die Spieleinstellungen in `.env`, bei Portainer in den `environment:`-Block des Stacks. Für boolesche Werte funktionieren `true/false`, `1/0`, `yes/no` und `on/off`.

## Docker-Compose-Einstellungen

| Variable | Standard | Bedeutung |
|---|---:|---|
| `TZ` | `UTC` | Zeitzone des Containers, zum Beispiel `Europe/Berlin`. |
| `STACK_NAME` | `no-one-survived` | Effektiver Compose-Projektname und Präfix des `data`-Volumes. Nach dem ersten Deployment stabil halten. |
| `IMAGE_TAG` | `latest` | Für eine feste Version die vollständige Versionsnummer ohne führendes `v` eintragen. |
| `CONTAINER_NAME` | `no-one-survived` | Expliziter Containername. Muss sich zwischen Instanzen unterscheiden. |
| `HOST_BIND_ADDRESS` | `0.0.0.0` | Hostadresse für die beiden veröffentlichten UDP-Ports. |
| `STOP_GRACE_PERIOD` | `180s` | Docker-Stopfrist. Nach `SERVER_STOP_TIMEOUT_SECONDS` noch Zeit zum Beenden von Wine einplanen. |
| `LOG_MAX_SIZE` / `LOG_MAX_FILES` | `10m` / `3` | Rotation des Docker-Logtreibers `json-file`. |

In Portainer werden die entsprechenden Image-, Container-, Port-, Stopfrist- und Logging-Werte direkt in `examples/portainer-stack.yaml` geändert. Der Portainer-Stackname bestimmt das Präfix des benannten Volumes.

## Lebenszyklus und Updates

| Variable | Standard | Bedeutung |
|---|---:|---|
| `PREPARE_ON_CONTAINER_START` | `true` | SteamCMD, Wine und Konfiguration vor dem Anfangszustand vorbereiten. |
| `START_SERVER_ON_CONTAINER_START` | `true` | Spiel sofort starten. `.env.example` und der Portainer-Stack setzen `false`, damit der Server nach der Vorbereitung auf eine Wake-Anfrage wartet. |
| `UPDATE_ON_CONTAINER_START` | `true` | SteamCMD beim Containerstart ausführen. Ein fehlender Server wird immer installiert. |
| `UPDATE_ON_WAKE` | `false` | Vor jedem Aufwecken SteamCMD ausführen; erhöht die Wake-Latenz. |
| `UPDATE_INTERVAL_SECONDS` | `0` | Periodisches Updateintervall im Schlafzustand; `0` deaktiviert es. |
| `UPDATE_RETRY_DELAY_SECONDS` | `900` | Wartezeit vor einem neuen Versuch nach fehlgeschlagener Erstvorbereitung oder einem periodischen Update. Die Erstvorbereitung bleibt im Container und erzeugt keine schnelle Docker-Neustartschleife. |
| `STEAMCMD_TIMEOUT_SECONDS` | `3600` | Maximale Gesamtlaufzeit eines SteamCMD-Updateversuchs. |
| `VALIDATE_ON_UPDATE` | `false` | `validate` an SteamCMD übergeben. Zur Reparatur, nicht für jeden Normalstart. |
| `START_ON_UPDATE_FAILURE` | `false` | Vorhandene Serverdateien trotz eines nicht zwingenden Updatefehlers starten. Eine fehlende Erstinstallation bleibt gesperrt und wird nach `UPDATE_RETRY_DELAY_SECONDS` erneut versucht. |
| `RESTART_ON_CRASH` | `true` | Unerwartet beendeten Gameserver neu starten. |
| `CRASH_RESTART_DELAY_SECONDS` | `15` | Wartezeit vor einem Crash-Neustart. |
| `MAX_CRASH_RESTARTS` | `3` | Maximale Anzahl aufeinanderfolgender automatischer Crash-Neustarts. |
| `CRASH_RESTART_RESET_SECONDS` | `600` | Setzt den Crash-Zähler nach dieser stabilen Laufzeit zurück; `0` deaktiviert das Zurücksetzen. |

Schlägt die Vorbereitung mit SteamCMD oder Wine fehl, meldet der Supervisor `ERROR` und versucht es nach `UPDATE_RETRY_DELAY_SECONDS` erneut. Konfigurationsfehler müssen vor dem nächsten Start behoben werden.

## Wake-on-Packet

| Variable | Standard | Bedeutung |
|---|---:|---|
| `WAKE_ON_GAME_PORT` | `true` | Im Schlafzustand auf `GAME_PORT` lauschen. |
| `WAKE_ON_QUERY_PORT` | `true` | Im Schlafzustand auf `QUERY_PORT` lauschen. |
| `WAKE_BIND_ADDRESS` | `0.0.0.0` | Lokale IPv4-Adresse des Schlaf-Listeners. |
| `WAKE_SOURCE_POLICY` | `private` | `private`, `allowlist` oder `any`; steuert, welche IPv4-Quellen den Server wecken dürfen. |
| `WAKE_ALLOWED_NETWORKS` | leer | Optionale kommagetrennte IPv4-CIDRs. Ergänzen `private`, sind für `allowlist` erforderlich und bei `any` für die Wake-Entscheidung ohne Wirkung. |
| `WAKE_PACKET_COUNT` | `1` | Benötigte Pakete derselben Quell-IP innerhalb des Zeitfensters. Ein höherer Wert reduziert versehentliche Starts. |
| `WAKE_PACKET_WINDOW_SECONDS` | `5` | Zeitfenster für `WAKE_PACKET_COUNT`. |
| `WAKE_ARM_DELAY_SECONDS` | `5` | Verzögerung nach dem Stop, bevor Wake-Pakete akzeptiert werden; verhindert sofortiges Wiederaufwecken durch alten Traffic. |
| `WAKE_IGNORE_EMPTY_PACKETS` | `true` | UDP-Datagramme ohne Nutzdaten ignorieren. |

Der Listener verbraucht das Paket, das den Start auslöst. Sobald das Spiel läuft, erneut verbinden. Die [Netzwerkanleitung](NETWORKING.de.md#wake-quellrichtlinien) nennt die erlaubten Quellnetze. Die Wake-Regel greift nur im Schlaf.

Für rein manuelles Wecken beide Wake-Port-Optionen auf `false` setzen und `nosctl wake` oder `SIGUSR1` verwenden. Ein Wake-Befehl bricht eine laufende Schlafbestätigung ab. Bei aktivem Spiel merkt er keinen Neustart vor.

## Automatischer Schlaf und Spielererkennung

| Variable | Standard | Bedeutung |
|---|---:|---|
| `AUTO_SLEEP_ENABLED` | `true` | Spiel nach einer Zeit ohne Spieler automatisch beenden. |
| `IDLE_TIMEOUT_SECONDS` | `3600` | Erforderliche ununterbrochene Leerlaufzeit, mindestens 60 Sekunden. |
| `IDLE_CHECK_INTERVAL_SECONDS` | `30` | Abstand der A2S-Abfragen. Eine Lücke von mehr als zwei Intervallen setzt den Leerlauftimer zurück. |
| `MIN_UPTIME_SECONDS` | `900` | Mindestlaufzeit, bevor automatisches Schlafen zulässig ist. |
| `IDLE_MIN_SUCCESSFUL_QUERIES` | `3` | Benötigte aufeinanderfolgende erfolgreiche A2S-Antworten mit null Spielern. |
| `A2S_TIMEOUT_SECONDS` | `2` | Wartezeit für die lokale A2S-Abfrage in Sekunden. Mindestwert `0.1`. |
| `A2S_QUERY_HOST` | automatisch | Leer wählt `127.0.0.1` bei `MULTIHOME=0.0.0.0`, sonst die MultiHome-Adresse. |
| `ALLOW_LOG_ONLY_IDLE` | `false` | Spielerzahl bis zur ersten lesbaren A2S-Antwort aus dem Log schätzen. Fehlende Einträge können die Zahl verfälschen. |

Standardmäßig setzt ein A2S-Fehler den [Leerlauftimer](WAKE-AND-SLEEP.de.md) zurück.

## Ports und Prozess

| Variable | Standard | Bedeutung |
|---|---:|---|
| `GAME_PORT` | `7777` | UDP-Spielport. |
| `QUERY_PORT` | `27015` | UDP-Steam-Query-Port und Quelle der A2S-Spielerzahl. |
| `MULTIHOME` | `0.0.0.0` | Adresse für `-MultiHome`. |
| `SERVER_READY_TIMEOUT_SECONDS` | `300` | Danach gilt ein lebender Prozess als laufend, auch wenn sich die bekannte Ready-Logzeile geändert hat. |
| `SERVER_STOP_TIMEOUT_SECONDS` | `90` | Schonfrist nach SIGINT, bevor eskaliert wird. |
| `EXTRA_SERVER_ARGS` | leer | Zusätzliche Argumente; werden mit Shell-ähnlicher Quotierung zerlegt, aber ohne Shell gestartet. |
| `USE_XVFB` | `true` | Wine mit `xvfb-run -a` auf einem virtuellen Bildschirm starten. |

Beide Ports müssen als UDP veröffentlicht werden. Host- und Containerport sollten identisch bleiben, da `Engine.ini` und Kommandozeile dieselben Werte erhalten.

## Spielkonfiguration

Nicht leere Umgebungsvariablen aktualisieren die passenden Einträge in `Game.ini`. Bei leeren Werten bleiben vorhandene Einstellungen erhalten. Unbekannte Abschnitte, Schlüssel und Kommentare bleiben bestehen.

| Variable | INI-Schlüssel | Zulässige Werte |
|---|---|---|
| `SERVER_NAME` | `ServerSetting.ServerName` | Text |
| `SAVE_NAME` | `ServerSetting.SaveName` | Text |
| `REQUIRE_PASSWORD` | `ServerSetting.NeedPassword` | Boolean |
| `SERVER_PASSWORD` / `_FILE` | `ServerSetting.Password` | Text/Secret-Datei |
| `ADMIN_PASSWORD` / `_FILE` | `ServerSetting.AdminPassword` | Text/Secret-Datei |
| `MAP` | `ServerSetting.OpenMap` | üblicherweise `Map01` oder `Map02` |
| `MAX_PLAYERS` | `ServerSetting.MaxPlayers` | 2–50 |
| `REGION` | `ServerSetting.Region` | z. B. `EU`, `NA`, `AS`, `AF`, `OC`, `SA`, `All` |
| `ZOMBIES_PER_PLAYER` | `ServerSetting.NumOfZombieSpawn` | 25–100 |
| `PVP` | `GameSettings.PVP` | Boolean |
| `ZOMBIE_ATTACK` | `GameSettings.ZombieAttack` | Boolean |
| `ZOMBIE_ATTACK_DAY` | `GameSettings.ZombieAttackDay` | 1–30 |
| `ATTACK_ZOMBIE_NUM` | `GameSettings.AttackZombieNum` | 1–5 |
| `ZOMBIE_NUM` | `GameSettings.ZombieNum` | 1–3 |
| `RUN_ZOMBIE_PERCENT` | `GameSettings.RunZombiePercent` | 0–1 |
| `ZOMBIE_STRENGTH` | `GameSettings.ZombieStreng` | 0–3 |
| `SPECIAL_ZOMBIE` | `GameSettings.SpecialZombie` | Boolean |
| `YEAR_DAYS` | `GameSettings.YearDay` | 1–365 |
| `DAY_LENGTH` | `GameSettings.DayLength` | Das Spiel dokumentiert 45, 90 oder 120 Minuten. Neue Konfigurationen verwenden 120. |
| `PERMADEATH` | `GameSettings.PermanentDead` | Boolean |
| `MATERIAL_AMOUNT` | `GameSettings.MaterialNum` | Ganzzahlige Auswahl 0–3 |
| `ITEM_SPAWN` | `GameSettings.ItemSpawn` | Ganze Tage ≥ 0; 0 deaktiviert den Respawn |
| `VIRUS_FATALITY_RATE` | `GameSettings.VirusFatalityRate` | 0–1 |
| `NOVICE_GIFT_BAG` | `GameSettings.GiftBagForNovices` | Boolean |
| `NPC_ITEM_SPAWN` | `GameSettings.NPCItemSpawn` | Ganze Tage ≥ 1 |

Bei `DAY_LENGTH` übernimmt der Container andere ganze Zahlen von 1 bis 240 mit einer Warnung pro Start. Bleibt die Variable leer, gilt der Wert aus `Game.ini`.

Weitere Einstellungen lassen sich als JSON über `GAME_INI_OVERRIDES` ergänzen.

```env
GAME_INI_OVERRIDES={"ServerSetting":{"FutureSetting":"Value"},"GameSettings":{"AnotherValue":2}}
```

Der Container lehnt Überschreibungen verwalteter Schlüssel wie `Password` oder `AdminPassword` ab. Das gilt auch bei abweichender Großschreibung und bei Unreal-Array-Präfixen (`+`, `.`, `-`, `!`).

Array-Überschreibungen werden in JSON-Reihenfolge nach den manuellen INI-Einträgen angewendet. Manuelle Einträge bleiben bei erneutem Anwenden erhalten.

Abschnitts- und Schlüsselnamen dürfen nicht leer sein. Schlüssel dürfen nicht mit `[`, `;` oder `#` beginnen.

Für `GAME_INI_OVERRIDES_FILE` die Datei zusätzlich in den Container einbinden und für `PUID` lesbar machen.

### Passwörter

Die Passwortdateien aus der [Einrichtung](../README.de.md) bindest du mit der zusätzlichen Compose-Datei ein.

```bash
docker compose -f compose.yaml -f compose.secrets.yaml up -d
```

Leere Passwortvariablen gelten als nicht gesetzt. Leere Passwortdateien werden abgelehnt. Bei aktivierter Passwortpflicht `SERVER_PASSWORD` oder `SERVER_PASSWORD_FILE` setzen oder das vorhandene Passwort in `Game.ini` beibehalten. Fehlt beim ersten Erstellen der Konfiguration ein Admin-Passwort, erzeugt der Container eines und speichert es mit Modus `0600` unter `/data/state/generated-admin-password`.

## Wine und persistente Pfade

| Variable | Standard | Bedeutung |
|---|---:|---|
| `DATA_DIR` | `/data` | Wurzel der persistenten Daten. |
| `SERVER_DIR` | `/data/server` | SteamCMD-Installationsverzeichnis. |
| `SAVED_DIR` | `/data/saved` | Persistentes WRSH-`Saved`-Verzeichnis. |
| `STATE_DIR` | `/data/state` | Persistente Update-, Wine-Versions- und Secret-Marker. |
| `STEAMCMD_DIR` | `/data/steamcmd` | Beschreibbare SteamCMD-Installation. |
| `WINEPREFIX` | `/data/wine` | Persistenter 64-Bit-Wine-Prefix. |
| `RESET_WINEPREFIX` | `false` | Prefix bei diesem Start löschen und neu erzeugen. |
| `RESET_WINEPREFIX_ON_VERSION_CHANGE` | `true` | Prefix bei geänderter Ausgabe von `wine --version` neu erzeugen. Spielstände liegen getrennt und bleiben erhalten. |
| `WINEBOOT_TIMEOUT_SECONDS` | `600` | Zeit zum Anlegen des Wine-Prefixes. Bei Überschreitung beendet der Supervisor die Prozessgruppe und versucht es nach der Wartezeit erneut. |
| `WINEDEBUG` | `-all` | Wine-Debugeinstellung. |
| `PUID` / `PGID` | `1000` | Benutzer- und Gruppen-ID der Laufzeit. |
| `UMASK` | `0027` | Dateirechtemaske der Laufzeit; `Game.ini` wird zusätzlich auf `0600` gesetzt. |
| `FIX_PERMISSIONS` | `true` | Eigentümer einmal je UID/GID-Kombination rekursiv setzen; Marker liegt in `/data`. Akzeptiert dieselben Boolean-Schreibweisen wie die Python-Einstellungen. |

**Lass `DATA_DIR=/data` in den Vorlagen unverändert.** Wenn du den Pfad änderst, musst du im selben Schritt das Ziel des Volumes anpassen. Bei `DATA_DIR=/srv/nos` wäre das `data:/srv/nos`. Ohne diesen Mount gehen Spielstände und lokale Backups beim Neuerstellen des Containers verloren.

Bei eigenen Pfaden müssen die Unterverzeichnisse absolut angegeben werden und unter `DATA_DIR` liegen. Halte `SAVED_DIR` und `SERVER_DIR` getrennt. Der Wine-Prefix darf sich mit keinem Server-, Spielstand-, SteamCMD- oder Statusverzeichnis überschneiden und weder `HOME` noch das Backupverzeichnis `BACKUP_DIR` enthalten.

## Steuerung und Healthcheck

| Variable | Standard | Bedeutung |
|---|---:|---|
| `RUNTIME_DIR` | `/run/nos` | Flüchtiges Laufzeitverzeichnis. Muss absolut sein. |
| `STATE_FILE` | `<RUNTIME_DIR>/state.json` | Absoluter Pfad zur Statusdatei. |
| `CONTROL_SOCKET` | `<RUNTIME_DIR>/control.sock` | Absoluter Pfad zum Unix-Socket. Eine vorhandene reguläre Datei bleibt unangetastet. |
| `NOSCTL_TIMEOUT_SECONDS` | `5` | Maximale Verbindungs- und Lesezeit eines `nosctl`-Aufrufs. Muss eine positive endliche Zahl sein. |
| `HEALTHCHECK_MAX_HEARTBEAT_AGE` | `600` | Maximales Alter des Heartbeats in Sekunden, bevor der Container als ungesund gilt. |

Leere Werte für `STATE_FILE` und `CONTROL_SOCKET` verwenden die Standardpfade. Beide Pfade müssen außerhalb der Server-, Spielstand-, Wine- und SteamCMD-Verzeichnisse liegen. Sie dürfen sich weder gegenseitig noch mit der Wartungssperre, Update- oder Wine-Markern oder der Datei des erzeugten Admin-Passworts überschneiden.

Die [manuellen Befehle](WAKE-AND-SLEEP.de.md#manuell-steuern) verwenden den Steuersocket.

`SLEEPING` gilt als gesund. Bei `ERROR`, `STOPPED`, unbekanntem Zustand, unlesbarer oder ungültiger Statusdatei, ungültiger Heartbeat-Einstellung oder veraltetem Heartbeat schlägt der Healthcheck fehl. Ob UDP-Wake bereit ist, zeigt `wake_armed`.
