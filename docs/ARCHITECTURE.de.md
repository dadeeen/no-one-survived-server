# Architektur

[English](ARCHITECTURE.md) · [Zurück zur README](../README.de.md)

Ein Container betreut einen Spielserver. Im Schlaf läuft nur der Supervisor weiter und lauscht auf den UDP-Ports. Beim Aufwecken gibt er die Ports frei, bevor er den Spielprozess startet. Dafür braucht er keinen Zugriff auf den Docker-Socket.

## Was gehört wohin?

- Der [Supervisor](../src/game_supervisor/supervisor.py) verwaltet die UDP-Ports, die Befehle über den Unix-Socket, die Leerlaufzeit, die Datensperre und die Neustarts nach einem Absturz.
- [No One Survived](../src/nos_server/game.py) kennt die Steam-IDs, die INI-Dateien und den Pfad zu `WRSHServer.exe`. Der [Spielprozess](../src/nos_server/server_process.py) liest die Logs und prüft die Spielerzahl über A2S.
- [SteamCMD](../src/game_supervisor/steamcmd.py), [Wine](../src/game_supervisor/wine.py), [Wine-Prozesssteuerung](../src/game_supervisor/wine_process.py) und [A2S](../src/game_supervisor/a2s.py) lassen sich einzeln nutzen. Ein natives Linux-Spiel kann alle vier weglassen.

Der [Einstiegspunkt](../src/nos_server/supervisor.py) des Images wählt No One Survived. Ein anderes Spiel braucht einen eigenen Einstiegspunkt und eine passende Laufzeit.

## Ein weiteres Spiel anbinden

Das kleinste lauffähige Beispiel ist der [Test mit einem simulierten Linux-Server](../tests/test_native_game.py). Er startet einen echten Kindprozess auf einem lokalen UDP-Port. Der Test lässt einen Spieler während des Speicherns zurückkehren und prüft, dass der Server weiterläuft. Unter Linux mit Python 3.13 kannst du ihn ohne Spieldateien starten.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -p test_native_game.py -v
```

1. Lege in [`SupervisorSettings`](../src/game_supervisor/settings.py) eigene Pfade für Statusdatei, Steuersocket und Wartungssperre fest. `with_environment()` liest die gemeinsamen Optionen ein.
2. Implementiere [`GameAdapter`](../src/game_supervisor/game.py). `wake_ports` liefert die UDP-Ports oder `()` für rein manuelles Wecken. `create_process()` liefert bei jedem Start einen neuen `GameProcess`. Erst dessen `start()` darf den Prozess starten.
3. Gib in `observe_players()` die Spielerzahl als `PlayerSample` zurück. Bei Unsicherheit setzt `PlayerSample(None)` den Leerlauftimer zurück.
4. Über `confirm_sleep()` kann das Spiel einen Stopp ablehnen. Hat es eine Speicher-API, prüfe die Spieler vor und nach dem Speichern. Bei einem Beitritt oder Abbruch gib `False` zurück. Ist unklar, ob gespeichert wurde, löse eine Ausnahme aus. Damit bleiben automatische Versuche für diesen Prozess gesperrt. No One Survived liefert keine solche Speicherbestätigung.
5. `stop()` muss auch nach einem fehlgeschlagenen Start alle Kindprozesse beenden. Ist das ungewiss, muss es einen Fehler melden, damit die Datensperre erhalten bleibt. `close()` schließt die übrigen Ressourcen.

Übergib den Adapter im eigenen Python-Einstiegspunkt an `game_supervisor.supervisor.Supervisor(adapter).run()`. Der gemeinsame Kern importiert keine Spielmodule.

## Spielstände und Updates

SteamCMD installiert den Server unter `/data/server`. `WRSH/Saved` verweist auf `/data/saved`, außerhalb von Installation und Wine-Prefix. Ein vorhandener echter Ordner wird erst nach vollständiger Kopie übernommen. Bei Konflikten bleibt er [separat erhalten](TROUBLESHOOTING.de.md).

Installation, Spielbetrieb, [Backup und Restore](BACKUP-RESTORE.de.md) teilen sich eine Sperre. Vor jedem Start wendet `configure()` die Einstellungen erneut an, auch nach einer Wiederherstellung.
