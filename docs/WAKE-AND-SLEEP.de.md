# Wake-on-Packet und automatischer Schlaf

[English](WAKE-AND-SLEEP.md) · [Zurück zur README](../README.de.md)

## Zustandsmodell

```text
PREPARING -> SLEEPING -> STARTING -> RUNNING -> IDLE -> STOPPING -> SLEEPING
                  ^          |          |          |
                  |          +-- Crash -+          +-- Timeout
                  +------------- UDP/manuelles Wake
```

Im Zustand `SLEEPING` bleibt der Container aktiv; nur Wine und der Gameserver sind beendet. Dadurch ist kein Zugriff auf den Docker-Socket nötig und derselbe Container kann die veröffentlichten UDP-Ports als Wake-Listener belegen.

## Übergabe der Ports

1. Der Listener bindet die ausgewählten UDP-Ports.
2. Leere Pakete und durch `WAKE_SOURCE_POLICY` abgewiesene Quellen werden ignoriert.
3. Pakete werden je Quell-IP innerhalb von `WAKE_PACKET_WINDOW_SECONDS` gezählt.
4. Nach `WAKE_PACKET_COUNT` schließt der Listener alle Sockets.
5. Der Supervisor startet Wine und `WRSHServer.exe`; diese binden anschließend dieselben Ports.

UDP besitzt keinen übertragbaren Verbindungszustand. Das Wake-Paket kann nicht an einen noch nicht laufenden Prozess weitergereicht werden. Der erste Join-/Query-Versuch läuft daher erwartungsgemäß in einen Timeout. Nach dem Start erneut versuchen.

## Wahl des Schwellenwerts

`WAKE_PACKET_COUNT=1` reagiert am schnellsten und ist hinter LAN-/VPN-Firewalls normalerweise passend. Bei nicht vertrauenswürdiger Erreichbarkeit und zufälligen Scans kann `2` oder `3` ungewollte Starts reduzieren.

Gezählt wird je Quell-IP, nicht global. Pakete verschiedener Quellen werden nicht kombiniert.

## Wake-Quellrichtlinie

`WAKE_SOURCE_POLICY` entscheidet anhand der Quelladresse, die der Container sieht, ob ein Paket den Server wecken darf. Für LAN, geroutete VPNs oder öffentliches Wake die passende Einstellung in der [Netzwerkanleitung](NETWORKING.de.md#wake-quellrichtlinien) wählen.

## Leerlaufentscheidung

Der Supervisor sendet A2S_INFO an den lokalen Steam-Query-Port. Der Leerlauftimer startet nur nach einer erfolgreichen Antwort mit null Spielern. Folgendes setzt ihn zurück:

- mindestens ein Spieler;
- A2S-Timeout, ungültige Antwort oder Antwort eines anderen Spiels;
- Beenden des Serverprozesses;
- manueller Stop.

Vor dem Schlafen müssen erfüllt sein:

- `MIN_UPTIME_SECONDS` ist abgelaufen;
- `IDLE_TIMEOUT_SECONDS` lang durchgehend null Spieler;
- mindestens `IDLE_MIN_SUCCESSFUL_QUERIES` erfolgreiche Null-Spieler-Antworten in Folge.

Diese ausfallsichere Strategie lässt den Server lieber weiterlaufen, als verbundene Spieler zu trennen.

## Manuelle Steuerung

```bash
docker exec no-one-survived nosctl wake
docker exec no-one-survived nosctl sleep
```

`nosctl sleep` ist ein administrativ erzwungener Schlafbefehl und blockiert nicht bei verbundenen Spielern. Vorher `nosctl status` prüfen.

## Zusammenspiel mit Updates

Fehlgeschlagene oder abgebrochene Updates hinterlassen eine dauerhafte Markierung. Mit `START_ON_UPDATE_FAILURE=false` muss vor dem nächsten Start ein Reparaturupdate erfolgreich sein, auch bei `UPDATE_ON_WAKE=false` oder nach einem Containerneustart. SteamCMD und Wine-Initialisierung reagieren auf das Herunterfahren; ein stiller Unterprozess verhindert keine Heartbeats.

Auch ein fehlgeschlagener Heartbeat oder Fehler beim Einrichten des Prozesses löst die Bereinigung der Unterprozesse aus. Schlägt das Veröffentlichen der Spiel-PID fehl, stoppt der Supervisor das Spiel unter Beibehaltung der Datensperre. Scheitert das Stoppen, bleiben Prozessreferenz und Sperre für einen weiteren Bereinigungsversuch erhalten. Auch bei fehlgeschlagenem Start des Ausgabethreads werden die anschließenden Wine-Abschaltprüfungen ausgeführt.

Updates, Initialisierung und die gesamte Laufzeit des Spiels verwenden dieselbe Datensperre wie `nos-backup` und `nos-restore`. Ein Wake wartet auf laufende Wartung; periodische Updates werden währenddessen verschoben. Die Datei `/data/.nos-maintenance.lock` nicht löschen, solange der Container oder ein Hilfsprogramm auf das Volume zugreift.

Während der Wartezeit vor einem neuen Startversuch sind Backup und Restore möglich. `nosctl sleep` bricht den ausstehenden Start ab. Beim nächsten Start gelten die konfigurierten Einstellungen und Ports auch für wiederhergestellte INI-Dateien.

Bei ausgeschöpftem `MAX_CRASH_RESTARTS` oder `RESTART_ON_CRASH=false` bleibt der Supervisor im Zustand `ERROR` aktiv und der Healthcheck schlägt fehl. UDP und die Docker-Neustartrichtlinie starten das Spiel dann nicht erneut. `nosctl wake` oder `SIGUSR1` erlaubt einen neuen Start mit zurückgesetztem Crash-Zähler. Ein bewusst ausgelöster Containerneustart setzt den Zähler ebenfalls zurück.

Empfehlung:

```env
UPDATE_ON_CONTAINER_START=true
UPDATE_ON_WAKE=false
UPDATE_INTERVAL_SECONDS=0
```

Damit wird der Server beim Containerstart aktualisiert und spätere Wake-Vorgänge bleiben schnell. Ein Updateintervall größer null führt SteamCMD im Schlafzustand aus. Ungültige und laut Host-Uhr in der Zukunft liegende Zeitstempel werden bei der Updateplanung ignoriert. `UPDATE_ON_WAKE=true` verbessert die Versionssicherheit, kann aber jeden Wake deutlich verlängern.
