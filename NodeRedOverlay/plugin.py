# -*- coding: utf-8 -*-
#
# NodeRedOverlay  -  Version 1.3
# Einblendungen aus Node-RED auf dem TV-Bild (Enigma2, z. B. VTi auf VU+ Solo2)
# https://github.com/Svenne323/enigma2-nodered-overlay
#
# Copyright (C) 2026 Svenne323
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License version 2 as
# published by the Free Software Foundation.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details (file LICENSE).
#
# - eigene HTTP-API (Standard-Port 8099):
#     POST/GET /api/show    Text einblenden (mode = popup | overlay)
#     POST/GET /api/hide    ausblenden (target = popup | overlay | all)
#     GET      /api/status  aktueller Zustand
# - Ein-/Ausblenden per Fernbedienungstaste im TV-Bild (meldet start/stop an Node-RED)
# - blaue, halbtransparente Box mit runden Ecken unten rechts, weisse Schrift,
#   fette Titelzeile
# - alle Werte in den Plugin-Einstellungen voreinstellbar und pro Aufruf ueberschreibbar
#
# Laeuft unter Python 2.7 und Python 3.
#
from __future__ import absolute_import, division, print_function

import glob
import json
import os
import sys

from enigma import getDesktop, eTimer, eSize, ePoint

from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
import Screens.Standby
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ConfigList import ConfigListScreen
from Components.config import config, configfile, ConfigSubsection, ConfigSelection, \
    ConfigYesNo, ConfigInteger, ConfigText, getConfigListEntry

from twisted.internet import reactor, defer
from twisted.web import resource, server

try:
    from enigma import addFont
except ImportError:
    addFont = None

# Runde Ecken werden mit einem Canvas gezeichnet. Fehlt er im Image,
# wird die Box automatisch eckig dargestellt.
try:
    from Components.Sources.CanvasSource import CanvasSource
    import Components.Renderer.Canvas  # noqa: F401
    HAS_CANVAS = True
except Exception:
    HAS_CANVAS = False

PY2 = sys.version_info[0] == 2
if PY2:
    text_type = unicode  # noqa: F821  (nur Python 2)
else:
    text_type = str

LOG = "[NodeRedOverlay]"
VERSION = "1.3"

# ---------------------------------------------------------------------------
# Einstellungen
# ---------------------------------------------------------------------------
config.plugins.noderedoverlay = ConfigSubsection()
cfg = config.plugins.noderedoverlay
cfg.enabled = ConfigYesNo(default=True)
cfg.port = ConfigInteger(default=8099, limits=(1024, 65535))
cfg.token = ConfigText(default="", fixed_size=False)
cfg.timeout = ConfigInteger(default=10, limits=(0, 3600))
cfg.width = ConfigInteger(default=520, limits=(100, 1900))
cfg.fontsize = ConfigInteger(default=28, limits=(10, 100))
cfg.titlefontsize = ConfigInteger(default=32, limits=(10, 100))
cfg.padding = ConfigInteger(default=16, limits=(0, 100))
cfg.margin_right = ConfigInteger(default=4, limits=(0, 800))
cfg.margin_bottom = ConfigInteger(default=4, limits=(0, 800))
cfg.radius = ConfigInteger(default=25, limits=(0, 50))
cfg.bgcolor = ConfigText(default="#343A40", fixed_size=False)
cfg.opacity = ConfigInteger(default=60, limits=(0, 100))
cfg.textcolor = ConfigText(default="#FFFFFF", fixed_size=False)
HOTKEYS = [("green_short", "Grün (kurz)"), ("green_long", "Grün (lang)"), ("yellow_long", "Gelb (lang)"),
    ("text_long", "TEXT (lang)"), ("off", "aus")]
cfg.hotkey = ConfigSelection(default="green_short", choices=HOTKEYS)
cfg.nodered_url = ConfigText(default="http://192.168.178.102:1880/vu-overlay/taste", fixed_size=False)


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------
def to_native(value):
    """Beliebigen Wert in den nativen str-Typ wandeln (Py2: UTF-8-Bytes, Py3: Unicode)."""
    if value is None:
        return ""
    if PY2:
        if isinstance(value, text_type):
            return value.encode("utf-8")
        if isinstance(value, str):
            return value
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return str(value)


