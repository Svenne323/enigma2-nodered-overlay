# Änderungen / Changelog

## 1.5
- Einblendungen auch während der Wiedergabe von Aufnahmen: Box liegt auf einer höheren Ebene (einstellbar, Standard 100) und wird beim Start der Wiedergabe automatisch wieder nach vorn geholt
- Eigene Taste für die Wiedergabe („Taste bei Wiedergabe von Aufnahmen“: Rot/Grün/Gelb/Blau/TEXT/INFO/HELP lang, „wie im Live-TV“ oder aus), da Grün dort belegt ist
- Neue Diagnose-Adresse `/api/debug` (aktiver Bildschirm, Wiedergabe erkannt, Ebenen); `/api/status` meldet zusätzlich die Ebene
- Anleitung: Abschnitt „Bei der Wiedergabe von Aufnahmen“ (Kapitel 10.12), Fehlersuche ergänzt (43 Seiten)

## Flows 2026-12 (App unverändert 1.4)
- Rotation 2.0: Farbregeln je Block – Hintergrundfarbe abhängig vom Wert (z. B. Frost blau, Wohnzimmer ab 23 °C gelb, Regen blau, Einspeisung grün)
- Bedingungen `<` `<=` `>` `>=` `=` `!=` `zwischen` `ja` `nein`, erste zutreffende Regel gewinnt, Hinweis in der Überschrift
- Hysterese gegen Flackern an der Grenze, automatische schwarze Schrift auf hellen Farben, optional Schriftfarbe/Deckkraft je Regel
- Optionale Sofort-Meldung (Popup) beim Eintreten einer Regel, mit Sperrzeit; keine Meldung direkt nach Deploy oder bei veralteten Daten
- Rotation wahlweise als Overlay oder als Popups (`MODUS` bzw. `msg.modus`)
- Einstellungen werden nach jedem Deploy geprüft; fehlerhafte Regeln werden abgeschaltet und im Debug-Fenster gemeldet
- Testdaten ohne Zeitstempel, damit sie nicht als „veraltet“ erscheinen; zwei neue Test-Knöpfe
- Code-Editor von Node-RED meldet keine Fehler mehr (strenge Prüfung im Monaco-Editor); Zählerstände ohne Nachkommastellen
- Anleitung: neues Kapitel 10.11 „Farbe abhängig vom Wert“ (42 Seiten), Kurzanleitung ergänzt, neues PDF „Bilder-Flow erklärt“

## 1.4
- Fotos (`image`) und Symbole/Logos (`icon`) in der Box, geladen aus dem Heimnetz oder von der Box selbst (JPG, PNG)
- Neue Einstellungen: Symbolgröße, maximale Bildhöhe, „Bilder nur aus dem Heimnetz“
- Neuer Flow `node-red/NodeRed-Overlay-Bilder.json` mit Beispiel-Kamerabild und sechs Symbolen
- Rotation zeigt Symbole je Block; Hauptflow akzeptiert Befehle nur mit Bild

## 1.3.1
- Neue Standardwerte: Anthrazit (#343A40), Deckkraft 60 %, Eckenradius 25 Pixel, Abstand zum Bildrand 4 Pixel
- Rotation übernimmt die Hintergrundfarbe aus dem Plugin-Menü (nur veraltete Daten erscheinen orange)

## 1.3
- Ein- und Ausblenden per Fernbedienung (Standard: kurzer Druck auf Grün im TV-Bild), Taste im Plugin-Menü wählbar
- Eintrag „Node-RED Overlay ein/aus“ im Erweiterungsmenü
- Neuer Flow `node-red/NodeRed-Overlay-Taste.json`

## 1.2
- Overlays blenden sich nach einem angegebenen `timeout` selbst aus
- Neuer Flow `node-red/NodeRed-Overlay-Rotation.json`: Werte blockweise im Wechsel, Hinweis auf veraltete Daten

## 1.1
- Runde Ecken (Eckenradius einstellbar), fette Titelzeile
- Box näher am Bildrand

## 1.0
- Erste Version: Popup und Overlay, HTTP-Schnittstelle auf Port 8099, Einstellungsmenü
