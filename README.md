# Node-RED Overlay für Enigma2

**Daten aus Node-RED als Einblendung auf dem Fernseher – für VU+ und andere Enigma2-Receiver.**
*Show Node-RED data as an on-screen overlay on your TV – for VU+ and other Enigma2 receivers.* → [English below](#english)

Türklingel, Waschmaschine fertig, Raumtemperatur, Wetterdaten: Das Plugin blendet Texte und Messwerte in einer blauen, halbtransparenten Box mit runden Ecken unten rechts über das laufende Fernsehbild ein. Das Programm läuft weiter, die Fernbedienung bleibt bedienbar.

## Downloads

| Datei | Inhalt |
| --- | --- |
| [Releases](../../releases) | Plugin als ZIP, ausführliche Anleitung (PDF, 32 Seiten), Kurzanleitung (PDF, 2 Seiten) |
| [`NodeRedOverlay/`](NodeRedOverlay) | Quellcode des Plugins (2 Dateien) |
| [`node-red/NodeRed-Flow-VU-Overlay.json`](node-red/NodeRed-Flow-VU-Overlay.json) | Beispiel-Flow zum Import in Node-RED |

## Funktionen

- **Popup** (kurze Einblendung, verschwindet nach einstellbarer Zeit) und **Overlay** (bleibt stehen) – auch gleichzeitig
- Fette Titelzeile, beliebig viele Textzeilen, automatische Höhe
- Farbe, Deckkraft, Schriftgröße, Breite, Abstände, Eckenradius und Dauer einstellbar – im Plugin-Menü und pro Befehl
- Eigene HTTP-Schnittstelle (Port 8099): `/api/show`, `/api/hide`, `/api/status`
- Optionales Token als Schutz im Heimnetz
- Läuft unter Python 2.7 und Python 3

## Voraussetzungen

- Enigma2-Receiver, getestet mit **VU+ Solo² und VTi 15.0.04**
- Node-RED (ab Version 2) im selben Heimnetz
- Ein Computer zum Kopieren der Dateien (FTP oder SSH)

## Installation in Kürze

1. IP-Adresse des Receivers notieren (Menü → Informationen) und im Router fest vergeben.
2. Den Ordner `NodeRedOverlay` nach `/usr/lib/enigma2/python/Plugins/Extensions/` kopieren, z. B. mit FileZilla (Benutzer `root`) oder:
   ```
   scp -r NodeRedOverlay root@192.168.178.21:/usr/lib/enigma2/python/Plugins/Extensions/
   ```
   Bei der Meldung „subsystem request failed“ zusätzlich `-O` angeben.
3. Oberfläche neu starten: `http://<IP>/api/powerstate?newstate=3`
4. Test: `http://<IP>:8099/api/show?text=Hallo`
5. In Node-RED den Flow aus `node-red/` importieren, im Node **VU+ Overlay-Befehl** die IP eintragen, **Übernahme** klicken.

Alle Schritte mit Grafiken und Fehlerbehebung stehen in der ausführlichen Anleitung (siehe Releases).

## Beispiel

```bash
curl -X POST http://192.168.178.21:8099/api/show \
     -H "Content-Type: application/json" \
     -d '{"title":"Türklingel","text":"Es hat geklingelt","mode":"popup","timeout":15,"bgcolor":"#C92A2A"}'
```

| Feld | Standard | Bedeutung |
| --- | --- | --- |
| `text` | – | Text, Zahl, Liste (Zeilen) oder Objekt („Name: Wert“) |
| `title` | leer | fette Titelzeile |
| `mode` | `popup` | `popup` oder `overlay` |
| `timeout` | 10 | Popup-Dauer in Sekunden, 0 = bis zum Ausblenden |
| `bgcolor` / `textcolor` | `#0050A0` / `#FFFFFF` | Farben |
| `opacity` | 80 | Deckkraft des Hintergrunds in % |
| `width`, `fontsize`, `titlefontsize` | 520, 28, 32 | Größen in Pixeln |
| `margin_right`, `margin_bottom` | 24, 24 | Abstand zum Bildrand |
| `radius` | 12 | Eckenradius, 0 = eckig |

## Lizenz

GNU General Public License, Version 2 – siehe [LICENSE](LICENSE).

Nutzung auf eigene Gefahr. VU+ und alle anderen genannten Marken gehören ihren jeweiligen Inhabern; dieses Projekt steht in keiner Verbindung zu den Herstellern.

---

<a name="english"></a>
## English

Doorbell, laundry done, room temperature, weather data: this Enigma2 plugin shows text and readings in a semi-transparent blue box with rounded corners in the bottom-right corner of the live TV picture. The programme keeps running and the remote control stays fully usable.

**Features:** popup (disappears after a set time) and overlay (stays on screen), bold title line, configurable colour, opacity, font size, width, margins, corner radius and duration (plugin menu or per command), its own HTTP API on port 8099 (`/api/show`, `/api/hide`, `/api/status`), optional token, Python 2.7 and 3.

**Requirements:** an Enigma2 receiver (tested with VU+ Solo² and VTi 15.0.04), Node-RED (version 2 or later) on the same home network, and a computer to copy the files.

**Quick install:**

1. Note the receiver's IP address (Menu → Information) and give it a fixed IP in your router.
2. Copy the `NodeRedOverlay` folder to `/usr/lib/enigma2/python/Plugins/Extensions/` (FTP user `root`, or `scp -r …`; add `-O` if you get “subsystem request failed”).
3. Restart the GUI: `http://<IP>/api/powerstate?newstate=3`
4. Test: `http://<IP>:8099/api/show?text=Hello`
5. Import the flow from `node-red/` into Node-RED, enter the IP in the **VU+ Overlay-Befehl** node and click **Deploy**.

The detailed guide and the quick-start guide (PDF, German) are attached to the [releases](../../releases).

**License:** GNU General Public License v2 – see [LICENSE](LICENSE). Use at your own risk. VU+ and all other trademarks belong to their respective owners; this project is not affiliated with any manufacturer.
