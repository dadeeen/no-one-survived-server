# Sicherung und Wiederherstellung

[English](BACKUP-RESTORE.md) · [Zurück zur README](../README.de.md)

Deine Spielstände und die INI-Dateien liegen in `SAVED_DIR` (standardmäßig `/data/saved`). Bewahre die Archive vertraulich auf, denn `Game.ini` kann Passwörter enthalten.

## Konsistente Sicherung

Warte, bis alle Spieler die Welt verlassen haben. `nosctl sleep` beendet auch eine laufende Partie. Lass den Container für das Backup weiterlaufen.

```bash
docker exec no-one-survived nosctl status
docker exec no-one-survived nosctl sleep
```

Sobald `nosctl status` den Zustand `SLEEPING` meldet, kannst du das Backup erstellen.

```bash
docker exec no-one-survived nos-backup
```

Das Backup-Hilfsprogramm legt Root-Rechte automatisch ab und sichert das konfigurierte `SAVED_DIR`. Backup-Archive und neu angelegte Backup-Verzeichnisse sind bereits bei der Erstellung privat (`0600` bzw. `0700`), auch bei Aufruf über `docker exec`. Standardziel ist `/data/backups`; fünf Archive werden aufbewahrt. `KEEP_BACKUPS` oder `BACKUP_DIR` können bei Bedarf über `docker exec --env` überschrieben werden. `KEEP_BACKUPS=0` deaktiviert die Aufbewahrungsbereinigung und behält alle Archive.

Kopiere die Archive zusätzlich auf ein NAS oder einen anderen Rechner, damit sie bei einem Ausfall des Hosts verfügbar bleiben.

## Wiederherstellung

1. Den Container weiterlaufen lassen, den Gameserverprozess in den Zustand `SLEEPING` versetzen und dies mit `nosctl status` prüfen.
2. Wake-Anforderungen warten automatisch auf laufende Wartung. Meldet das Hilfsprogramm `data is busy`, nach dem Ende des Spiels oder Updates erneut versuchen.
3. Das gewählte Archiv für den Container lesbar ablegen.
4. Ersetze den Beispieldateinamen durch den Namen deines Archivs.

   ```bash
   docker exec no-one-survived nos-restore /data/backups/saved-YYYY-MM-DD_HH-MM-SS.ABC123.tar.gz
   ```

Beide Hilfsprogramme legen Root-Rechte ab und verwenden die konfigurierte Containeridentität. Sie halten während der gesamten Wartung eine exklusive Datensperre. Ein laufendes Spiel, Update oder anderes Hilfsprogramm führt zum Abbruch mit `data is busy`; dabei werden keine Spielstände verändert. Lege `BACKUP_DIR` außerhalb von `SAVED_DIR` und `WINEPREFIX` ab. Beim Zurücksetzen des Wine-Prefixes wird dessen Inhalt gelöscht. Eindeutige Archivnamen erhalten auch mehrere Backups innerhalb derselben Sekunde.

Backups lehnen symbolische Links und Spezialdateien ab, bevor ein Archiv erstellt oder ein älteres Backup gelöscht wird. Reguläre Dateien mit Hardlinks werden unabhängig voneinander gespeichert, damit das Archiv sicher wiederhergestellt werden kann.

Vor dem Austausch prüft `nos-restore` das gesamte Archiv und entpackt es in ein privates Verzeichnis (`umask 0077`). Es lehnt Pfade außerhalb von `saved/`, Links und Spezialdateien ab.

Ein eigenes Spielstand-Volume an einem übergeordneten Verzeichnis wie `/data/world-volume` einhängen und `SAVED_DIR=/data/world-volume/saved` setzen. Beim Restore muss dieses Unterverzeichnis umbenannt werden können. Beim Umzug vorhandene Spielstände sichern und vor dem Containerstart im Unterverzeichnis ablegen.

### Wo liegen die bisherigen Spielstände nach einem Abbruch?

Beim Austausch benennt `nos-restore` den bisherigen Spielstandordner um. Er liegt neben `SAVED_DIR` und heißt beim Standardpfad `/data/saved.before-restore.<timestamp>.<suffix>`. Scheitert der Austausch oder wird er durch `SIGHUP`, `SIGINT` oder `SIGTERM` unterbrochen, versucht das Skript, den bisherigen Ordner wieder unter `SAVED_DIR` einzusetzen. Schlägt das fehl, nennt die Fehlermeldung den Pfad der erhaltenen Daten.

Nach `SIGKILL` oder einem Host-Absturz kann die automatische Rücknahme ausbleiben. Vor dem nächsten Aufwecken `SAVED_DIR` und dessen übergeordnetes Verzeichnis auf den erhaltenen Spielstandordner prüfen.
