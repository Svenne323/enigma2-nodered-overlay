# Node-RED Overlay für Enigma2

**Daten aus Node-RED als Einblendung auf dem Fernseher – für VU+ und andere Enigma2-Receiver.**
*Show Node-RED data as an on-screen overlay on your TV – for VU+ and other Enigma2 receivers.* → [English below](#english)

Türklingel, Waschmaschine fertig, Raumtemperatur, Wetterdaten: Das Plugin blendet Texte und Messwerte in einer anthrazitfarbenen, halbtransparenten Box mit runden Ecken unten rechts über das laufende Fernsehbild ein. Das Programm läuft weiter, die Fernbedienung bleibt bedienbar.

## Downloads

| Datei | Inhalt |
| --- | --- |
| [Releases](../../releases) | Plugin als ZIP, ausführliche Anleitung (PDF, 43 Seiten), Bilder-Flow erklärt (PDF), Kurzanleitung (PDF, 2 Seiten) |
| [`NodeRedOverlay/`](NodeRedOverlay) | Quellcode des Plugins (2 Dateien) |
| [`node-red/NodeRed-Flow-VU-Overlay.json`](node-red/NodeRed-Flow-VU-Overlay.json) | Beispiel-Flow zum Import in Node-RED |
| [`node-red/NodeRed-Overlay-Rotation.json`](node-red/NodeRed-Overlay-Rotation.json) | Rotation: mehrere Werte blockweise im Wechsel einblenden, Hintergrundfarbe abhängig vom Wert |
| [`node-red/NodeRed-Overlay-Taste.json`](node-red/NodeRed-Overlay-Taste.json) | Empfang des Tastendrucks vom Receiver (Start/Stopp der Rotation) |
| [`node-red/NodeRed-Overlay-Bilder.json`](node-red/NodeRed-Overlay-Bilder.json) | Bilder und Symbole für den Receiver bereitstellen (mit Beispielbildern) |

## Funktionen

- **Popup** (kurze Einblendung, verschwindet nach einstellbarer Zeit) und **Overlay** (bleibt stehen) – auch gleichzeitig
- Fette Titelzeile, beliebig viele Textzeilen, automatische Höhe
- Farbe, Deckkraft, Schriftgröße, Breite, Abstände, Eckenradius und Dauer einstellbar – im Plugin-Menü und pro Befehl
- Eigene HTTP-Schnittstelle (Port 8099): `/api/show`, `/api/hide`, `/api/status`
- Overlays können sich nach einer angegebenen Zeit selbst ausblenden (ab Version 1.2)
- Rotation für Node-RED: viele Werte blockweise im Wechsel, Farbregeln je Wert (z. B. Frost blau), Hinweis auf veraltete Daten
- Ein- und Ausblenden per Fernbedienung (Standard: grüne Taste im TV-Bild, ab Version 1.3)
- Fotos und Symbole/Logos aus dem Heimnetz in der Box (JPG, PNG, ab Version 1.4)
- Funktioniert auch während der Wiedergabe von Aufnahmen, mit eigener Taste (ab Version 1.5)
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
6. Optional: Rotation und Tasten-Flow importieren und verbinden, im Plugin-Menü Taste und Node-RED-Adresse einstellen.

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
| `timeout` | 10 / – | Popup: Dauer in Sekunden, 0 = bis zum Ausblenden. Overlay: nur wenn angegeben, dann blendet es sich danach aus |
| `bgcolor` / `textcolor` | `#343A40` / `#FFFFFF` | Farben |
| `opacity` | 60 | Deckkraft des Hintergrunds in % |
| `width`, `fontsize`, `titlefontsize` | 520, 28, 32 | Größen in Pixeln |
| `margin_right`, `margin_bottom` | 4, 4 | Abstand zum Bildrand |
| `radius` | 25 | Eckenradius, 0 = eckig |
| `icon` | – | Adresse eines Symbols/Logos links neben der Überschrift |
| `image` | – | Adresse eines Fotos unter der Überschrift |
| `icon_size`, `image_height` | 56, 240 | Symbolgröße bzw. maximale Fotohöhe in Pixeln |

## Lizenz

GNU General Public License, Version 2 – siehe [LICENSE](LICENSE).

Nutzung auf eigene Gefahr. VU+ und alle anderen genannten Marken gehören ihren jeweiligen Inhabern; dieses Projekt steht in keiner Verbindung zu den Herstellern.

---

<a name="english"></a>
## English

Doorbell, laundry done, room temperature, weather data: this Enigma2 plugin shows text and readings in a semi-transparent anthracite box with rounded corners in the bottom-right corner of the live TV picture. The programme keeps running and the remote control stays fully usable.

**Features:** popup (disappears after a set time) and overlay (stays on screen, optionally hides itself after a given `timeout`), a rotation node for Node-RED that cycles through blocks of values with value-based colour rules, start/stop with a remote-control key (default: green; a separate key during playback of recordings), works during recording playback (1.5), photos and icons/logos from the home network, bold title line, configurable colour, opacity, font size, width, margins, corner radius and duration (plugin menu or per command), its own HTTP API on port 8099 (`/api/show`, `/api/hide`, `/api/status`, `/api/debug`), optional token, Python 2.7 and 3.

**Requirements:** an Enigma2 receiver (tested with VU+ Solo² and VTi 15.0.04), Node-RED (version 2 or later) on the same home network, and a computer to copy the files.

**Quick install:**

1. Note the receiver's IP address (Menu → Information) and give it a fixed IP in your router.
2. Copy the `NodeRedOverlay` folder to `/usr/lib/enigma2/python/Plugins/Extensions/` (FTP user `root`, or `scp -r …`; add `-O` if you get “subsystem request failed”).
3. Restart the GUI: `http://<IP>/api/powerstate?newstate=3`
4. Test: `http://<IP>:8099/api/show?text=Hello`
5. Import the flow from `node-red/` into Node-RED, enter the IP in the **VU+ Overlay-Befehl** node and click **Deploy**.

The detailed guide and the quick-start guide (PDF, German) are attached to the [releases](../../releases).

**License:** GNU General Public License v2 – see [LICENSE](LICENSE). Use at your own risk. VU+ and all other trademarks belong to their respective owners; this project is not affiliated with any manufacturer.