def to_int(value, default, lo, hi):
    try:
        v = int(float(to_native(value)))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def parse_rgb(value, default):
    """'#0050A0', '0050A0', '#05A' oder '#AARRGGBB' -> 'RRGGBB'."""
    h = to_native(value).strip().lstrip("#")
    if len(h) == 8:
        h = h[2:]
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return default
    try:
        int(h, 16)
    except ValueError:
        return default
    return h.upper()


def argb(rgb, opacity):
    """Enigma2-Farbe '#AARRGGBB'; AA ist die Transparenz (00 = deckend, FF = unsichtbar)."""
    alpha = int(round((100 - opacity) * 255 / 100.0))
    return "#%02X%s" % (alpha, rgb)


def make_text(value):
    """Text aus beliebigem Payload: Liste -> Zeilen, Objekt -> 'Schluessel: Wert'-Zeilen."""
    if isinstance(value, (list, tuple)):
        return "\n".join(make_text(v) for v in value)
    if isinstance(value, dict):
        return "\n".join("%s: %s" % (to_native(k), make_text(v)) for k, v in sorted(value.items()))
    return to_native(value).replace("\\n", "\n")


def build_params(data):
    """Voreinstellungen aus der Konfiguration, ueberschrieben durch die Werte des Aufrufs."""
    mode = to_native(data.get("mode", "popup")).strip().lower() or "popup"
    if mode not in ("popup", "overlay"):
        raise ValueError("mode muss 'popup' oder 'overlay' sein")
    p = {
        "mode": mode,
        "text": make_text(data.get("text", "")),
        "title": make_text(data.get("title", "")),
        "timeout": to_int(data.get("timeout"), cfg.timeout.value, 0, 3600),
        # Overlay: blendet sich nur aus, wenn timeout ausdruecklich angegeben ist (> 0)
        "overlay_timeout": to_int(data.get("timeout"), 0, 0, 86400) if data.get("timeout") not in (None, "") else 0,
        "width": to_int(data.get("width"), cfg.width.value, 100, 1900),
        "fontsize": to_int(data.get("fontsize"), cfg.fontsize.value, 10, 100),
        "titlefontsize": to_int(data.get("titlefontsize"), cfg.titlefontsize.value, 10, 100),
        "padding": to_int(data.get("padding"), cfg.padding.value, 0, 100),
        "margin_right": to_int(data.get("margin_right"), cfg.margin_right.value, 0, 800),
        "margin_bottom": to_int(data.get("margin_bottom"), cfg.margin_bottom.value, 0, 800),
        "radius": to_int(data.get("radius"), cfg.radius.value, 0, 50),
    }
    if not p["text"].strip() and not p["title"].strip():
        raise ValueError("kein Text angegeben (text oder title)")
    bg_default = parse_rgb(cfg.bgcolor.value, "0050A0")
    fg_default = parse_rgb(cfg.textcolor.value, "FFFFFF")
    opacity = to_int(data.get("opacity"), cfg.opacity.value, 0, 100)
    p["bg"] = argb(parse_rgb(data.get("bgcolor", ""), bg_default), opacity)
    p["fg"] = argb(parse_rgb(data.get("textcolor", ""), fg_default), 100)
    return p


# ---------------------------------------------------------------------------
# Fette Schrift fuer die Titelzeile
# ---------------------------------------------------------------------------
BOLD_ALIAS = "NodeRedOverlayBold"
PREFERRED_BOLD = ("DejaVuSans-Bold", "Roboto-Bold", "OpenSans-Bold", "LiberationSans-Bold",
    "Lato-Bold", "SourceSansPro-Bold", "NotoSans-Bold", "Ubuntu-B", "FreeSansBold", "Arial Bold", "arialbd")


