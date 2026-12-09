# -*- coding: utf-8 -*-
#
# NodeRedOverlay  -  Version 1.4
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
#     GET      /api/debug   Diagnose: Bildschirme, Ebenen, sichtbare Boxen
# - Ein-/Ausblenden per Fernbedienungstaste im TV-Bild (meldet start/stop an Node-RED)
# - Bilder (Fotos) und Symbole/Logos aus dem Heimnetz (JPG, PNG)
# - anthrazitfarbene, halbtransparente Box mit runden Ecken unten rechts, weisse Schrift,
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
try:
    from enigma import ePicLoad
except ImportError:
    ePicLoad = None

from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
import Screens.Standby
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.Pixmap import Pixmap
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
VERSION = "1.5"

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
# Eigene Taste bei der Wiedergabe von Aufnahmen (MoviePlayer): dort sind kurze Farbtasten meist belegt
HOTKEYS_PLAY = [("off", "aus"), ("same", "wie im Live-TV"), ("red_long", "Rot (lang)"), ("green_long", "Grün (lang)"),
    ("yellow_long", "Gelb (lang)"), ("blue_long", "Blau (lang)"), ("text_long", "TEXT (lang)"),
    ("info_long", "INFO (lang)"), ("help_long", "HELP (lang)")]
cfg.hotkey_play = ConfigSelection(default="off", choices=HOTKEYS_PLAY)
cfg.zposition = ConfigInteger(default=100, limits=(1, 999))   # Ebene der Box: hoeher = vor anderen Bildschirmen
cfg.nodered_url = ConfigText(default="http://192.168.178.102:1880/vu-overlay/taste", fixed_size=False)
cfg.icon_size = ConfigInteger(default=56, limits=(16, 200))
cfg.image_height = ConfigInteger(default=240, limits=(40, 700))
cfg.images_lan_only = ConfigYesNo(default=True)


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
    p["image"] = to_native(data.get("image", "")).strip()
    p["icon"] = to_native(data.get("icon", "")).strip()
    p["icon_size"] = to_int(data.get("icon_size"), cfg.icon_size.value, 16, 200)
    p["image_height"] = to_int(data.get("image_height"), cfg.image_height.value, 40, 700)
    for key in ("image", "icon"):
        if p[key]:
            check_image_source(p[key])
    if not p["text"].strip() and not p["title"].strip() and not p["image"]:
        raise ValueError("kein Inhalt angegeben (text, title oder image)")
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
# Bilder und Symbole
# ---------------------------------------------------------------------------
IMAGE_MAX_BYTES = 3 * 1024 * 1024
IMAGE_TIMEOUT = 8
_img_counter = [0]


def _is_lan_host(host):
    host = (host or "").lower().strip("[]")
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith((".local", ".lan", ".fritz.box", ".home", ".internal")):
        return True
    parts = host.split(".")
    if len(parts) == 4 and all(x.isdigit() for x in parts):
        a, b = int(parts[0]), int(parts[1])
        return a == 10 or a == 127 or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31) or (a == 169 and b == 254)
    return "." not in host          # Rechnername ohne Domain, z. B. "nodered"


def check_image_source(src):
    """Erlaubt: http(s)-Adressen (standardmaessig nur Heimnetz) oder Dateien auf der Box."""
    if src.startswith("/"):
        if ".." in src or not src.lower().endswith((".png", ".jpg", ".jpeg")):
            raise ValueError("Bilddatei muss .png oder .jpg sein: %s" % src)
        return
    low = src.lower()
    if not (low.startswith("http://") or low.startswith("https://")):
        raise ValueError("Bildadresse muss mit http:// beginnen: %s" % src)
    host = low.split("://", 1)[1].split("/", 1)[0].split("@")[-1]
    host = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    if cfg.images_lan_only.value and not _is_lan_host(host):
        raise ValueError("Bilder sind nur aus dem Heimnetz erlaubt (Einstellung im Plugin-Menü): %s" % host)


def fetch_images(params, done):
    """Laedt icon/image herunter; ruft done({key: pfad oder None}) auf, wenn alles fertig ist."""
    jobs = [k for k in ("icon", "image") if params.get(k)]
    results = {}
    if not jobs:
        done(results)
        return
    pending = [len(jobs)]

    def finish(key, path):
        results[key] = path
        pending[0] -= 1
        if pending[0] == 0:
            done(results)

    for key in jobs:
        src = params[key]
        if src.startswith("/"):
            finish(key, src if os.path.isfile(src) else None)
        else:
            _img_counter[0] += 1
            download(src, "/tmp/NodeRedOverlay_%s_%d.img" % (key, _img_counter[0] % 20), lambda path, k=key: finish(k, path))


