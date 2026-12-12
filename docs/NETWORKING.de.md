# Netzwerk und Wake-Sicherheit

[English](NETWORKING.md) · [Zurück zur README](../README.de.md)

Für eine Runde im Heimnetz reicht die LAN-Adresse des Docker-Hosts. Wer über ein VPN spielt, kann meist dieselbe Adresse verwenden. Die automatische Serversuche erreicht geroutete Netze oft nicht. Probiere dann die Direktverbindung oder einen Steam-Favoriten.

## Erforderliche Ports

| Zweck | Protokoll | Standard |
|---|---|---:|
| Spielverkehr und Wake | UDP | 7777 |
| Steam-Query, Spielerzahl und Wake | UDP | 27015 |

Verwende auf dem Host und im Container dieselben Portnummern. Compose übernimmt `GAME_PORT` und `QUERY_PORT` für beide Seiten. Auch Werte aus der Shell oder aus `--env-file` gelten für beide. Die übrigen Spieleinstellungen liest der Container aus `.env`.

```yaml
ports:
  - "7777:7777/udp"
  - "27015:27015/udp"
```

Beide UDP-Ports müssen in Host-, LXC-/VM- und vorgeschalteten Firewalls für die Netze erlaubt sein, die sich verbinden sollen. Dieses Projekt benötigt keinen TCP-Port.

## Welche Netze dürfen den Server wecken?

```env
WAKE_SOURCE_POLICY=private
WAKE_ALLOWED_NETWORKS=
```

Mit `private` akzeptiert der Listener folgende IPv4-Bereiche.

- `10.0.0.0/8`
- `172.16.0.0/12`
- `192.168.0.0/16`
- `100.64.0.0/10` für Overlay-/CGNAT-artige Adressierung wie Tailscale
- `127.0.0.0/8` für lokale Tests

Damit funktionieren die meisten Heimnetze, Docker-Bridge-Netze, Site-to-Site-VPNs und Overlay-VPNs ohne individuelle CIDR-Konfiguration. Öffentliche IPv4-Quellen werden standardmäßig abgewiesen.

## Wake-Quellrichtlinien

| Richtlinie | Verhalten | Typischer Einsatz |
|---|---|---|
| `private` | Eingebaute private Bereiche plus optionale `WAKE_ALLOWED_NETWORKS` | Empfohlener Standard für LAN/VPN |
| `allowlist` | Nur ausdrücklich eingetragene CIDRs; eine leere Liste wird abgelehnt | Strenge Installationen oder ungewöhnliche Routing-Netze |
| `any` | Jede IPv4-Quelle, die den UDP-Port erreicht, darf wecken | Bewusst öffentlich erreichbare Server |

### Zusätzliches geroutetes Netz erlauben

Bei `private` ergänzt `WAKE_ALLOWED_NETWORKS` die eingebauten Bereiche:

```env
WAKE_SOURCE_POLICY=private
WAKE_ALLOWED_NETWORKS=198.51.100.0/24
```

Der Dokumentationsbereich ist nur ein Beispiel. Einzutragen ist das Quellnetz, das der Container tatsächlich sieht.

### Strikte Allowlist

```env
WAKE_SOURCE_POLICY=allowlist
WAKE_ALLOWED_NETWORKS=192.168.10.0/24,10.50.0.0/24
```

Trage jedes erlaubte Quellnetz ein, auch für Loopback und private Netze.

### Öffentliches Wake

```env
WAKE_SOURCE_POLICY=any
WAKE_PACKET_COUNT=2
```

Nur verwenden, wenn öffentliches Aufwecken beabsichtigt ist. Internet-Scanner, Monitoring und Steam-Abfragen können den Server sonst starten. Ein höherer `WAKE_PACKET_COUNT` reduziert versehentliches Wecken, ersetzt aber keine Zugriffskontrolle.

## LAN

Die Verbindung erfolgt über die LAN-Adresse des Docker-Hosts, der VM oder des LXC, zum Beispiel:

```text
192.168.10.50:7777
```

Die Standardrichtlinie `private` akzeptiert das Wake-Paket. Das erste Paket startet den Server nur; nach dem Wechsel zu `RUNNING` oder `IDLE` erneut verbinden:

```bash
docker exec no-one-survived nosctl status
```

## Geroutete VPNs

Prüfe bei einer Verbindung über WireGuard oder Tailscale die folgenden Punkte.

- Client- und Servernetze überschneiden sich nicht;
- Hin- und Rückroute zwischen Client- und Servernetz bestehen;
- Firewalls erlauben UDP 7777 und 27015;
- die vom Container gesehene Quelladresse ist durch die Wake-Richtlinie erlaubt.

Entfernte RFC1918-LANs und der Tailscale-Bereich `100.64.0.0/10` funktionieren mit dem Standard `private`. Ein abweichender nicht privater Tunnelbereich kann über `WAKE_ALLOWED_NETWORKS` ergänzt werden.

Direkt-IP oder Steam-Favorit verwenden. Layer-2-Broadcast-Erkennung wird durch ein geroutetes VPN normalerweise nicht weitergeleitet.

## Öffentliche IPv4-Erreichbarkeit

Für eine gewöhnliche öffentliche IPv4-Installation müssen Router/NAT und Firewalls beide UDP-Ports weiterleiten. Sollen beliebige Internet-Clients den Server wecken dürfen, muss dies ausdrücklich aktiviert werden:

```env
WAKE_SOURCE_POLICY=any
```

`allowlist` ist strenger, aber für Spieler mit wechselnden öffentlichen IP-Adressen oft unpraktisch.

## DS-Lite und CGNAT

DS-Lite und CGNAT verhindern normalerweise unaufgeforderte eingehende öffentliche IPv4-Portfreigaben. Nicht betroffen sind:

- Clients im selben LAN;
- Verkehr über einen bereits aufgebauten Site-to-Site-VPN-Tunnel;
- von innen aufgebaute Overlay-Netze wie Tailscale;
- ein VPN oder Relay auf einem öffentlich erreichbaren VPS.

Der Wake-Listener unterstützt IPv4. Ein Relay ist im Image nicht enthalten.

## Zugriff auf das laufende Spiel

`WAKE_SOURCE_POLICY` gilt nur im Schlaf. Sobald jemand den Server geweckt hat, können auch andere Clients das Spiel erreichen. Begrenze den Zugang über die Portbindungen, Router- und Firewallregeln, VPN-Zugriffsrechte und das Serverpasswort.

## Gesehene Quelladresse prüfen

Nach einem Wake-Test die Logs kontrollieren:

```text
[wake] Accepted wake packet from 192.168.20.25:54321 -> UDP/27015
```

Falls NAT oder ein Proxy die Quelladresse umschreibt, muss das übersetzte Netz statt des ursprünglichen Clientnetzes erlaubt werden.

## Befehle zur Fehlersuche

```bash
ss -lunp | grep -E ':(7777|27015)\b'
docker port no-one-survived
docker logs --tail 200 no-one-survived
```

Bei `SLEEPING` und `wake_armed=true` lauscht der Python-Prozess auf den ausgewählten Ports. Im laufenden Spiel übernimmt Wine mit `WRSHServer.exe` die Ports. Auf dem Host zeigt `ss` je nach Docker-Netzwerk nur die Portweiterleitung oder gar keinen eigenen Prozess an.
