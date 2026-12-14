# Änderungen / Changelog

## 2.0 – Dezember 2026

Die erste vollständige Ausgabe von Node-RED Overlay.

**App (Receiver)**
- Popups und Overlays unten rechts im Fernsehbild, gleichzeitig nutzbar, mit fetter Titelzeile und automatischer Höhe
- Farbe, Deckkraft, Schrift, Breite, Abstände, Eckenradius und Dauer im Plugin-Menü und pro Befehl einstellbar
- Symbole, Logos und Fotos aus dem Heimnetz in der Box
- Ein- und Ausblenden per Fernbedienung, mit eigener Taste auch während der Wiedergabe von Aufnahmen
- Box liegt auf einer einstellbaren Ebene und wird bei Bildschirmwechseln automatisch wieder nach vorn geholt
- HTTP-Schnittstelle auf Port 8099: `/api/show`, `/api/hide`, `/api/status`, `/api/debug`; optionales Token
- Läuft unter Python 2.7 und 3

**Node-RED-Flows**
- Grundflow mit dem Node „VU+ Overlay-Befehl“ und sieben Beispielen
- Rotation: viele Werte blockweise im Wechsel, Listen-Blöcke, Zusammenführen mehrerer Datenquellen, Hinweis auf veraltete Daten
- Farbregeln: Hintergrundfarbe abhängig vom Wert, Hysterese, automatische Schriftfarbe, optionale Sofort-Meldung
- Kalender: Termine für heute und morgen aus jeder iCal-Adresse (Google, iCloud, Outlook, Nextcloud), Erinnerungs-Popups, ohne Zusatzmodul
- Bilder-Flow mit eingebauten Symbolen und Beispielfoto
- Tasten-Flow zum Starten und Stoppen der Rotation

**Dokumentation**
- Ausführliche Anleitung (56 Seiten) in drei Teilen: Loslegen · Die Funktionen · Nachschlagen
- Kurzanleitung (2 Seiten) und „Bilder-Flow erklärt“