def download(url, target, cb):
    state = {"done": False}

    def once(path):
        if not state["done"]:
            state["done"] = True
            cb(path)
    try:
        from twisted.web.client import Agent, RedirectAgent, readBody
        agent = RedirectAgent(Agent(reactor, connectTimeout=5))
        d = agent.request(b"GET", url.encode("utf-8") if not PY2 else url)
    except Exception as e:
        print(LOG, "Bild nicht ladbar:", e)
        once(None)
        return
    timer = reactor.callLater(IMAGE_TIMEOUT, d.cancel)

    def got_response(resp):
        if resp.code != 200:
            raise ValueError("HTTP %d" % resp.code)
        length = resp.length if isinstance(resp.length, int) else 0
        if length > IMAGE_MAX_BYTES:
            raise ValueError("Bild zu gross (%d Bytes)" % length)
        return readBody(resp)

    def got_body(body):
        if len(body) > IMAGE_MAX_BYTES:
            raise ValueError("Bild zu gross")
        with open(target, "wb") as f:
            f.write(body)
        return target

    def ok(path):
        if timer.active():
            timer.cancel()
        once(path)

    def fail(err):
        if timer.active():
            timer.cancel()
        print(LOG, "Bild nicht ladbar:", url, err.getErrorMessage())
        once(None)
    d.addCallback(got_response)
    d.addCallback(got_body)
    d.addCallbacks(ok, fail)


def load_pixmap(path, w, h):
    """Bild skaliert (Seitenverhaeltnis bleibt) laden; gibt (pixmap, breite, hoehe) oder None zurueck."""
    if not path or ePicLoad is None:
        return None
    try:
        pl = ePicLoad()
        pl.setPara((w, h, 1, 1, False, 1, "#00000000"))
        if pl.startDecode(path, 0, 0, False) != 0:
            return None
        ptr = pl.getData()
        if ptr is None:
            return None
        try:
            sz = ptr.size()
            pw, ph = sz.width(), sz.height()
        except Exception:
            pw, ph = w, h
        return ptr, pw, ph
    except Exception as e:
        print(LOG, "Bild nicht darstellbar:", e)
        return None


# ---------------------------------------------------------------------------
# Die Box auf dem Bildschirm
# ---------------------------------------------------------------------------
def zposition():
    try:
        return max(1, min(999, int(cfg.zposition.value)))
    except Exception:
        return 100


SKIN_HEAD = """<screen name="NodeRedOverlayBox" position="0,0" size="%(w)d,%(h)d" flags="wfNoBorder" backgroundColor="#FF000000" zPosition="%(z)d">"""
SKIN_BG_CANVAS = """<widget source="canvas" render="Canvas" position="0,0" size="%(w)d,%(h)d" zPosition="0" />"""
SKIN_BG_LABEL = """<widget name="bg" position="0,0" size="%(w)d,%(h)d" backgroundColor="%(bg)s" zPosition="0" />"""
SKIN_TEXT = """<widget name="icon" position="%(pad)d,%(pad)d" size="%(isz)d,%(isz)d" zPosition="2" alphatest="blend" />
    <widget name="image" position="%(pad)d,%(pad)d" size="%(inner)d,%(imgh)d" zPosition="2" alphatest="blend" />
    <widget name="title2" position="%(tx1)d,%(pad)d" size="%(tw)d,%(h)d" font="%(tfont)s;%(tfs)d" foregroundColor="%(fg)s" backgroundColor="%(bg)s" transparent="1" zPosition="1" />
    <widget name="title" position="%(tx)d,%(pad)d" size="%(tw)d,%(h)d" font="%(tfont)s;%(tfs)d" foregroundColor="%(fg)s" backgroundColor="%(bg)s" transparent="1" zPosition="2" />
    <widget name="text" position="%(xx)d,%(pad)d" size="%(xw)d,%(h)d" font="Regular;%(fs)d" foregroundColor="%(fg)s" backgroundColor="%(bg)s" transparent="1" zPosition="2" />
</screen>"""


