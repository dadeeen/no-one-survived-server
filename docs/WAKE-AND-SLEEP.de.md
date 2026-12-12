# Aufwecken und automatischer Schlaf

[English](WAKE-AND-SLEEP.md) · [Zurück zur README](../README.de.md) · [Konfiguration](CONFIGURATION.de.md)

## Warum muss ich mich zweimal verbinden?

Im Schlaf wartet der Supervisor auf UDP-Pakete an den Spiel- und Query-Ports. Nach dem ersten erlaubten Paket gibt er beide Ports frei und startet Wine und `WRSHServer.exe`. Das Paket erreicht das Spiel selbst also nicht mehr. Warte, bis `nosctl status` den Zustand `RUNNING` oder `IDLE` meldet, und verbinde dich erneut.

Nach einem Stopp wartet der Supervisor standardmäßig fünf Sekunden, damit verspätete Pakete den Server nicht sofort wieder wecken. In dieser Zeit zeigt der Status bereits `SLEEPING`. Erst bei `"wake_armed": true` lauscht er auf allen ausgewählten Ports.

- Die [Wake-Quellrichtlinie](NETWORKING.de.md#wake-quellrichtlinien) prüft die IPv4-Adresse, die der Container sieht.
- Leere Pakete zählen bei `WAKE_IGNORE_EMPTY_PACKETS=true` nicht.
- Mit `WAKE_PACKET_COUNT=2` braucht es zwei Pakete derselben Quell-IP innerhalb von `WAKE_PACKET_WINDOW_SECONDS` (standardmäßig fünf Sekunden). Das hilft gegen einzelne zufällige Anfragen.

## Wann schläft der Server ein?

Alle 30 Sekunden fragt der Supervisor über den lokalen Steam-Query-Port die Spielerzahl ab. `IDLE` bedeutet, dass der Server leer ist und weiterläuft. Mit den Standardwerten müssen alle drei Bedingungen erfüllt sein.

| Bedingung | Standard |
|---|---|
| Mindestlaufzeit seit dem Start | 15 Minuten |
| Durchgehend leer seit der ersten Nullmeldung | 60 Minuten |
| Erfolgreiche A2S-Abfragen mit null Spielern in Folge | mindestens 3 |

Kommt ein Spieler zurück, beginnt die Wartezeit von vorn. Das gilt auch bei einem Timeout, einer ungültigen Antwort, einer fremden Spiel-ID oder einer Abfragelücke von mehr als zwei Intervallen.

`ALLOW_LOG_ONLY_IDLE=true` erlaubt vor der ersten auswertbaren A2S-Antwort eine Schätzung anhand der Beitritte und Abgänge im Log. Dann entfällt die Mindestzahl erfolgreicher Abfragen. Fehlende Logzeilen können zu einem falschen Spielerstand führen. Die erste lesbare A2S-Antwort beendet diese Ausnahme bis zum nächsten Spielstart, selbst wenn sie von einem anderen Spiel stammt.

## Manuell steuern

```bash
docker exec no-one-survived nosctl status
docker exec no-one-survived nosctl wake
docker exec no-one-survived nosctl sleep
```

`nosctl wake` funktioniert auch während der Wartezeit nach einem Stopp. Für rein manuelles Wecken setze `WAKE_ON_GAME_PORT` und `WAKE_ON_QUERY_PORT` auf `false`. Dann bleibt `wake_armed` aus.

**`nosctl sleep` beendet auch eine laufende Partie.** Warte, bis alle Spieler die Welt verlassen haben. No One Survived bestätigt dem Supervisor keinen abgeschlossenen Speichervorgang. Bei einem ausstehenden Start bricht `sleep` den Start ab. Die Signale `SIGUSR1` und `SIGUSR2` entsprechen `wake` und `sleep`.

## Updates, Wartung und Abstürze

Die Vorlage aktualisiert das Spiel beim Containerstart. `UPDATE_ON_WAKE=true` führt SteamCMD vor jedem Start des Spielprozesses aus. `UPDATE_INTERVAL_SECONDS` größer als null plant Updates im Schlaf. Nach einem abgebrochenen Update verlangt der Supervisor standardmäßig eine erfolgreiche Reparatur, auch bei `UPDATE_ON_WAKE=false`.

Ein Start wartet auf laufende [Backups und Wiederherstellungen](BACKUP-RESTORE.de.md). Regelmäßige Updates verschieben sich während der Wartung. Lass die gemeinsame Sperrdatei `/data/.nos-maintenance.lock` im Volume liegen.

Sind die automatischen Neustarts ausgeschöpft oder deaktiviert, bleibt der Supervisor nach einem Absturz in `ERROR` mit `recovery_required=true`. Der Healthcheck schlägt fehl und UDP-Wake bleibt aus. Prüfe die Logs und starte das Spiel mit `nosctl wake` erneut. Dabei wird der Absturzzähler zurückgesetzt.