def find_bold_font():
    pats = ["/usr/share/fonts/*.ttf", "/usr/share/fonts/*/*.ttf", "/usr/share/fonts/*/*/*.ttf",
        "/usr/share/enigma2/fonts/*.ttf", "/usr/share/enigma2/*/fonts/*.ttf", "/usr/share/enigma2/*/*.ttf"]
    files = []
    for pat in pats:
        files.extend(glob.glob(pat))
    cands = []
    for f in files:
        name = os.path.splitext(os.path.basename(f))[0]
        low = name.lower()
        if ("bold" in low or low.endswith("bd") or low.endswith("-b")) and not any(x in low for x in ("italic", "oblique", "condensed", "cond", "narrow", "light", "semi", "extra", "black", "mono")):
            cands.append((name, f))
    for pref in PREFERRED_BOLD:
        for name, f in cands:
            if name.lower() == pref.lower():
                return f
    return sorted(cands)[0][1] if cands else None


def register_bold_font():
    if addFont is None:
        return None
    path = find_bold_font()
    if not path:
        return None
    try:
        addFont(path, BOLD_ALIAS, 100, False)
        print(LOG, "Titelschrift:", path)
        return BOLD_ALIAS
    except Exception as e:
        print(LOG, "Titelschrift nicht ladbar:", e)
        return None


TITLE_FONT = register_bold_font()   # None = fette Darstellung durch doppeltes Zeichnen


def argb_int(color):
    return int(color.lstrip("#"), 16)


class StandbyError(Exception):
    pass


# ---------------------------------------------------------------------------
# Die Box auf dem Bildschirm
# ---------------------------------------------------------------------------
SKIN_HEAD = """<screen name="NodeRedOverlayBox" position="0,0" size="%(w)d,%(h)d" flags="wfNoBorder" backgroundColor="#FF000000" zPosition="20">"""
SKIN_BG_CANVAS = """<widget source="canvas" render="Canvas" position="0,0" size="%(w)d,%(h)d" zPosition="0" />"""
SKIN_BG_LABEL = """<widget name="bg" position="0,0" size="%(w)d,%(h)d" backgroundColor="%(bg)s" zPosition="0" />"""
SKIN_TEXT = """<widget name="title2" position="%(pad1)d,%(pad)d" size="%(inner)d,%(h)d" font="%(tfont)s;%(tfs)d" foregroundColor="%(fg)s" backgroundColor="%(bg)s" transparent="1" zPosition="1" />
    <widget name="title" position="%(pad)d,%(pad)d" size="%(inner)d,%(h)d" font="%(tfont)s;%(tfs)d" foregroundColor="%(fg)s" backgroundColor="%(bg)s" transparent="1" zPosition="2" />
    <widget name="text" position="%(pad)d,%(pad)d" size="%(inner)d,%(h)d" font="Regular;%(fs)d" foregroundColor="%(fg)s" backgroundColor="%(bg)s" transparent="1" zPosition="2" />
</screen>"""