class NodeRedOverlayBox(Screen):
    def __init__(self, session, params, files=None):
        desk = getDesktop(0).size()
        self.params = params
        files = files or {}
        self.box_width = min(params["width"], desk.width() - 20)
        self.inner = max(self.box_width - 2 * params["padding"], 20)
        self.max_height = desk.height() - params["margin_bottom"] - 20
        self.box_height = self.max_height
        self.use_canvas = HAS_CANVAS and params["radius"] > 0
        self.fake_bold = TITLE_FONT is None
        pad = params["padding"]
        self.gap = max(pad // 2, 4)
        self.isz = min(params["icon_size"], self.inner // 2)
        self.icon_pix = load_pixmap(files.get("icon"), self.isz, self.isz)
        self.image_pix = load_pixmap(files.get("image"), self.inner, params["image_height"])
        shift = (self.isz + self.gap) if self.icon_pix else 0
        self.title_x, self.title_w = pad + shift, self.inner - shift
        beside = self.icon_pix is not None and self.image_pix is None
        self.text_x, self.text_w = (self.title_x, self.title_w) if beside else (pad, self.inner)
        Screen.__init__(self, session)
        self.skinName = "NodeRedOverlayBox_dynamic"
        values = {
            "w": self.box_width, "h": self.max_height, "inner": self.inner, "z": zposition(),
            "pad": pad, "bg": params["bg"], "fg": params["fg"],
            "fs": params["fontsize"], "tfs": params["titlefontsize"], "tfont": TITLE_FONT or "Regular",
            "isz": self.isz, "imgh": params["image_height"],
            "tx": self.title_x, "tx1": self.title_x + 1, "tw": self.title_w, "xx": self.text_x, "xw": self.text_w,
        }
        self.skin = "\n\t".join([SKIN_HEAD % values, (SKIN_BG_CANVAS if self.use_canvas else SKIN_BG_LABEL) % values, SKIN_TEXT % values])
        if self.use_canvas:
            self["canvas"] = CanvasSource()
        else:
            self["bg"] = Label("")
        self["title"] = Label(params["title"])
        self["title2"] = Label(params["title"] if self.fake_bold else "")
        self["text"] = Label(params["text"])
        self["icon"] = Pixmap()
        self["image"] = Pixmap()

    def relayout(self):
        """Elemente anordnen und Hoehe anpassen (wird nach instantiateDialog aufgerufen)."""
        pad = self.params["padding"]
        gap = self.gap
        has_title = bool(self.params["title"].strip())
        has_text = bool(self.params["text"].strip())
        y = pad

        def place_label(name, x, w, y):
            inst = self[name].instance
            inst.resize(eSize(w, self.max_height))
            h = inst.calculateSize().height() + 6
            h = min(h, max(self.max_height - y - pad, 10))
            inst.resize(eSize(w, h))
            inst.move(ePoint(x, y))
            return h

        if self.icon_pix:
            ptr, pw, ph = self.icon_pix
            self["icon"].instance.setPixmap(ptr)
            self["icon"].instance.resize(eSize(pw, ph))
            self["icon"].instance.move(ePoint(pad + (self.isz - pw) // 2, pad + (self.isz - ph) // 2))
        else:
            self["icon"].hide()
        if has_title:
            th = place_label("title", self.title_x, self.title_w, y)
            if self.fake_bold:
                self["title2"].instance.resize(eSize(self.title_w, th))
                self["title2"].instance.move(ePoint(self.title_x + 1, y))
            y += th
        else:
            self["title"].hide()
        if not has_title or not self.fake_bold:
            self["title2"].hide()
        if self.icon_pix and (self.image_pix or not has_text):
            y = max(y, pad + self.isz)
        if self.image_pix:
            ptr, pw, ph = self.image_pix
            if y > pad:
                y += gap
            self["image"].instance.setPixmap(ptr)
            self["image"].instance.resize(eSize(pw, ph))
            self["image"].instance.move(ePoint(pad + (self.inner - pw) // 2, y))
            y += ph
        else:
            self["image"].hide()
        if has_text:
            if y > pad:
                y += gap
            y += place_label("text", self.text_x, self.text_w, y)
        else:
            self["text"].hide()
        if self.icon_pix:
            y = max(y, pad + self.isz)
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
        self.shown_with = {"popup": None, "overlay": None}    # (params, files) zum Neuzeichnen
        self._front_pending = False
        self.texts = {"popup": "", "overlay": ""}
        self.generation = {}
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
        self.generation[slot] = self.generation.get(slot, 0) + 1
        if params.get("image") or params.get("icon"):
            gen = self.generation[slot]

            def done(files):
                if self.generation.get(slot) == gen and not Screens.Standby.inStandby:
                    self._display(params, files)
            fetch_images(params, done)
            return {"shown": slot, "loading": True,
                "timeout": params["timeout"] if slot == "popup" else params["overlay_timeout"]}
        return self._display(params, {})

    def _display(self, params, files):
        slot = params["mode"]
        self._destroy(slot)
        dlg = self.session.instantiateDialog(NodeRedOverlayBox, params, files)
        dlg.relayout()
        self.dialogs[slot] = dlg
        self.shown_with[slot] = (params, files)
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
        result = {"shown": slot, "width": dlg.box_width, "height": dlg.box_height, "timeout": timeout}
        if params.get("image"):
            result["image"] = dlg.image_pix is not None
        if params.get("icon"):
            result["icon"] = dlg.icon_pix is not None
        return result

    def hide(self, target="all"):
        if target not in ("popup", "overlay", "all"):
            raise ValueError("target muss 'popup', 'overlay' oder 'all' sein")
        targets = ("popup", "overlay") if target == "all" else (target,)
        for t in targets:
            self.generation[t] = self.generation.get(t, 0) + 1    # laufende Bild-Ladevorgaenge verwerfen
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
            "zposition": zposition(),
            "rounded": HAS_CANVAS,
            "bold_font": TITLE_FONT is not None,
        }

    def isShown(self, slot):
        return self.dialogs.get(slot) is not None

    def bring_to_front(self):
        """Sichtbare Boxen neu erzeugen, damit sie vor einem gerade geoeffneten Bildschirm liegen
        (z. B. beim Start der Wiedergabe). Timer und Anzeigedauer laufen unveraendert weiter."""
        if self._front_pending:
            return
        if not any(self.dialogs.values()):
            return
        self._front_pending = True

        def redo():
            self._front_pending = False
            for slot in ("overlay", "popup"):
                old = self.dialogs.get(slot)
                data = self.shown_with.get(slot)
                if old is None or data is None or Screens.Standby.inStandby:
                    continue
                params, files = data
                try:
                    dlg = self.session.instantiateDialog(NodeRedOverlayBox, params, files)
                    dlg.relayout()
                    self.dialogs[slot] = dlg
                    old.hide()
                    self.session.deleteDialog(old)
                except Exception as e:
                    print(LOG, "Nach-vorn-holen fehlgeschlagen:", e)
                    continue
            self._position()
            for slot in ("overlay", "popup"):
                if self.dialogs.get(slot) is not None:
                    self.dialogs[slot].show()
        try:
            reactor.callLater(0.3, redo)      # erst nachdem der neue Bildschirm aufgebaut ist
        except Exception:
            redo()

    def debug(self):
        """Diagnose fuer die Fehlersuche: welcher Bildschirm aktiv ist und auf welcher Ebene alles liegt."""
        def info(dlg):
            d = {"class": dlg.__class__.__name__, "shown": bool(getattr(dlg, "shown", False))}
            try:
                for k, v in getattr(dlg, "skinAttributes", None) or []:
                    if k in ("zPosition", "position", "size"):
                        d[k] = to_native(v) if not isinstance(v, (int, tuple)) else v
            except Exception:
                pass
            try:
                pos, size = dlg.instance.position(), dlg.instance.size()
                d["position"] = "%d,%d" % (pos.x(), pos.y())
                d["size"] = "%d,%d" % (size.width(), size.height())
            except Exception:
                pass
            return d
        sess = self.session
        stack = []
        try:
            stack = [info(x[0] if isinstance(x, tuple) else x) for x in getattr(sess, "dialog_stack", [])]
        except Exception:
            pass
        cur = getattr(sess, "current_dialog", None)
        boxes = {}
        for slot, dlg in self.dialogs.items():
            if dlg is not None:
                b = info(dlg)
                b["zPosition"] = zposition()
                boxes[slot] = b
        return {"version": VERSION, "zposition": zposition(), "current_screen": info(cur) if cur is not None else None,
                "dialog_stack": stack, "boxes": boxes, "playback": is_playback_screen(cur),
                "hotkey": to_native(cfg.hotkey.value), "hotkey_play": to_native(cfg.hotkey_play.value),
                "standby": bool(Screens.Standby.inStandby)}

    def _destroy(self, slot):
        dlg = self.dialogs.get(slot)
        self.dialogs[slot] = None
        self.shown_with[slot] = None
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
ENDPOINTS = ["/api/show", "/api/hide", "/api/status", "/api/debug"]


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
            elif path == "/api/debug":
                result = self.controller.debug()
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
            getConfigListEntry("Taste bei Wiedergabe von Aufnahmen", cfg.hotkey_play),
            getConfigListEntry("Node-RED-Adresse für die Taste", cfg.nodered_url),
            getConfigListEntry("Größe von Symbolen/Logos (Pixel)", cfg.icon_size),
            getConfigListEntry("Maximale Bildhöhe (Pixel)", cfg.image_height),
            getConfigListEntry("Bilder nur aus dem Heimnetz", cfg.images_lan_only),
            getConfigListEntry("Hintergrundfarbe", cfg.bgcolor),
            getConfigListEntry("Deckkraft Hintergrund (%)", cfg.opacity),
            getConfigListEntry("Schriftfarbe", cfg.textcolor),
            getConfigListEntry("Ebene der Box (höher = weiter vorn)", cfg.zposition),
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
    <map context="NodeRedOverlayPlaybackActions">
%s
    </map>
</keymap>
""" % "\n".join('        <key id="KEY_%s" mapto="p_%s_%s" flags="%s" />' % (k.upper(), k, f, f)
                   for k in ("red", "green", "yellow", "blue", "text", "info", "help") for f in ("m", "b", "l"))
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


def key_event(key, flag, where="live"):
    """Gibt 1 zurueck, wenn die Taste von uns verarbeitet wurde, sonst 0 (normale Funktion).
    where: "live" = Fernsehbild (InfoBar), "play" = Wiedergabe einer Aufnahme (MoviePlayer)."""
    mode = cfg.hotkey.value
    if where == "play" and cfg.hotkey_play.value != "same":
        mode = cfg.hotkey_play.value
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


def make_actions(where="live"):
    acts = {}
    if where == "play":
        for key in ("red", "green", "yellow", "blue", "text", "info", "help"):
            for flag in ("m", "b", "l"):
                acts["p_%s_%s" % (key, flag)] = (lambda k=key, f=flag: key_event(k, f, "play"))
        return acts
    for key in ("green", "yellow", "text"):
        for flag in ("m", "b", "l"):
            acts["%s_%s" % (key, flag)] = (lambda k=key, f=flag: key_event(k, f))
    return acts


def _movieplayer_class():
    try:
        from Screens.InfoBar import MoviePlayer
        return MoviePlayer
    except Exception:
        return None


def is_playback_screen(screen):
    mp = _movieplayer_class()
    if screen is None:
        return False
    if mp is not None and isinstance(screen, mp):
        return True
    return "MoviePlayer" in screen.__class__.__name__


def install_infobar_hook():
    """Haengt die Tastenbelegung an das Fernsehbild (InfoBar) und an die Wiedergabe (MoviePlayer)."""
    try:
        from Screens.InfoBar import InfoBar
    except Exception as e:
        print(LOG, "InfoBar nicht gefunden:", e)
        return
    mp = _movieplayer_class()
    if not getattr(InfoBar, "_nro_hooked", False):
        orig_init = InfoBar.__init__

        def new_init(self, *args, **kwargs):
            orig_init(self, *args, **kwargs)
            if not is_playback_screen(self):          # falls ein Player von InfoBar abgeleitet ist
                attach_actions(self, "live")
        InfoBar.__init__ = new_init
        InfoBar._nro_hooked = True
        inst = getattr(InfoBar, "instance", None)
        if inst is not None:
            attach_actions(inst, "live", running=True)
    if mp is not None and not getattr(mp, "_nro_hooked", False):
        orig_mp_init = mp.__init__

        def new_mp_init(self, *args, **kwargs):
            orig_mp_init(self, *args, **kwargs)
            attach_actions(self, "play")
        mp.__init__ = new_mp_init
        mp._nro_hooked = True
    elif mp is None:
        print(LOG, "MoviePlayer nicht gefunden - Taste nur im Live-TV")


def attach_actions(screen, where="live", running=False):
    name = "NodeRedOverlayHotkeyActions" if where == "live" else "NodeRedOverlayPlaybackActions"
    try:
        amap = ActionMap([name], make_actions(where), -10)
        screen[name] = amap
        if running:
            amap.execBegin()
    except Exception as e:
        print(LOG, "Tastenbelegung nicht aktiv:", e)
    # Wird dieser Bildschirm (wieder) aktiv, sichtbare Boxen nach vorn holen
    try:
        hooks = getattr(screen, "onExecBegin", None)
        if hooks is not None:
            hooks.append(lambda: _controller is not None and _controller.bring_to_front())
    except Exception as e:
        print(LOG, "Nach-vorn-holen nicht aktiv:", e)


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
