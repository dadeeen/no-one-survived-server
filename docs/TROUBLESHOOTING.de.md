# Fehlerbehebung

[English](TROUBLESHOOTING.md) · [Zurück zur README](../README.de.md)

Für die meisten Fälle reichen der aktuelle Status und die letzten Logzeilen.

```bash
docker exec no-one-survived nosctl status
docker logs --tail 100 no-one-survived
```

## Der Container ist gesund, aber der Server ist unsichtbar

`SLEEPING` ist ein normaler Zustand. Starte das Spiel mit `docker exec no-one-survived nosctl wake`. Warte auf `RUNNING` oder `IDLE` und versuche die Verbindung erneut.

## Manuelles Wecken klappt, ein Verbindungsversuch aber nicht

1. Prüfe bei `SLEEPING` die Felder `wake_armed` und `wake_ports`. Kurz nach dem Stopp läuft eventuell noch die Wartezeit. Sind beide Wake-Ports deaktiviert, hilft nur manuelles Wecken.
2. Vergleiche `docker port no-one-survived` mit `GAME_PORT` und `QUERY_PORT`. Beide brauchen UDP und passende Firewallregeln.
3. Vergleiche die [erlaubten Quellnetze](NETWORKING.de.md#wake-quellrichtlinien) mit der IP, die nach NAT oder VPN im Container ankommt. Sende genügend Pakete für `WAKE_PACKET_COUNT`. Im Log erscheinen nur angenommene Anfragen.

## Der Server wacht gleich wieder auf

Steam-Favoriten und Monitoring können den Query-Port regelmäßig abfragen. Die Zeile `[wake] Accepted wake packet` zeigt Quelle und Zielport. Teste eine längere Pause mit `WAKE_ARM_DELAY_SECONDS=15` oder erhöhe `WAKE_PACKET_COUNT` auf `2`.

## Der leere Server schläft nie ein

Prüfe `players`, `a2s_ok`, `a2s_error` und `state_since`. Bei einem Abfragefehler beginnt die [Leerlaufzeit](WAKE-AND-SLEEP.de.md) von vorn. Kontrolliere die Adresse und den UDP-Port der A2S-Abfrage.

## SteamCMD meldet einen Fehler

Prüfe die SteamCMD-Ausgabe, freien Speicherplatz und die Internetverbindung. Bei einer beschädigten Installation hilft oft ein Update mit `VALIDATE_ON_UPDATE=true`. Setze die Option danach zurück. `START_ON_UPDATE_FAILURE=true` erlaubt den Start mit vorhandenen Dateien, wenn ein Update scheitert. Die Erstinstallation muss erfolgreich sein.

## Wine startet nach einem Imagewechsel nicht

Mit `RESET_WINEPREFIX=true` erzeugt der Container den Prefix beim nächsten Start neu. Entferne die Option danach wieder. Die Spielstände liegen getrennt unter `/data/saved`.

## Fehler bei den Dateirechten

```bash
docker exec no-one-survived id nos
docker exec no-one-survived ls -ldn /data /data/saved
```

Vergleiche die numerischen IDs mit `PUID` und `PGID`. Wenn die IDs stimmen, aber die Dateien im Volume dem falschen Benutzer gehören, entferne den zugehörigen Marker `/data/.ownership-*` und erstelle den Container neu.

## Das Spiel stürzt wiederholt ab

Bei `recovery_required=true` wartet der Supervisor auf einen manuellen Start. Prüfe Spielupdates, Wine-Version, `Game.ini` und freien Arbeitsspeicher. Mit diesen Befehlen sicherst du das Containerlog und findest die Spiellogs.

```bash
docker logs no-one-survived > nos-container.log 2>&1
docker exec no-one-survived find /data/saved/Logs -maxdepth 1 -type f -printf '%f\n'
```

Entferne private Angaben aus den Logs, bevor du sie weitergibst. Nach der Korrektur startet `nosctl wake` das Spiel erneut.

## Es gibt zwei Saved-Ordner

Enthält `/data/saved` bereits Daten, legt der Supervisor einen zusätzlichen echten `WRSH/Saved`-Ordner unter `/data/state/orphaned-server-saved-<suffix>` ab. Vergleiche die Spielstände und [sichere sie](BACKUP-RESTORE.de.md), bevor du etwas löschst.
