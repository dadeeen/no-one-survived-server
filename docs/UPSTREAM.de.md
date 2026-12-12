# Spieleinstellungen und Paketquellen

[English](UPSTREAM.md) · [Zurück zur README](../README.de.md)

## No One Survived

Die beiden Steam-IDs haben unterschiedliche Aufgaben. SteamCMD lädt den Dedicated Server herunter. Der laufende Prozess erhält die ID des Spiels. Die Werte findest du in den [Einstellungen](../src/nos_server/settings.py) und im [Startbefehl](../src/nos_server/server_process.py).

| Einstellung | Wert |
|---|---|
| SteamCMD | `2329680` |
| `SteamAppId` (Wine) | `1963370` |
| EXE | `WRSH/Binaries/Win64/WRSHServer.exe` |
| Startargumente | `WRSH -server -stdout -FullStdOutLogOutput` |
| UDP | `7777` (Game), `27015` (Query) |
| `WINEARCH` | `win64` |

Als Vorlage dienten die Einstellungen von [CubeCoders AMP](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survived.kvp) ([Ports](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survivedports.json), [Updates](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survivedupdates.json), [Meta](https://github.com/CubeCoders/AMPTemplates/blob/main/no-one-survivedmetaconfig.json)). Das Image läuft eigenständig.

## Was steckt im Image?

Das [Dockerfile](../Dockerfile) verwendet `debian:trixie-slim`, die stabilen Wine-11-Pakete von [WineHQ](https://dl.winehq.org/wine-builds/debian/) und [SteamCMD](https://developer.valvesoftware.com/wiki/SteamCMD) von Valve. Bei Problemen nach einem Update kannst du die Wine-Paketversion und die SHA-256-Prüfsumme des ursprünglichen SteamCMD-Archivs direkt auslesen.

```bash
docker exec no-one-survived cat /usr/local/share/nos/wine-package-version
docker exec no-one-survived cat /usr/local/share/nos/steamcmd-bootstrap-sha256
```

Der [Release-Workflow](../.github/workflows/publish.yml) legt den Debian-Digest und die Wine-Paketversion für den Build fest. Die SteamCMD-Prüfsumme wird beim Download erfasst. SteamCMD aktualisiert sich beim Start selbst. Auch die über APT installierten Pakete können sich zwischen Builds ändern.
