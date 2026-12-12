# Sicherheitsrichtlinie

[English](SECURITY.md)

## Sicherheitslücke melden

Nutze die private Schwachstellenmeldung unter **Security → Report a vulnerability**. Lege kein öffentliches Issue mit Details zu einer Sicherheitslücke an.

Ist die private Meldung nicht verfügbar, darf ein öffentliches Issue ausschließlich dazu dienen, nach einem privaten Kontaktweg zu fragen. Technische Details, Proof-of-Concept-Material und sensible Daten gehören nicht in dieses Issue.

Nimm niemals Passwörter, Zugriffstoken, private Schlüssel, Spielstände oder ungeschwärzte private Netzwerkinformationen in einen Bericht auf.

## Unterstützte Versionen

Sicherheitskorrekturen gibt es für den Standardbranch und die neueste veröffentlichte Image-Version.

## Container absichern

- Verwende Docker-Secrets oder `_FILE`-Variablen für Passwörter.
- Wähle `WAKE_SOURCE_POLICY=private` oder begrenze die Quellnetze über `allowlist`.
- Lass den Docker-Socket auf dem Host und deaktiviere den privilegierten Modus.
- Lege die Image-Version über einen vollständigen Versions-Tag oder Digest fest.
- Bewahre [Sicherungen](docs/BACKUP-RESTORE.de.md) von `/data/saved` außerhalb des Hosts auf und teste die Wiederherstellung.
