# Lokal testen

[English](LOCAL-CI.md) · [Zurück zur README](../README.de.md)

## Änderungen im Arbeitsverzeichnis

Unter Linux mit Python 3.13, den [Entwicklungswerkzeugen](../requirements-dev.txt) und Bash kannst du deine Änderungen direkt prüfen. Starte die Tests als normaler Benutzer im Projektverzeichnis.

```bash
make check
```

Das [Makefile](../Makefile) führt Ruff, mypy, die Python- und Shell-Tests sowie `compileall` aus. Der [simulierte Linux-Server](../tests/test_native_game.py) prüft dabei den Wechsel zwischen Listener und Spiel auf einem lokalen UDP-Port. Dafür brauchst du weder Wine noch einen Spieledownload.

## Letzten Commit mit Docker prüfen

[run-local-ci.ps1](../scripts/run-local-ci.ps1) legt einen temporären Git-Worktree für **`HEAD`** an. Lokale Änderungen und neue Dateien außerhalb dieses Commits fehlen in diesem Lauf. Du brauchst PowerShell 7, Git und Docker mit Linux-Containern, Buildx und Compose v2.

```powershell
pwsh -NoProfile -File ./scripts/run-local-ci.ps1
```

Das Skript prüft Python und Shell, wertet die Compose- und Portainer-Vorlagen aus und baut das AMD64-Image. Der Smoke-Test lädt den Supervisor, startet SteamCMD und legt unter Xvfb einen Wine-Prefix an. Das Image bleibt als `no-one-survived-server:ci` erhalten.

## Mit dem echten Spielserver testen

```powershell
pwsh -NoProfile -File ./scripts/run-local-ci.ps1 -NoCache -FullRuntime
```

Dieser Lauf lädt mehrere Gigabyte in ein eigenes Docker-Volume. Er weckt den Server zuerst über den Query-Port und wartet auf eine A2S-Antwort. Nach einer Minute ohne Spieler muss der Server selbst einschlafen und beide Ports erneut belegen. Der zweite Start läuft über den Spielport. Nach einer weiteren A2S-Antwort beendet `nosctl sleep` die Sitzung. Der Test wartet erneut auf beide UDP-Ports. Die veröffentlichten Ports sind an `127.0.0.1` gebunden. Der Test umfasst keinen Beitritt mit einem Spielclient.

| Schalter | Wirkung |
|---|---|
| `-NoCache` | Image ohne Docker-Layer-Cache bauen. |
| `-Integration` | Spielserver installieren, wecken und stoppen. |
| `-FullRuntime` | Beide Wake-Ports, A2S, automatischen und manuellen Schlaf prüfen. |
| `-Audit` | Python-Entwicklungswerkzeuge mit `pip-audit` prüfen. |
| `-KeepWorktree` | Temporären Worktree zur Fehlersuche behalten. |

## Was auf GitHub passiert

Der [Publish-Workflow](../.github/workflows/publish.yml) baut und scannt das Image vor dem Push zu GHCR. Ein Git-Tag wie `v0.1.7` ergibt den Image-Tag `0.1.7`. Für stabile Versionen kann der Workflow außerdem `latest` und den Tag der Versionsreihe aktualisieren. Beim Tag-Push legt er ein GitHub-Release mit einem Link zum [Changelog](../CHANGELOG.md) des Commits an. Ein manueller Lauf auf einem Branch veröffentlicht ein Image mit SHA-Tag.

Die [Trivy-Prüfung](../scripts/check-image-vulnerabilities.sh) setzt einen Scan der Debian-Pakete voraus. Sie blockiert die Veröffentlichung bei HIGH- oder CRITICAL-Funden mit verfügbarem Fix. Bewerte CRITICAL-Funde ohne Fix manuell. Das Protokoll zählt die betroffenen Pakete je Sicherheitsmeldung und nennt jede erkannte CVE- oder GHSA-Kennung nur einmal pro Nachricht. Der vollständige Bericht bleibt auf dem Runner.
