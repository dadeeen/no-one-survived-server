# Contributing / Mitwirken

## English

Describe the problem and how to reproduce it. For changes to wake, sleep, process handling or deployment defaults, include a regression test. Keep the English and German guides in sync.

Run `make check` on Linux with Python 3.13 to test your working tree. The [Docker checks](docs/LOCAL-CI.md) use the last commit. For changes to Wine, SteamCMD or the server lifecycle, mention whether you also ran `-FullRuntime`.

Keep passwords, Steam credentials, game files, saves, Wine prefixes and test output out of commits. Remove private details from logs before sharing them.

## Deutsch

Beschreibe das Problem und wie es sich nachstellen lässt. Ergänze bei Änderungen am Aufwecken, Einschlafen, an der Prozesssteuerung oder den Standardwerten einen Regressionstest. Halte die deutsche und die englische Anleitung auf demselben Stand.

Mit `make check` unter Linux und Python 3.13 prüfst du dein Arbeitsverzeichnis. Die [Docker-Tests](docs/LOCAL-CI.de.md) verwenden den letzten Commit. Erwähne bei Änderungen an Wine, SteamCMD oder dem Serverbetrieb, ob du auch `-FullRuntime` ausgeführt hast.

Lass Passwörter, Steam-Zugangsdaten, Spieldateien, Spielstände, Wine-Prefixe und Testausgaben aus dem Commit. Entferne private Angaben aus Logs, bevor du sie teilst.