class NodeRedOverlayBox(Screen):
    def __init__(self, session, params):
        desk = getDesktop(0).size()
        self.params = params
        self.box_width = min(params["width"], desk.width() - 20)
        self.inner = max(self.box_width - 2 * params["padding"], 20)
        self.max_height = desk.height() - params["margin_bottom"] - 20
        self.box_height = self.max_height
        self.use_canvas = HAS_CANVAS and params["radius"] > 0
        self.fake_bold = TITLE_FONT is None
        Screen.__init__(self, session)
        self.skinName = "NodeRedOverlayBox_dynamic"
        values = {
            "w": self.box_width, "h": self.max_height, "inner": self.inner,
            "pad": params["padding"], "pad1": params["padding"] + 1, "bg": params["bg"], "fg": params["fg"],
            "fs": params["fontsize"], "tfs": params["titlefontsize"], "tfont": TITLE_FONT or "Regular",
        }
        self.skin = "\n\t".join([SKIN_HEAD % values, (SKIN_BG_CANVAS if self.use_canvas else SKIN_BG_LABEL) % values, SKIN_TEXT % values])
        if self.use_canvas:
            self["canvas"] = CanvasSource()
        else:
            self["bg"] = Label("")
        self["title"] = Label(params["title"])
        self["title2"] = Label(params["title"] if self.fake_bold else "")
        self["text"] = Label(params["text"])

    def relayout(self):
        """Hoehe an den Text anpassen (wird nach instantiateDialog aufgerufen)."""
        pad = self.params["padding"]
        gap = max(pad // 2, 4)
        present = [n for n in ("title", "text") if self.params[n].strip()]
        y = pad
        for i, name in enumerate(present):
            inst = self[name].instance
            h = inst.calculateSize().height() + 6
            h = min(h, max(self.max_height - y - pad, 10))
            inst.resize(eSize(self.inner, h))
            inst.move(ePoint(pad, y))
            if name == "title":
                self["title2"].instance.resize(eSize(self.inner, h))
                self["title2"].instance.move(ePoint(pad + 1, y))
            y += h
            if i < len(present) - 1:
                y += gap
        for name in ("title", "text"):
            if name not in present:
                self[name].hide()
        if "title" not in present or not self.fake_bold:
            self["title2"].hide()
        self.box_height = min(y + pad, self.max_height)
        if self.use_canvas:
            self.draw_rounded(self.box_width, self.box_height, self.params["radius"], argb_int(self.params["bg"]))
        else:
            self["bg"].instance.resize(eSize(self.box_width, self.box_height))
        self.instance.resize(eSize(self.box_width, self.box_height))

    def draw_rounded(self, w, h, r, color):
        """Abgerundetes Rechteck zeilenweise auf den Canvas zeichnen."""
        cv = self["canvas"]
        r = max(0, min(r, w // 2, h // 2))
        cv.fill(0, 0, w, self.max_height, 0xFF000000)    # alles durchsichtig
        for row in range(r):
            dy = r - row - 0.5
            inset = int(round(r - (r * r - dy * dy) ** 0.5))
            cv.fill(inset, row, w - 2 * inset, 1, color)
            cv.fill(inset, h - 1 - row, w - 2 * inset, 1, color)
        if h - 2 * r > 0:
            cv.fill(0, r, w, h - 2 * r, color)
        cv.flush()


# ---------------------------------------------------------------------------
# Verwaltung von Popup und Overlay
# ---------------------------------------------------------------------------
class OverlayController(object):
    GAP = 8

    def __init__(self, session):
        self.session = session
        self.dialogs = {"popup": None, "overlay": None}
        self.texts = {"popup": "", "overlay": ""}
        self.popup_timer = eTimer()
        self.overlay_timer = eTimer()
        try:
            self.popup_timer_conn = self.popup_timer.timeout.connect(self.hidePopup)
            self.overlay_timer_conn = self.overlay_timer.timeout.connect(self.hideOverlay)
        except AttributeError:
            self.popup_timer.callback.append(self.hidePopup)
            self.overlay_timer.callback.append(self.hideOverlay)

    def show(self, params):
        if Screens.Standby.inStandby:
            raise StandbyError("Receiver ist im Standby")
        slot = params["mode"]
        self._destroy(slot)
        dlg = self.session.instantiateDialog(NodeRedOverlayBox, params)
        dlg.relayout()
        self.dialogs[slot] = dlg
        self.texts[slot] = params["text"]
        self._position()
        dlg.show()
        if slot == "popup":
            self.popup_timer.stop()
            if params["timeout"] > 0:
                self.popup_timer.start(params["timeout"] * 1000, True)
            timeout = params["timeout"]
        else:
            self.overlay_timer.stop()
            timeout = params["overlay_timeout"]
            if timeout > 0:
                self.overlay_timer.start(timeout * 1000, True)
        return {"shown": slot, "width": dlg.box_width, "height": dlg.box_height, "timeout": timeout}

    def hide(self, target="all"):
        if target not in ("popup", "overlay", "all"):
            raise ValueError("target muss 'popup', 'overlay' oder 'all' sein")
        targets = ("popup", "overlay") if target == "all" else (target,)
        for t in targets:
            if t == "popup":
                self.popup_timer.stop()
            else:
                self.overlay_timer.stop()
            self._destroy(t)
        self._position()
        return {"hidden": list(targets)}

    def hidePopup(self):
        self._destroy("popup")
        self._position()

    def hideOverlay(self):
        self._destroy("overlay")
        self._position()

    def status(self):
        return {
            "popup": self.dialogs["popup"] is not None,
            "overlay": self.dialogs["overlay"] is not None,
            "overlay_text": to_native(self.texts["overlay"]) if self.dialogs["overlay"] else "",
            "standby": bool(Screens.Standby.inStandby),
            "version": VERSION,
            "rounded": HAS_CANVAS,
            "bold_font": TITLE_FONT is not None,
        }

    def isShown(self, slot):
        return self.dialogs.get(slot) is not None

    def _destroy(self, slot):
        dlg = self.dialogs.get(slot)
        self.dialogs[slot] = None
        self.texts[slot] = ""
        if dlg is not None:
            try:
                dlg.hide()
                self.session.deleteDialog(dlg)
            except Exception as e:
                print(LOG, "Fehler beim Schliessen:", e)

    def _position(self):
        """Overlay unten rechts; ein Popup sitzt darueber, wenn das Overlay sichtbar ist."""
        desk = getDesktop(0).size()
        dw, dh = desk.width(), desk.height()
        overlay_top = None
        ov = self.dialogs["overlay"]
        if ov is not None:
            x = dw - ov.box_width - ov.params["margin_right"]
            y = dh - ov.box_height - ov.params["margin_bottom"]
            ov.instance.move(ePoint(max(x, 0), max(y, 0)))
            overlay_top = y
        pp = self.dialogs["popup"]
        if pp is not None:
            x = dw - pp.box_width - pp.params["margin_right"]
            if overlay_top is not None:
                y = overlay_top - self.GAP - pp.box_height
            else:
                y = dh - pp.box_height - pp.params["margin_bottom"]
            pp.instance.move(ePoint(max(x, 0), max(y, 0)))


# ---------------------------------------------------------------------------
# HTTP-API
# ---------------------------------------------------------------------------
ENDPOINTS = ["/api/show", "/api/hide", "/api/status"]


class ApiResource(resource.Resource):
    isLeaf = True

    def __init__(self, controller):
        resource.Resource.__init__(self)
        self.controller = controller

    def render_GET(self, request):
        return self._handle(request)

    def render_POST(self, request):
        return self._handle(request)

    def _reply(self, request, code, obj):
        request.setResponseCode(code)
        request.setHeader(b"Content-Type", b"application/json; charset=utf-8")
        out = json.dumps(obj)
        if not PY2:
            out = out.encode("utf-8")
        return out

    def _read(self, request):
        data = {}
        for key, values in request.args.items():
            data[to_native(key)] = to_native(values[0]) if values else ""
        if to_native(request.method).upper() == "POST":
            ctype = to_native(request.getHeader(b"content-type")).lower()
            if "x-www-form-urlencoded" in ctype or "multipart" in ctype:
                return data
            try:
                request.content.seek(0)
            except Exception:
                pass
            body = to_native(request.content.read()).strip()
            if body:
                try:
                    parsed = json.loads(body)
                except ValueError:
                    parsed = body  # einfacher Text als Body
                if isinstance(parsed, dict):
                    data.update(parsed)
                else:
                    data["text"] = parsed
        return data

    def _handle(self, request):
        try:
            data = self._read(request)
        except Exception as e:
            return self._reply(request, 400, {"ok": False, "error": "Anfrage unlesbar: %s" % to_native(e)})

        token = to_native(cfg.token.value).strip()
        if token:
            given = to_native(data.pop("token", "")) or to_native(request.getHeader(b"x-token"))
            if given != token:
                return self._reply(request, 401, {"ok": False, "error": "Token fehlt oder ist falsch"})
        else:
            data.pop("token", None)

        path = to_native(request.path).rstrip("/") or "/"
        try:
            if path == "/api/show":
                result = self.controller.show(build_params(data))
            elif path == "/api/hide":
                result = self.controller.hide(to_native(data.get("target", "all")).lower() or "all")
            elif path == "/api/status":
                result = self.controller.status()
            else:
                return self._reply(request, 404, {"ok": False, "error": "unbekannter Pfad", "endpoints": ENDPOINTS})
        except StandbyError as e:
            return self._reply(request, 409, {"ok": False, "error": to_native(e)})
        except ValueError as e:
            return self._reply(request, 400, {"ok": False, "error": to_native(e)})
        except Exception as e:
            import traceback
            traceback.print_exc()
            return self._reply(request, 500, {"ok": False, "error": to_native(e)})
        result["ok"] = True
        return self._reply(request, 200, result)


_controller = None
_listener = None


def start_server():
    global _listener
    if _controller is None or not cfg.enabled.value or _listener is not None:
        return
    try:
        site = server.Site(ApiResource(_controller))
        site.noisy = False
        _listener = reactor.listenTCP(cfg.port.value, site, interface="0.0.0.0")
        print(LOG, "API laeuft auf Port %d" % cfg.port.value)
    except Exception as e:
        _listener = None
        print(LOG, "API konnte nicht gestartet werden:", e)


def restart_server():
    global _listener
    old, _listener = _listener, None
    if old is None:
        start_server()
        return
    d = defer.maybeDeferred(old.stopListening)
    d.addBoth(lambda _: start_server())


# ---------------------------------------------------------------------------
# Einstellungsbildschirm
# ---------------------------------------------------------------------------
class NodeRedOverlaySetup(ConfigListScreen, Screen):
    skin = """<screen name="NodeRedOverlaySetup" position="center,center" size="820,560" title="Node-RED Overlay">
        <widget name="config" position="10,10" size="800,430" scrollbarMode="showOnDemand" />
        <widget name="info" position="10,450" size="800,50" font="Regular;20" />
        <widget name="key_red" position="10,510" size="190,40" font="Regular;20" halign="center" valign="center" backgroundColor="#9F1313" foregroundColor="#FFFFFF" />
        <widget name="key_green" position="215,510" size="190,40" font="Regular;20" halign="center" valign="center" backgroundColor="#1F771F" foregroundColor="#FFFFFF" />
        <widget name="key_yellow" position="420,510" size="190,40" font="Regular;20" halign="center" valign="center" backgroundColor="#A08000" foregroundColor="#FFFFFF" />
        <widget name="key_blue" position="625,510" size="190,40" font="Regular;20" halign="center" valign="center" backgroundColor="#18188B" foregroundColor="#FFFFFF" />
    </screen>"""

    def __init__(self, session):
        Screen.__init__(self, session)
        self.old_server = (cfg.enabled.value, cfg.port.value)
        self["key_red"] = Label("Abbrechen")
        self["key_green"] = Label("Speichern")
        self["key_yellow"] = Label("Test Popup")
        self["key_blue"] = Label("Test Overlay")
        self["info"] = Label("Version %s  ·  API: http://<IP-der-Box>:%d/api/show  ·  Farben als #RRGGBB" % (VERSION, cfg.port.value))
        entries = [
            getConfigListEntry("API aktiv", cfg.enabled),
            getConfigListEntry("API-Port", cfg.port),
            getConfigListEntry("Token (leer = keiner)", cfg.token),
            getConfigListEntry("Popup-Dauer in Sekunden (0 = bis zum Ausblenden)", cfg.timeout),
            getConfigListEntry("Breite der Box (Pixel)", cfg.width),
            getConfigListEntry("Schriftgroesse Text", cfg.fontsize),
            getConfigListEntry("Schriftgroesse Titel", cfg.titlefontsize),
            getConfigListEntry("Innenabstand", cfg.padding),
            getConfigListEntry("Abstand rechts", cfg.margin_right),
            getConfigListEntry("Abstand unten", cfg.margin_bottom),
            getConfigListEntry("Eckenradius (0 = eckig)", cfg.radius),
            getConfigListEntry("Taste zum Ein-/Ausblenden", cfg.hotkey),
            getConfigListEntry("Node-RED-Adresse für die Taste", cfg.nodered_url),
            getConfigListEntry("Hintergrundfarbe", cfg.bgcolor),
            getConfigListEntry("Deckkraft Hintergrund (%)", cfg.opacity),
            getConfigListEntry("Schriftfarbe", cfg.textcolor),
        ]
        ConfigListScreen.__init__(self, entries, session=session)
        self["nro_actions"] = ActionMap(["SetupActions", "ColorActions"], {
            "save": self.doSave,
            "cancel": self.doCancel,
            "red": self.doCancel,
            "green": self.doSave,
            "yellow": self.testPopup,
            "blue": self.testOverlay,
        }, -2)
        self.onLayoutFinish.append(self._setTitle)

    def _setTitle(self):
        try:
            self.setTitle("Node-RED Overlay")
        except Exception:
            pass

    def _info(self, text):
        self["info"].setText(text)

    def testPopup(self):
        if _controller is None:
            return
        try:
            _controller.show(build_params({
                "mode": "popup", "title": "Node-RED Overlay",
                "text": "Test-Popup\nso sieht eine kurze Einblendung aus"}))
        except Exception as e:
            self._info("Fehler: %s" % to_native(e))

    def testOverlay(self):
        if _controller is None:
            return
        try:
            if _controller.isShown("overlay"):
                _controller.hide("overlay")
            else:
                _controller.show(build_params({
                    "mode": "overlay", "title": "Dauer-Overlay",
                    "text": "bleibt stehen, bis es ausgeblendet wird\n(blaue Taste erneut = aus)"}))
        except Exception as e:
            self._info("Fehler: %s" % to_native(e))

    def doSave(self):
        for x in self["config"].list:
            x[1].save()
        configfile.save()
        if (cfg.enabled.value, cfg.port.value) != self.old_server:
            restart_server()
        self.close()

    def doCancel(self):
        for x in self["config"].list:
            x[1].cancel()
        self.close()


# ---------------------------------------------------------------------------
# Fernbedienungstaste: Ein-/Ausblenden im TV-Bild
# ---------------------------------------------------------------------------
KEYMAP_XML = """<keymap>
    <map context="NodeRedOverlayHotkeyActions">
        <key id="KEY_GREEN" mapto="green_m" flags="m" />
        <key id="KEY_GREEN" mapto="green_b" flags="b" />
        <key id="KEY_GREEN" mapto="green_l" flags="l" />
        <key id="KEY_YELLOW" mapto="yellow_m" flags="m" />
        <key id="KEY_YELLOW" mapto="yellow_b" flags="b" />
        <key id="KEY_YELLOW" mapto="yellow_l" flags="l" />
        <key id="KEY_TEXT" mapto="text_m" flags="m" />
        <key id="KEY_TEXT" mapto="text_b" flags="b" />
        <key id="KEY_TEXT" mapto="text_l" flags="l" />
    </map>
</keymap>
"""
KEYMAP_FILE = "/tmp/NodeRedOverlay_keymap.xml"


def load_keymap():
    try:
        with open(KEYMAP_FILE, "w") as f:
            f.write(KEYMAP_XML)
        import keymapparser
        keymapparser.readKeymap(KEYMAP_FILE)
        return True
    except Exception as e:
        print(LOG, "Tastenbelegung nicht ladbar:", e)
        return False


def key_event(key, flag):
    """Gibt 1 zurueck, wenn die Taste von uns verarbeitet wurde, sonst 0 (normale Funktion)."""
    mode = cfg.hotkey.value
    if mode == "off" or not mode.startswith(key + "_"):
        return 0
    if mode.endswith("_short"):
        if flag == "m":
            toggle_from_remote()
        return 1                       # auch Loslassen/Langdruck abfangen
    # lange Variante: kurzer Druck behaelt seine normale Funktion
    if flag == "l":
        toggle_from_remote()
        return 1
    return 0


def make_actions():
    acts = {}
    for key in ("green", "yellow", "text"):
        for flag in ("m", "b", "l"):
            acts["%s_%s" % (key, flag)] = (lambda k=key, f=flag: key_event(k, f))
    return acts


def install_infobar_hook():
    """Haengt eine Tastenbelegung mit hoher Prioritaet an das TV-Bild (InfoBar)."""
    try:
        from Screens.InfoBar import InfoBar
    except Exception as e:
        print(LOG, "InfoBar nicht gefunden:", e)
        return
    if getattr(InfoBar, "_nro_hooked", False):
        return
    orig_init = InfoBar.__init__

    def new_init(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        attach_actions(self)
    InfoBar.__init__ = new_init
    InfoBar._nro_hooked = True
    inst = getattr(InfoBar, "instance", None)
    if inst is not None:
        attach_actions(inst, running=True)


def attach_actions(screen, running=False):
    try:
        amap = ActionMap(["NodeRedOverlayHotkeyActions"], make_actions(), -10)
        screen["NodeRedOverlayHotkeyActions"] = amap
        if running:
            amap.execBegin()
    except Exception as e:
        print(LOG, "Tastenbelegung nicht aktiv:", e)


_remote_busy = [False]


def toggle_from_remote():
    """Sichtbar -> ausblenden + 'stop'; nichts sichtbar -> 'start' an Node-RED."""
    if _controller is None:
        return
    if _controller.isShown("overlay") or _controller.isShown("popup"):
        _controller.hide("all")
        notify_nodered("stop")
    else:
        notify_nodered("start")


def notify_nodered(action):
    url = to_native(cfg.nodered_url.value).strip()
    if not url:
        feedback("Keine Node-RED-Adresse eingestellt")
        return
    if _remote_busy[0]:
        return
    _remote_busy[0] = True
    body = {"aktion": action, "quelle": "fernbedienung"}
    token = to_native(cfg.token.value).strip()
    if token:
        body["token"] = token
    data = json.dumps(body)
    if not PY2:
        data = data.encode("utf-8")
    try:
        from twisted.web.client import Agent, FileBodyProducer
        from twisted.web.http_headers import Headers
        from io import BytesIO
        agent = Agent(reactor, connectTimeout=4)
        d = agent.request(b"POST", url.encode("utf-8") if not PY2 else url,
            Headers({b"Content-Type": [b"application/json"]}), FileBodyProducer(BytesIO(data)))
    except Exception as e:
        _remote_busy[0] = False
        feedback("Node-RED: %s" % to_native(e))
        return

    def ok(resp):
        _remote_busy[0] = False
        if resp.code >= 300:
            feedback("Node-RED antwortet mit Fehler %d" % resp.code)

    def fail(err):
        _remote_busy[0] = False
        print(LOG, "Node-RED nicht erreichbar:", err.getErrorMessage())
        feedback("Node-RED nicht erreichbar")
    d.addCallbacks(ok, fail)


def feedback(msg):
    if _controller is None:
        return
    try:
        _controller.show(build_params({"mode": "popup", "title": "Node-RED Overlay", "text": msg,
            "timeout": 4, "bgcolor": "#C92A2A"}))
    except Exception as e:
        print(LOG, msg, e)


def extensions_toggle(session, **kwargs):
    toggle_from_remote()


# ---------------------------------------------------------------------------
# Plugin-Einstieg
# ---------------------------------------------------------------------------
def sessionstart(reason, **kwargs):
    global _controller
    session = kwargs.get("session")
    if reason == 0 and session is not None and _controller is None:
        _controller = OverlayController(session)
        start_server()
        if load_keymap():
            install_infobar_hook()


def main(session, **kwargs):
    session.open(NodeRedOverlaySetup)


def Plugins(**kwargs):
    return [
        PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionstart),
        PluginDescriptor(name="Node-RED Overlay",
            description="Einblendungen aus Node-RED - Einstellungen",
            where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main),
        PluginDescriptor(name="Node-RED Overlay ein/aus",
            description="Rotation starten oder Einblendungen ausblenden",
            where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=extensions_toggle),
    ]
