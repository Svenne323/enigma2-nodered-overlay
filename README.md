# Node-RED Overlay 2.0 für Enigma2

**Dein Sat-Receiver zeigt dein Smart Home – mitten im Fernsehbild.**
*Your satellite receiver shows your smart home – right in the TV picture.* → [English below](#english)

Es klingelt, und unten rechts erscheint das Kamerabild der Haustür. Draußen fällt die Temperatur unter null, und die Anzeige wird blau. In einer Viertelstunde steht der Zahnarzttermin an, und eine Erinnerung meldet sich – sogar während du eine Aufnahme schaust. Node-RED Overlay bringt alles, was Node-RED kennt, als halbtransparente Box auf den Fernseher. Das Programm läuft weiter, die Fernbedienung bleibt bedienbar.

## Das kann die App

| | Funktion | Was du davon hast |
| --- | --- | --- |
| 🔔 | **Popups** | Ereignisse wie Türklingel, Waschmaschine oder Anruf kurz einblenden |
| 🌡️ | **Overlays** | Messwerte wie Temperatur, Strom oder Solarleistung dauerhaft sichtbar |
| 🔄 | **Rotation** | viele Werte nacheinander in einer Box, Block für Block, mit Hinweis auf veraltete Daten |
| 🎨 | **Farbregeln** | die Farbe zeigt den Zustand: Frost blau, Hitze rot, Einspeisung grün – ohne Flackern an der Grenze |
| 📅 | **Kalender** | Termine für heute und morgen aus Google Kalender, iCloud, Outlook oder jeder iCal-Adresse, mit Erinnerung |
| 🖼️ | **Bilder & Logos** | Symbole und Fotos, zum Beispiel ein Kamerabild, direkt in der Einblendung |
| 🎛️ | **Fernbedienung** | eine Taste startet und beendet die Anzeige |
| ⏯️ | **Aufnahmen** | Einblendungen und eigene Taste auch während der Wiedergabe |

Dazu: Farbe, Deckkraft, Schrift, Breite, Abstände und Eckenradius im Plugin-Menü und pro Befehl einstellbar · eigene HTTP-Schnittstelle auf Port 8099 · optionales Token · Python 2.7 und 3.

## Downloads

Alles Wichtige liegt im **[Release 2.0](../../releases/latest)**:

| Datei | Inhalt |
| --- | --- |
| `NodeRedOverlay-Plugin.zip` | die App für den Receiver |
| `Anleitung NodeRed Overlay Enigma2.pdf` | ausführliche Anleitung, 56 Seiten, in drei Teilen: Loslegen · Die Funktionen · Nachschlagen |
| `Kurzanleitung NodeRed Overlay.pdf` | Einrichtung und alle Funktionen auf 2 Seiten |
| `Bilder-Flow erklärt.pdf` | wie der Bilder-Flow Schritt für Schritt arbeitet |

Im Repository:

| Ordner / Datei | Wofür | Anleitung |
| --- | --- | --- |
| [`NodeRedOverlay/`](NodeRedOverlay) | Quellcode der App (2 Dateien) | Kapitel 4 |
| [`node-red/NodeRed-Flow-VU-Overlay.json`](node-red/NodeRed-Flow-VU-Overlay.json) | Grundflow mit dem Node „VU+ Overlay-Befehl“ und sieben Beispielen | Kapitel 7–8 |
| [`node-red/NodeRed-Overlay-Rotation.json`](node-red/NodeRed-Overlay-Rotation.json) | Rotation mit Farbregeln | Kapitel 9–10 |
| [`node-red/NodeRed-Overlay-Kalender.json`](node-red/NodeRed-Overlay-Kalender.json) | Termine für heute und morgen, Erinnerungen | Kapitel 11 |
| [`node-red/NodeRed-Overlay-Bilder.json`](node-red/NodeRed-Overlay-Bilder.json) | Symbole und Fotos für die Box, mit Beispielbildern | Kapitel 12 |
| [`node-red/NodeRed-Overlay-Taste.json`](node-red/NodeRed-Overlay-Taste.json) | Tastendruck vom Receiver empfangen | Kapitel 13 |

## Voraussetzungen

- Enigma2-Receiver, getestet mit **VU+ Solo² und VTi 15.0.04**
- Node-RED (ab Version 2) im selben Heimnetz
- ein Computer zum Kopieren der Dateien (FTP oder SSH)

## In 15 Minuten startklar

1. IP-Adresse des Receivers notieren (Menü → Informationen) und im Router fest vergeben.
2. Den Ordner `NodeRedOverlay` aus der ZIP-Datei nach `/usr/lib/enigma2/python/Plugins/Extensions/` kopieren, z. B. mit FileZilla (Benutzer `root`) oder:
   ```
   scp -O -r NodeRedOverlay root@192.168.178.21:/usr/lib/enigma2/python/Plugins/Extensions/
   ```
   Meldet `scp` „unknown option -- O“, den Befehl ohne `-O` wiederholen.
3. Oberfläche neu starten: `http://<IP>/api/powerstate?newstate=3`
4. Test: `http://<IP>:8099/api/show?text=Hallo` – auf dem Fernseher erscheint „Hallo“.
5. In Node-RED den Grundflow aus `node-red/` importieren, im Node **VU+ Overlay-Befehl** die IP eintragen, **Übernahme** klicken.
6. Danach die Funktionen einschalten, die du möchtest: Rotation, Farbregeln, Kalender, Bilder, Fernbedienung – jede steht in einem eigenen Kapitel der Anleitung.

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
| `icon`, `image` | – | Adresse eines Symbols bzw. Fotos |
| `icon_size`, `image_height` | 56, 240 | Symbolgröße bzw. maximale Fotohöhe in Pixeln |

Weitere Adressen: `/api/hide`, `/api/status`, `/api/debug`.

## Lizenz

GNU General Public License, Version 2 – siehe [LICENSE](LICENSE).

Nutzung auf eigene Gefahr. VU+ und alle anderen genannten Marken gehören ihren jeweiligen Inhabern; dieses Projekt steht in keiner Verbindung zu den Herstellern.

---

<a name="english"></a>
## English

The doorbell rings and a camera snapshot of your front door appears in the bottom-right corner. The temperature outside drops below zero and the box turns blue. Your dentist appointment is in fifteen minutes and a reminder pops up – even while you are watching a recording. Node-RED Overlay brings anything Node-RED knows onto your TV as a semi-transparent box, while the programme keeps running.

**Features of version 2.0:**

- **Popups** for events and **overlays** for readings that stay on screen
- **Rotation** – many values one after another, block by block
- **Colour rules** – the colour shows the state (frost blue, heat red), with hysteresis against flicker
- **Calendar** – today's and tomorrow's appointments from Google Calendar, iCloud, Outlook or any iCal address, with reminders
- **Images & logos** – icons and photos inside the box
- **Remote control** – one key starts and stops the display, also during **recording playback**
- Configurable colour, opacity, fonts, width, margins and corner radius; HTTP API on port 8099 (`/api/show`, `/api/hide`, `/api/status`, `/api/debug`); optional token; Python 2.7 and 3

**Requirements:** an Enigma2 receiver (tested with VU+ Solo² and VTi 15.0.04), Node-RED (version 2 or later) on the same home network, and a computer to copy the files.

**Quick install:**

1. Note the receiver's IP address (Menu → Information) and give it a fixed IP in your router.
2. Copy the `NodeRedOverlay` folder to `/usr/lib/enigma2/python/Plugins/Extensions/` (FTP user `root`, or `scp -O -r …`; drop `-O` if `scp` reports “unknown option”).
3. Restart the GUI: `http://<IP>/api/powerstate?newstate=3`
4. Test: `http://<IP>:8099/api/show?text=Hello`
5. Import the base flow from `node-red/` into Node-RED, enter the IP in the **VU+ Overlay-Befehl** node and click **Deploy**. Then add the rotation, calendar, image and remote-control flows as needed.

The detailed guide (56 pages) and the two-page quick-start guide (PDF, German) are attached to the [release](../../releases/latest).

**License:** GNU General Public License v2 – see [LICENSE](LICENSE). Use at your own risk. VU+ and all other trademarks belong to their respective owners; this project is not affiliated with any manufacturer.
