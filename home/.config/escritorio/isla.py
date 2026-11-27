#!/usr/bin/env python3
"""Isla: notificador propio (sustituye a xfce4-notifyd).

Una capsula de cristal arriba a la derecha, bajo los iconos de la barra, que cambia de forma segun
lo que toque, como la Dynamic Island del iPhone:
  - musica      capsula fina unos segundos al cambiar de cancion (MPRIS); clic = trae el reproductor
  - progreso    notificacion con hint "value": pildora oro dentro de la capsula;
                al pasar el raton se amplia con el detalle y los botones
  - osd         volumen / brillo (hint value + x-canonical-private-synchronous)
  - tarjeta     notificacion con botones: tarjeta iOS (cabecera APP · hora, boton
                principal en oro); clic en la tarjeta = accion "default"
  - simple      sin botones: tarjeta media que se recoge sola
Clic derecho = descartar. Raton encima = no caduca.

Servicio D-Bus org.freedesktop.Notifications (especificacion 1.2).
Ventana normal (no override-redirect) con forma recortada: picom pone el desenfoque y la
sombra siguiendo la forma (clase Isla excluida solo de las esquinas de picom).
"""
import html
import json
import math
import os
import re
import signal
import subprocess
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Gio, GdkPixbuf, Pango, PangoCairo
import cairo

sys.path.insert(0, "@HOME@/.config/polybar")
import dunemenu as DM

PIDF = "/tmp/isla.pid"
HIST = os.path.expanduser("~/.cache/isla-historial.json")   # avisos pasados (los lee el menu de la campana)
ICONOS = os.path.expanduser("~/.cache/isla-iconos")
DNDF = os.path.expanduser("~/.cache/isla-no-molestar")
ESTADO = "/tmp/isla-estado"          # "nuevos dnd" para el icono de la barra
FIFO = "/tmp/isla-barra.fifo"        # despierta al script de la barra
HIST_MAX = 60
Z = 1.2                      # tamaño (1.0 = el de las maquetas; +20 % a peticion)
TOP = 34                     # borde superior de la isla (barra 28 + 6)
DERECHA = 12                 # margen con el borde derecho de la pantalla (la isla crece hacia la izquierda)
ANCHO_MAX, ALTO_MAX = 440, 230
DEPURA = False
ORO = (0.980, 0.675, 0.286)
ORO_V = (1.0, 0.80, 0.45)
OSC = (0.11, 0.06, 0.02)
CREMA, ARENA, ARENA_SEC = DM.CREMA, DM.ARENA, DM.ARENA_SEC
CRISTAL = 0.62               # negro sobre el desenfoque de picom
MUSICA_SEG = 5.0             # segundos que se ve la capsula de musica al cambiar de cancion

XML = """
<node>
  <interface name="org.freedesktop.Notifications">
    <method name="Notify">
      <arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
      <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
      <arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/>
    </method>
    <method name="CloseNotification"><arg type="u" direction="in"/></method>
    <method name="GetCapabilities"><arg type="as" direction="out"/></method>
    <method name="GetServerInformation">
      <arg type="s" direction="out"/><arg type="s" direction="out"/>
      <arg type="s" direction="out"/><arg type="s" direction="out"/>
    </method>
    <signal name="NotificationClosed"><arg type="u"/><arg type="u"/></signal>
    <signal name="ActionInvoked"><arg type="u"/><arg type="s"/></signal>
  </interface>
  <interface name="org.dune.Isla">
    <method name="Historial"><arg type="s" direction="out"/></method>
    <method name="Visto"/>
    <method name="Borrar"/>
    <method name="Quitar"><arg type="s" direction="in"/></method>
    <method name="Abrir"><arg type="s" direction="in"/></method>
    <method name="PonerDnd"><arg type="b" direction="in"/></method>
    <method name="Dnd"><arg type="b" direction="out"/></method>
    <method name="Bajando"><arg type="s" direction="out"/></method>
    <method name="Hueco"><arg type="s" direction="in"/><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  </interface>
</node>"""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ---------------- iconos ----------------
TEMA = Gtk.IconTheme.get_default()


def icono_tema(nombre, px):
    if not nombre:
        return None
    try:
        if nombre.startswith("file://"):
            nombre = GLib.filename_from_uri(nombre)[0]
        if nombre.startswith("/"):
            return GdkPixbuf.Pixbuf.new_from_file_at_scale(nombre, px, px, True)
        if TEMA.has_icon(nombre):
            return TEMA.load_icon(nombre, px, Gtk.IconLookupFlags.FORCE_SIZE)
    except GLib.Error:
        pass
    return None


def icono_escritorio(entrada, px):
    if not entrada:
        return None
    try:
        info = Gio.DesktopAppInfo.new(entrada if entrada.endswith(".desktop") else entrada + ".desktop")
    except TypeError:
        info = None
    if info and info.get_icon():
        ic = info.get_icon()
        if isinstance(ic, Gio.ThemedIcon):
            for n in ic.get_names():
                p = icono_tema(n, px)
                if p:
                    return p
        elif isinstance(ic, Gio.FileIcon):
            return icono_tema(ic.get_file().get_path(), px)
    return icono_tema(entrada.lower(), px)


def pixbuf_de_datos(v):
    """hint image-data / icon_data: (w, h, stride, alpha, bps, canales, bytes)."""
    try:
        w, h, st, alfa, bps, _n, datos = v
        return GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(datos)), GdkPixbuf.Colorspace.RGB,
                                               alfa, bps, w, h, st)
    except Exception:
        return None


def limpiar(s):
    s = re.sub(r"<[^>]+>", "", s or "")
    return html.unescape(s).strip()


# ---------------- dibujo ----------------
_MEDIR = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))

def texto(cr, s, x, cy, size, w=400, col=CREMA, align="l", alpha=1, ancho=None, esp=0):
    return DM.texto(cr, s, x, cy, size, w, col, align, esp, alpha, ancho=ancho)


def parrafo(cr, s, x, y, size, ancho, lineas, col, alpha=1):
    """Texto partido en lineas (como mucho 'lineas', con ...). Devuelve el alto.
    cr=None: solo mide."""
    lay = PangoCairo.create_layout(cr if cr is not None else _MEDIR)
    PangoCairo.context_set_font_options(lay.get_context(), DM.FOPT)
    fd = Pango.FontDescription(DM.FONT)
    fd.set_absolute_size(size * Pango.SCALE)
    lay.set_font_description(fd)
    lay.set_text(s, -1)
    lay.set_width(int(ancho * Pango.SCALE))
    lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    lay.set_ellipsize(Pango.EllipsizeMode.END)
    lay.set_height(-lineas)
    if cr is not None:
        cr.move_to(x, y)
        cr.set_source_rgba(*col, alpha)
        PangoCairo.show_layout(cr, lay)
        cr.new_path()
    return lay.get_pixel_extents()[1].height


def pildora(cr, x, y, w, h, v, icono=None, nombre=None, num=None, a=1.0, etiqueta=None):
    """v=None: sin porcentaje conocido -> una franja de oro recorre la pildora."""
    r = h / 2
    indet = v is None
    xk = x + w * (0.0 if indet else max(0, min(1, v)))
    DM.redondo(cr, x, y, w, h, r)
    cr.set_source_rgba(1, 1, 1, .08 * a)
    cr.fill()
    DM.redondo(cr, x + .5, y + .5, w - 1, h - 1, r - .5)
    cr.set_source_rgba(*ARENA, .14 * a)
    cr.set_line_width(1)
    cr.stroke()
    cr.save()
    DM.redondo(cr, x, y, w, h, r)
    cr.clip()
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgba(0, *ORO_V, a)
    g.add_color_stop_rgba(1, *ORO, a)
    cr.rectangle(x, y, xk - x, h)
    cr.set_source(g)
    cr.fill()
    if indet:
        t = (time.monotonic() * .55) % 1.0
        c = x - w * .35 + (w * 1.7) * t
        gb = cairo.LinearGradient(c - w * .3, 0, c + w * .3, 0)
        gb.add_color_stop_rgba(0, *ORO, 0)
        gb.add_color_stop_rgba(.5, *ORO_V, .55 * a)
        gb.add_color_stop_rgba(1, *ORO, 0)
        cr.rectangle(x, y, w, h)
        cr.set_source(gb)
        cr.fill()
    cr.restore()
    fs = max(11.0, h * .40)
    for dentro in (True, False):
        cr.save()
        DM.redondo(cr, x, y, w, h, r)
        cr.clip()
        if dentro:
            cr.rectangle(x, y, xk - x, h)
        else:
            cr.rectangle(xk, y, x + w - xk, h)
        cr.clip()
        col = OSC if dentro else CREMA
        if icono:
            DM.icono(cr, icono, x + h * .58, y + h / 2, h * .5, col if dentro else ORO, alpha=a)
        if nombre:
            texto(cr, nombre, x + h * 1.05, y + h / 2, fs, 600, col, alpha=a, ancho=w - h * 1.05 - 52)
        if etiqueta:
            texto(cr, etiqueta, x + w - h * .45, y + h / 2, fs * .95, 600, col, "r", alpha=a)
        elif num is not None:
            DM.numero(cr, str(num), x + w - h * .45, y + h / 2 - fs * .55, fs * 1.1, align="r",
                      brillo=False, color=col, alpha=a)
        cr.restore()


def boton(cr, x, y, w, h, txt, principal, hover, pulsado, a):
    DM.redondo(cr, x, y, w, h, h / 2)
    if principal:
        g = cairo.LinearGradient(0, y, 0, y + h)
        g.add_color_stop_rgba(0, *DM.mezcla(ORO_V, CREMA, .3 * hover), a)
        g.add_color_stop_rgba(1, *DM.mezcla(ORO, ORO_V, .4 * hover), a)
        cr.set_source(g)
    else:
        cr.set_source_rgba(1, 1, 1, (.10 + .08 * hover + .06 * pulsado) * a)
    cr.fill()
    texto(cr, txt, x + w / 2, y + h / 2, 13, 700, OSC if principal else CREMA, "c", alpha=a, ancho=w - 16)


def mb(b):
    if b >= 1e9:
        return f"{b / 1e9:.1f} GB".replace(".", ",")
    if b >= 1e6:
        return f"{b / 1e6:.0f} MB"
    return f"{b / 1e3:.0f} KB"


def hace(t0):
    s = time.time() - t0
    if s < 60:
        return "AHORA"
    if s < 3600:
        return f"HACE {int(s // 60)} MIN"
    return time.strftime("%H:%M", time.localtime(t0))


def barras(cr, x, cy, t, a):
    for i in range(5):
        hh = 6 + 11 * (0.5 + 0.5 * math.sin(t * (5.1 + i * 1.3) + i * 1.7))
        DM.redondo(cr, x + i * 5.5, cy - hh / 2, 3, hh, 1.5)
        cr.set_source_rgba(*ORO, .95 * a)
        cr.fill()


# ---------------- notificacion ----------------
class Aviso:
    def __init__(self, nid, app, icono, resumen, cuerpo, acciones, hints, caduca):
        self.id = nid
        self.actualizar(app, icono, resumen, cuerpo, acciones, hints, caduca)
        self.t0 = time.time()
        self.visto = None          # cuando se enseño por primera vez
        self.indet = False         # progreso sin porcentaje (descarga de tamaño desconocido)
        self.etiqueta = None       # texto en vez de numero dentro de la pildora

    def actualizar(self, app, icono, resumen, cuerpo, acciones, hints, caduca):
        self.app = app or ""
        self.resumen = limpiar(resumen)
        self.cuerpo = limpiar(cuerpo)
        self.acciones = [(acciones[i], acciones[i + 1]) for i in range(0, len(acciones) - 1, 2)]
        self.botones = [(k, l) for k, l in self.acciones if k != "default" and l][:3]
        self.default = any(k == "default" for k, _ in self.acciones)
        self.hints = hints
        self.urgencia = int(hints.get("urgency", 1))
        v = hints.get("value")
        self.valor = None if v is None else max(0, min(100, int(v)))
        sync = hints.get("x-canonical-private-synchronous") or hints.get("synchronous")
        self.osd = self.valor is not None and (bool(sync) or self.app in (
            "xfce4-power-manager", "Xfce4-power-manager", "xfce4-pulseaudio-plugin", "Volume"))
        txt = f"{self.app} {icono} {self.resumen}".lower()
        self.brillo = "bright" in txt or "brillo" in txt
        self.pix = None
        for h in ("image-data", "image_data", "icon_data"):
            if h in hints:
                self.pix = pixbuf_de_datos(hints[h])
                if self.pix:
                    break
        if self.pix is None:
            self.pix = icono_tema(hints.get("image-path") or hints.get("image_path") or icono, 48)
        if self.pix is None:
            self.pix = icono_escritorio(hints.get("desktop-entry") or self.app, 48)
        if caduca == 0 or (self.urgencia == 2 and caduca < 0):
            self.duracion = None                       # no caduca
        elif caduca > 0:
            self.duracion = caduca / 1000
        elif self.osd:
            self.duracion = 1.6
        elif self.valor is not None:
            self.duracion = 3.0 if self.valor >= 100 else 8.0
        elif self.botones:
            self.duracion = 10.0
        else:
            self.duracion = 5.0
        self.restante = self.duracion   # segundos hasta caducar (cuenta solo mientras se ve sin raton)

    @property
    def tipo(self):
        if self.osd:
            return "osd"
        if self.valor is not None:
            return "progreso"
        return "tarjeta" if self.botones else "simple"


# ---------------- musica (MPRIS) ----------------
class Musica:
    def __init__(self, bus, avisar):
        self.bus, self.avisar = bus, avisar
        self.players = {}          # nombre de bus -> dict(estado, titulo, artista, entrada, ident)
        self.dueños = {}           # nombre unico (:1.x) -> nombre MPRIS
        self.hasta = 0.0           # la capsula solo se ve unos segundos al cambiar de cancion / darle a play
        bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                             "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE, self.on_dueño)
        bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             "/org/mpris/MediaPlayer2", None, Gio.DBusSignalFlags.NONE, self.on_props)
        try:
            r = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                              "ListNames", None, None, Gio.DBusCallFlags.NONE, 2000, None)
            for n in r.unpack()[0]:
                if n.startswith("org.mpris.MediaPlayer2."):
                    self.añadir(n)
        except GLib.Error:
            pass

    def añadir(self, nombre):
        p = {"estado": "Stopped", "titulo": "", "artista": "", "entrada": "", "ident": nombre.split(".")[-1]}
        self.players[nombre] = p
        for iface, props in (("org.mpris.MediaPlayer2", ("DesktopEntry", "Identity")),
                             ("org.mpris.MediaPlayer2.Player", ("PlaybackStatus", "Metadata"))):
            for prop in props:
                try:
                    r = self.bus.call_sync(nombre, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties",
                                           "Get", GLib.Variant("(ss)", (iface, prop)), None,
                                           Gio.DBusCallFlags.NONE, 1000, None)
                    self.aplicar(p, {prop: r.unpack()[0]})
                except GLib.Error:
                    pass
        self.avisar()

    def aplicar(self, p, cambios):
        if "PlaybackStatus" in cambios:
            p["estado"] = cambios["PlaybackStatus"]
        if "Metadata" in cambios:
            md = cambios["Metadata"]
            p["titulo"] = md.get("xesam:title", "") or ""
            art = md.get("xesam:artist", "")
            p["artista"] = ", ".join(art) if isinstance(art, list) else (art or "")
        if "DesktopEntry" in cambios:
            p["entrada"] = cambios["DesktopEntry"] or ""
        if "Identity" in cambios:
            p["ident"] = cambios["Identity"] or p["ident"]

    def on_dueño(self, bus, emisor, ruta, iface, señal, params):
        nombre, viejo, nuevo = params.unpack()
        if not nombre.startswith("org.mpris.MediaPlayer2."):
            return
        if nuevo:
            self.dueños[nuevo] = nombre
            self.añadir(nombre)
        else:
            self.players.pop(nombre, None)
            self.avisar()

    def on_props(self, bus, emisor, ruta, iface, señal, params):
        i, cambios, _inv = params.unpack()
        if not i.startswith("org.mpris.MediaPlayer2"):
            return
        nombre = self.dueños.get(emisor)
        if nombre is None:                      # el emisor es el nombre unico: buscar a quien pertenece
            for n in list(self.players):
                try:
                    r = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                           "GetNameOwner", GLib.Variant("(s)", (n,)), None,
                                           Gio.DBusCallFlags.NONE, 500, None)
                    self.dueños[r.unpack()[0]] = n
                except GLib.Error:
                    pass
            nombre = self.dueños.get(emisor)
        if nombre and nombre in self.players:
            p = self.players[nombre]
            antes = (p["estado"], p["titulo"], p["artista"])
            self.aplicar(p, cambios)
            if p["estado"] == "Playing" and p["titulo"] and (p["estado"], p["titulo"], p["artista"]) != antes:
                self.hasta = time.time() + MUSICA_SEG
                GLib.timeout_add(int(MUSICA_SEG * 1000) + 50, lambda: self.avisar() and False)
            self.avisar()

    def mostrar(self):
        """Lo que sale en la capsula: solo durante unos segundos tras el cambio."""
        if time.time() < self.hasta:
            return self.sonando()
        return None, None

    def sonando(self):
        for n, p in self.players.items():
            if p["estado"] == "Playing" and p["titulo"]:
                return n, p
        return None, None


# ---------------- ventana ----------------
class Isla(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.set_wmclass("isla", "Isla")
        self.set_title("isla")
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.set_accept_focus(False)
        self.set_focus_on_map(False)
        self.stick()
        self.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.W, self.H = int(ANCHO_MAX * Z), int(ALTO_MAX * Z)
        self.huecos = {}                        # desplegables abiertos: la isla se pone debajo
        self.set_size_request(self.W, self.H)
        self.da = Gtk.DrawingArea()
        self.da.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                           | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                           | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.da.connect("draw", self.on_draw)
        self.da.connect("button-press-event", self.on_press)
        self.da.connect("button-release-event", self.on_release)
        self.da.connect("motion-notify-event", self.on_motion)
        self.da.connect("enter-notify-event", self.on_enter)
        self.da.connect("leave-notify-event", self.on_leave)
        self.add(self.da)
        self.connect("realize", lambda *a: self.colocar())

        self.avisos = {}           # id -> Aviso (orden de llegada)
        self.sig_id = 1
        self.actual = None         # ("aviso", id) | ("musica", nombre) | None
        self.forma = [160.0, 36.0, 18.0]   # ancho, alto, radio actuales (se animan hacia el objetivo)
        self.alfa = 0.0            # opacidad del contenido
        self.raton = False
        self.ampliado = False      # progreso ampliado con el raton encima
        self.hover_btn = -1
        self.pulsado = -1
        self.zonas = []            # (x0, y0, x1, y1, clave) de los botones
        self.tick = None
        self.t_prev = None
        self.visible_ = False

        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        nodo = Gio.DBusNodeInfo.new_for_xml(XML)
        self.bus.register_object("/org/freedesktop/Notifications", nodo.interfaces[0], self.on_llamada, None, None)
        self.bus.register_object("/org/freedesktop/Notifications", nodo.interfaces[1], self.on_isla, None, None)
        self.hist = self.cargar_hist()
        self.dnd = os.path.exists(DNDF)
        os.makedirs(ICONOS, exist_ok=True)
        if not os.path.exists(FIFO):
            os.mkfifo(FIFO)
        self.publicar()
        self.quitar_notifyd()
        Gio.bus_own_name_on_connection(self.bus, "org.freedesktop.Notifications",
                                       Gio.BusNameOwnerFlags.REPLACE,
                                       lambda *a: log("nombre adquirido"),
                                       lambda *a: (log("nombre perdido: salgo"), Gtk.main_quit()))
        self.musica = Musica(self.bus, self.elegir)
        self.internas = {}         # id -> {clave: funcion}: avisos que crea la propia isla
        self.bajando = {}          # ruta .part -> seguimiento de la descarga en curso
        self.pendientes = set()    # temporales vistos que estan a punto de empezar a seguirse
        self.sondeo_bajadas = None
        self.vigilar_descargas()
        GLib.timeout_add(250, self.reloj)

    # ---------- descargas (los navegadores no avisan al sistema al terminar) ----------
    TEMPORALES = (".part", ".crdownload", ".download", ".tmp", ".partial")

    def vigilar_descargas(self):
        ruta = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or os.path.expanduser("~/Descargas")
        try:
            self.mon_desc = Gio.File.new_for_path(ruta).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self.mon_desc.connect("changed", self.on_descarga)
        except GLib.Error as e:
            log("no puedo vigilar", ruta, e.message)
            return
        # las que ya estaban bajando al arrancar
        for n in os.listdir(ruta):
            p = os.path.join(ruta, n)
            if n.endswith(self.TEMPORALES) and time.time() - os.path.getmtime(p) < 30:
                GLib.idle_add(lambda p=p: self.empezar_bajada(p))

    @staticmethod
    def nombre_limpio(parte):
        """'Tomo 13.K7RMgxj8.cbr.part' -> 'Tomo 13.cbr' (Firefox mete un sufijo al azar)."""
        n = parte
        for t in Isla.TEMPORALES:
            if n.endswith(t):
                n = n[: -len(t)]
        return re.sub(r"\.[A-Za-z0-9]{8}(?=\.[^.]+$)", "", n)

    def empezar_bajada(self, ruta):
        if ruta in self.bajando:
            return False
        try:
            tam = os.path.getsize(ruta)            # el .part puede desaparecer en cualquier momento
        except OSError:
            return False
        nid = self.nuevo_id()
        a = Aviso(nid, "Descargas", "folder-download", self.nombre_limpio(os.path.basename(ruta)), "",
                  ["carpeta", "Ver en carpeta"], {"value": GLib.Variant("i", 0).unpack()}, 0)
        a.indet, a.duracion, a.restante = True, None, None
        a.etiqueta = mb(tam)
        self.avisos[nid] = a
        carpeta = os.path.dirname(ruta)
        self.internas[nid] = {"carpeta": lambda: subprocess.Popen(["nautilus", carpeta])}
        self.bajando[ruta] = {"id": nid, "t": time.monotonic(), "tam": tam, "vel": 0.0,
                              "t0": time.time()}
        log("bajando", os.path.basename(ruta))
        if self.sondeo_bajadas is None:
            self.sondeo_bajadas = GLib.timeout_add(700, self.sondear_bajadas)
        self.elegir()
        return False

    def sondear_bajadas(self):
        ahora = time.monotonic()
        for ruta, b in list(self.bajando.items()):
            a = self.avisos.get(b["id"])          # None: la capsula se quito (sigue en el panel de la campana)
            try:
                tam = os.path.getsize(ruta)
            except OSError:                          # ya no esta: terminada (la renombraron) o cancelada
                if ahora - b.get("falta", ahora) > 2:
                    del self.bajando[ruta]
                    self.cerrar(b["id"], 1)
                else:
                    b.setdefault("falta", ahora)
                continue
            dt = max(.2, ahora - b["t"])
            v = (tam - b["tam"]) / dt
            b["vel"] = v if not b["vel"] else b["vel"] * .6 + v * .4
            b["t"], b["tam"] = ahora, tam
            b.pop("falta", None)
            if a is not None:
                a.etiqueta = mb(tam) + ("  ·  " + mb(b["vel"]) + "/s" if b["vel"] > 1024 else "")
                a.cuerpo = ""
        if self.visible_:
            self.da.queue_draw()
        if not self.bajando:
            self.sondeo_bajadas = None
            return False
        return True

    def on_descarga(self, mon, f, otro, ev):
        # Firefox / Chrome bajan a "x.part" / "x.crdownload" y al acabar lo renombran
        # empieza una descarga: el temporal aparece (creado, movido o renombrado) o se escribe en el
        # (Firefox no lo crea de golpe: lo mueve/renombra dentro de la carpeta)
        nuevo = None
        if ev in (Gio.FileMonitorEvent.CREATED, Gio.FileMonitorEvent.MOVED_IN, Gio.FileMonitorEvent.CHANGED,
                  Gio.FileMonitorEvent.CHANGES_DONE_HINT):
            nuevo = f
        elif ev == Gio.FileMonitorEvent.RENAMED and otro is not None:
            nuevo = otro
        if nuevo is not None and nuevo.get_basename().endswith(self.TEMPORALES) \
                and nuevo.get_path() not in self.bajando and nuevo.get_path() not in self.pendientes:
            self.pendientes.add(nuevo.get_path())
            GLib.timeout_add(300, lambda p=nuevo.get_path(): self.pendientes.discard(p) or self.empezar_bajada(p))
            if ev != Gio.FileMonitorEvent.RENAMED:
                return
        if ev not in (Gio.FileMonitorEvent.RENAMED, Gio.FileMonitorEvent.MOVED_IN):
            return
        if ev == Gio.FileMonitorEvent.RENAMED and f.get_path() in self.bajando:
            b = self.bajando.pop(f.get_path())
            self.cerrar(b["id"], 1)
        final = otro if ev == Gio.FileMonitorEvent.RENAMED else f
        viejo = f.get_basename() if ev == Gio.FileMonitorEvent.RENAMED else ""
        nombre = final.get_basename() if final else ""
        if not nombre or nombre.startswith(".") or nombre.endswith(self.TEMPORALES):
            return
        if ev == Gio.FileMonitorEvent.RENAMED and not viejo.endswith(self.TEMPORALES):
            return                                   # un renombrado normal, no una descarga
        ruta = final.get_path()
        GLib.timeout_add(400, lambda: self.aviso_descarga(ruta) and False)

    def aviso_descarga(self, ruta):
        if not os.path.exists(ruta):
            return False
        nombre = os.path.basename(ruta)
        pix = None
        try:
            info = Gio.File.new_for_path(ruta).query_info("standard::icon", 0, None)
            for n in info.get_icon().get_names():
                pix = icono_tema(n, 48)
                if pix:
                    break
        except (GLib.Error, AttributeError):
            pass
        nid = self.nuevo_id()
        a = Aviso(nid, "Descargas", "folder-download", "Descarga completada", nombre,
                  ["abrir", "Abrir", "carpeta", "Ver en carpeta"], {}, 10000)
        if pix:
            a.pix = pix
        self.avisos[nid] = a
        self.internas[nid] = {
            "abrir": lambda: subprocess.Popen(["xdg-open", ruta]),
            "carpeta": lambda: subprocess.Popen(["nautilus", "--select", ruta]),
        }
        log("descarga", nombre)
        self.al_historial(a, abrir=ruta)
        if self.dnd:
            del self.avisos[nid]
            self.internas.pop(nid, None)
            return False
        self.elegir()
        return False

    def quitar_notifyd(self):
        """Si xfce4-notifyd tiene ya los avisos (lo arranca XFCE al iniciar), se cierra para que entre la isla."""
        for _ in range(10):
            try:
                r = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                       "GetConnectionUnixProcessID",
                                       GLib.Variant("(s)", ("org.freedesktop.Notifications",)),
                                       GLib.VariantType("(u)"), Gio.DBusCallFlags.NONE, 1000, None)
                pid = r.unpack()[0]
                with open(f"/proc/{pid}/cmdline", "rb") as f:
                    if b"xfce4-notifyd" not in f.read():
                        return
                log("cierro xfce4-notifyd", pid)
                os.kill(pid, signal.SIGTERM)
                time.sleep(0.3)
            except Exception:
                return                                   # nadie tiene el nombre (o no se puede saber)

    # ---------- historial / no molestar ----------
    def cargar_hist(self):
        try:
            return json.load(open(HIST))[-HIST_MAX:]
        except (OSError, ValueError):
            return []

    def guardar_hist(self):
        try:
            tmp = HIST + ".tmp"
            json.dump(self.hist[-HIST_MAX:], open(tmp, "w"), ensure_ascii=False)
            os.replace(tmp, HIST)
        except OSError as e:
            log("historial", e)
        vivos = {h["hid"] for h in self.hist}
        for n in os.listdir(ICONOS):                 # iconos de entradas borradas
            if n[:-4] not in vivos:
                try:
                    os.remove(os.path.join(ICONOS, n))
                except OSError:
                    pass
        self.publicar()

    def al_historial(self, a, abrir=""):
        """Guarda un aviso (tarjeta o simple) en el historial; si se actualiza, lo sustituye."""
        clave = f"{os.getpid()}-{a.id}"
        self.hist = [h for h in self.hist if h["hid"] != clave]
        icono = ""
        if a.pix is not None:
            icono = os.path.join(ICONOS, clave + ".png")
            try:
                p = a.pix
                if max(p.get_width(), p.get_height()) > 64:
                    p = p.scale_simple(64, 64, GdkPixbuf.InterpType.BILINEAR)
                p.savev(icono, "png", [], [])
            except GLib.Error:
                icono = ""
        self.hist.append({"hid": clave, "app": a.app, "titulo": a.resumen, "cuerpo": a.cuerpo, "t": a.t0,
                          "nuevo": True, "icono": icono,
                          "entrada": a.hints.get("desktop-entry") or a.app, "abrir": abrir})
        self.guardar_hist()

    def quitar_hist(self, nid):
        clave = f"{os.getpid()}-{nid}"
        if any(h["hid"] == clave for h in self.hist):
            self.hist = [h for h in self.hist if h["hid"] != clave]
            self.guardar_hist()

    def publicar(self):
        nuevos = sum(1 for h in self.hist if h.get("nuevo"))
        try:
            open(ESTADO, "w").write(f"{nuevos} {int(self.dnd)}\n")
            fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
            os.write(fd, b"x\n")
            os.close(fd)
        except OSError:
            pass                                     # (nadie escuchando la fifo)

    def on_isla(self, con, emisor, ruta, iface, metodo, params, inv):
        try:
            r = None
            if metodo == "Historial":
                r = GLib.Variant("(s)", (json.dumps(self.hist, ensure_ascii=False),))
            elif metodo == "Visto":
                for h in self.hist:
                    h["nuevo"] = False
                self.guardar_hist()
            elif metodo == "Borrar":
                self.hist = []
                self.guardar_hist()
            elif metodo == "Quitar":
                hid = params.unpack()[0]
                self.hist = [h for h in self.hist if h["hid"] != hid]
                self.guardar_hist()
            elif metodo == "Abrir":
                hid = params.unpack()[0]
                h = next((h for h in self.hist if h["hid"] == hid), None)
                if h:
                    self.abrir_entrada(h)
                    self.hist = [x for x in self.hist if x["hid"] != hid]
                    self.guardar_hist()
            elif metodo == "PonerDnd":
                self.dnd = bool(params.unpack()[0])
                if self.dnd:
                    open(DNDF, "w").close()
                elif os.path.exists(DNDF):
                    os.remove(DNDF)
                self.publicar()
                self.elegir()
            elif metodo == "Dnd":
                r = GLib.Variant("(b)", (self.dnd,))
            elif metodo == "Hueco":                 # un desplegable abierto (w=0: cerrado)
                nombre, x, y, w, h = params.unpack()
                if w > 0 and h > 0:
                    self.huecos[nombre] = (x, y, w, h)
                else:
                    self.huecos.pop(nombre, None)
                self.colocar()
            elif metodo == "Bajando":               # descargas en curso, para el panel de la campana
                lista = [{"ruta": ruta, "nombre": self.nombre_limpio(os.path.basename(ruta)),
                          "tam": b["tam"], "vel": b["vel"], "t0": b.get("t0", 0)}
                         for ruta, b in self.bajando.items()]
                r = GLib.Variant("(s)", (json.dumps(lista, ensure_ascii=False),))
            inv.return_value(r)
        except Exception as e:
            log("error isla", metodo, repr(e))
            inv.return_dbus_error("org.freedesktop.DBus.Error.Failed", str(e))

    def abrir_entrada(self, h):
        """Clic en un aviso del historial: abre el archivo (descargas) o trae la aplicacion."""
        if h.get("abrir"):
            subprocess.Popen(["xdg-open", h["abrir"]])
            return
        e = (h.get("entrada") or "").removesuffix(".desktop")
        if not e:
            return
        r = subprocess.run(["wmctrl", "-xa", e], capture_output=True)
        if r.returncode != 0:
            subprocess.Popen(["gtk-launch", e], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # ---------- D-Bus ----------
    def on_llamada(self, con, emisor, ruta, iface, metodo, params, inv):
        try:
            if metodo == "Notify":
                inv.return_value(GLib.Variant("(u)", (self.notify(*params.unpack()),)))
            elif metodo == "CloseNotification":
                self.cerrar(params.unpack()[0], 3)
                inv.return_value(None)
            elif metodo == "GetCapabilities":
                inv.return_value(GLib.Variant("(as)", (["actions", "body", "body-markup", "icon-static",
                                                        "persistence", "x-canonical-private-synchronous"],)))
            elif metodo == "GetServerInformation":
                inv.return_value(GLib.Variant("(ssss)", ("Isla", "Dune", "1.0", "1.2")))
        except Exception as e:                       # nunca dejar al cliente colgado
            log("error", metodo, repr(e))
            if metodo == "Notify":
                inv.return_value(GLib.Variant("(u)", (0,)))
            else:
                inv.return_dbus_error("org.freedesktop.DBus.Error.Failed", str(e))

    def notify(self, app, reemplaza, icono, resumen, cuerpo, acciones, hints, caduca):
        # el reproductor que esta sonando ya sale en la capsula de musica: su aviso sobra
        _n, p = self.musica.sonando()
        if p and app and app.lower() in (p["ident"].lower(), p["entrada"].lower()) and not acciones:
            nid = reemplaza or self.nuevo_id()
            GLib.idle_add(self.elegir)
            return nid
        sync = hints.get("x-canonical-private-synchronous") or hints.get("synchronous")
        if not reemplaza and sync:                   # OSD: sustituye al anterior del mismo tipo
            for a in self.avisos.values():
                if (a.hints.get("x-canonical-private-synchronous") or a.hints.get("synchronous")) == sync:
                    reemplaza = a.id
                    break
        if reemplaza and reemplaza in self.avisos:
            a = self.avisos[reemplaza]
            a.actualizar(app, icono, resumen, cuerpo, acciones, hints, caduca)
            nid = reemplaza
        else:
            nid = reemplaza or self.nuevo_id()
            self.avisos[nid] = Aviso(nid, app, icono, resumen, cuerpo, acciones, hints, caduca)
        a = self.avisos[nid]
        log("aviso", nid, app, repr(resumen)[:60], a.tipo)
        if a.tipo in ("tarjeta", "simple"):
            if not hints.get("transient"):           # avisos de paso ("Copiado"): no van a la campana
                self.al_historial(a)
            if self.dnd and a.urgencia < 2:          # no molestar: solo al historial
                del self.avisos[nid]
                return nid
        GLib.idle_add(self.elegir)
        return nid

    def nuevo_id(self):
        n = self.sig_id
        self.sig_id += 1
        return n

    def cerrar(self, nid, motivo):
        if nid in self.avisos:
            log("cierra", nid, ["", "caduca", "descartada", "la app", ""][min(motivo, 4)])
            del self.avisos[nid]
            self.internas.pop(nid, None)
            self.bus.emit_signal(None, "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
                                 "NotificationClosed", GLib.Variant("(uu)", (nid, motivo)))
            self.elegir()

    def accion(self, nid, clave):
        f = self.internas.get(nid, {}).get(clave)
        if f:
            try:
                f()
            except OSError as e:
                log("accion", clave, e)
            return
        self.bus.emit_signal(None, "/org/freedesktop/Notifications", "org.freedesktop.Notifications",
                             "ActionInvoked", GLib.Variant("(us)", (nid, clave)))

    # ---------- que se enseña ----------
    def elegir(self):
        orden = sorted(self.avisos.values(), key=lambda a: a.t0)
        osd = [a for a in orden if a.tipo == "osd"]
        tarjetas = [a for a in orden if a.tipo in ("tarjeta", "simple")]
        progreso = [a for a in orden if a.tipo == "progreso"]
        nuevo = None
        if osd:
            nuevo = ("aviso", osd[-1].id)
        elif tarjetas:
            nuevo = ("aviso", tarjetas[0].id)
        elif progreso:
            nuevo = ("aviso", progreso[-1].id)
        else:
            n, _p = self.musica.mostrar()
            if n:
                nuevo = ("musica", n)
        if nuevo != self.actual:
            if nuevo is None or self.actual is None or nuevo[0] != self.actual[0] or nuevo[1] != self.actual[1]:
                self.alfa = 0.0                      # contenido nuevo: entra con fundido
            self.actual = nuevo
            self.ampliado = False
            self.hover_btn = self.pulsado = -1
        if nuevo and nuevo[0] == "aviso" and self.avisos[nuevo[1]].visto is None:
            self.avisos[nuevo[1]].visto = time.time()
        if nuevo and not self.visible_:
            self.forma = [160.0, 36.0, 18.0]
            self.alfa = 0.0
            self.visible_ = True
            self.set_opacity(1)
            self.show_all()
            self.colocar()
        self.animar()
        return False

    def objetivo(self):
        """(ancho, alto, radio) de lo que toca enseñar."""
        if self.actual is None:
            return 160.0, 36.0, 18.0
        if self.actual[0] == "musica":
            return 330.0, 44.0, 22.0
        a = self.avisos.get(self.actual[1])
        if a is None:
            return 160.0, 36.0, 18.0
        if a.tipo == "osd":
            return 300.0, 44.0, 22.0
        if a.tipo == "progreso" and not self.ampliado:
            return 360.0, 44.0, 22.0
        if a.tipo == "simple":
            return 380.0, self.alto_simple(a), 26.0
        return 400.0, self.alto_tarjeta(a), 26.0

    def alto_simple(self, a):
        h = parrafo(None, a.cuerpo, 0, 0, 12.5, 380 - 88, 2, CREMA) if a.cuerpo else 0
        return max(70.0, 50 + h + 14) if a.cuerpo else 62.0

    def alto_tarjeta(self, a):
        h = 52 + 12
        if a.cuerpo:
            h += parrafo(None, a.cuerpo, 0, 0, 13.5, 400 - 36, 3, CREMA) + 4
        if a.tipo == "progreso":
            h += 34
        if a.botones:
            h += 46
        return float(h + 12)

    # ---------- animacion ----------
    def animar(self):
        if self.tick is None and self.get_realized():
            self.t_prev = None
            self.tick = self.da.add_tick_callback(self.paso)
        elif self.tick is None:
            GLib.idle_add(self.animar)

    def paso(self, w, reloj):
        t = reloj.get_frame_time() / 1e6
        dt = 0.016 if self.t_prev is None else min(0.05, t - self.t_prev)
        self.t_prev = t
        tw, th, tr = self.objetivo()
        k = 1 - math.exp(-dt * 16)
        quieto = True
        for i, v in enumerate((tw, th, tr)):
            d = v - self.forma[i]
            if abs(d) > .3:
                self.forma[i] += d * k
                quieto = False
            else:
                self.forma[i] = v
        cerca = abs(self.forma[0] - tw) + abs(self.forma[1] - th)
        objetivo_alfa = 0.0 if self.actual is None else (1.0 if cerca < 30 else 0.0)
        if abs(self.alfa - objetivo_alfa) > .01:
            self.alfa += (objetivo_alfa - self.alfa) * (1 - math.exp(-dt * 18))
            quieto = False
        else:
            self.alfa = objetivo_alfa
        self.recortar()
        self.da.queue_draw()
        musica = self.actual is not None and self.actual[0] == "musica"
        if self.actual is None and quieto:
            self.visible_ = False
            self.hide()
            self.set_opacity(1)                      # por si se fue arrastrada
            self.tick = None
            return False
        a = self.avisos.get(self.actual[1]) if self.actual and self.actual[0] == "aviso" else None
        if a is not None and a.indet:
            musica = True                            # el brillo de la descarga se mueve: seguir
        if quieto and not musica:                    # (la musica sigue: barras animadas)
            self.tick = None
            return False
        return True

    def caja(self):
        w, h, r = (v * Z for v in self.forma)
        return self.W - w, 0.0, w, h, r

    def recortar(self):
        """Forma de la ventana = la capsula (picom difumina y pone sombra solo ahi)."""
        win = self.get_window()
        if win is None:
            return
        x, y, w, h, r = self.caja()
        reg = cairo.Region()
        for yy in range(int(math.ceil(h))):
            dy = 0.0
            if yy < r:
                dy = r - math.sqrt(max(0.0, r * r - (r - yy - .5) ** 2))
            elif yy > h - r:
                dy = r - math.sqrt(max(0.0, r * r - (yy + .5 - (h - r)) ** 2))
            x0 = int(round(x + dy))
            x1 = int(round(x + w - dy))
            if x1 > x0:
                reg.union(cairo.RectangleInt(x0, yy, x1 - x0, 1))
        win.shape_combine_region(reg, 0, 0)
        win.input_shape_combine_region(reg, 0, 0)

    def colocar(self):
        """Arriba a la derecha; si hay un desplegable abierto debajo, la isla baja hasta
        justo debajo de el (deslizandose) para no taparlo."""
        d = Gdk.Display.get_default()
        mon = d.get_primary_monitor() or d.get_monitor(0)
        g = mon.get_geometry()
        x = g.x + g.width - self.W - DERECHA
        y = g.y + TOP
        for hx, hy, hw, hh in getattr(self, "huecos", {}).values():
            if hx < x + self.W and hx + hw > x:
                y = max(y, hy + hh + 10)
        self.y_obj = y
        if (getattr(self, "arr", None) or {}).get("movida") or getattr(self, "lanzando", False):
            return
        if not self.visible_ or getattr(self, "y_act", None) is None:
            self.y_act = y
            self.move(x, y)
            return
        if not getattr(self, "deslizando", False):
            self.deslizando = True
            GLib.timeout_add(16, self.deslizar, x)

    def deslizar(self, x):
        dy = self.y_obj - self.y_act
        if abs(dy) < 1:
            self.y_act = self.y_obj
            self.deslizando = False
        else:
            self.y_act += dy * .25
        self.move(x, round(self.y_act))
        return self.deslizando

    # ---------- reloj: caducidad ----------
    def reloj(self):
        ahora = time.time()
        if self.actual and self.actual[0] == "aviso":
            a = self.avisos.get(self.actual[1])
            if a and a.restante is not None and not self.raton:
                a.restante -= 0.25
                if a.restante <= 0:
                    self.cerrar(a.id, 1)
                    return True
        # los de progreso que no se ven tambien caducan
        for a in list(self.avisos.values()):
            if a.tipo == "progreso" and (self.actual is None or self.actual[1] != a.id) and a.restante is not None:
                a.restante -= 0.25
                if a.restante <= 0:
                    self.cerrar(a.id, 1)
        if self.visible_:
            self.da.queue_draw()                     # "HACE N MIN"
        return True

    # ---------- dibujo ----------
    def on_draw(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        x, y, cw, ch, r = self.caja()
        DM.redondo(cr, x, y, cw, ch, r)
        cr.set_source_rgba(0, 0, 0, CRISTAL)
        cr.fill()
        DM.redondo(cr, x + .5, y + .5, cw - 1, ch - 1, r - .5)
        cr.set_source_rgba(*ORO, .30)
        cr.set_line_width(1)
        cr.stroke()
        g = cairo.LinearGradient(x, 0, x + cw, 0)
        for t, al in ((0, 0), (.5, .16), (1, 0)):
            g.add_color_stop_rgba(t, 1, 1, 1, al)
        cr.rectangle(x + r, y + 1, max(0, cw - 2 * r), 1)
        cr.set_source(g)
        cr.fill()
        if self.actual is None or self.alfa < .02:
            return True
        cr.save()
        DM.redondo(cr, x, y, cw, ch, r)
        cr.clip()
        tw, th, _tr = self.objetivo()
        cr.translate(self.W - tw * Z, 0)
        cr.scale(Z, Z)
        self.zonas = []
        if self.actual[0] == "musica":
            self.pinta_musica(cr, tw, th)
        else:
            a = self.avisos.get(self.actual[1])
            if a:
                getattr(self, "pinta_" + ("progreso_amp" if a.tipo == "progreso" and self.ampliado
                                          else a.tipo))(cr, a, tw, th)
        cr.restore()
        return True

    def app_icono(self, cr, pix, x, y, s, r=None, a=1.0):
        if pix is None:
            DM.icono(cr, DM.IC["music"], x + s / 2, y + s / 2, s * .8, ARENA, alpha=a)
            return
        cr.save()
        if r:
            DM.redondo(cr, x, y, s, s, r)
            cr.clip()
        cr.translate(x, y)
        cr.scale(s / pix.get_width(), s / pix.get_height())
        Gdk.cairo_set_source_pixbuf(cr, pix, 0, 0)
        cr.paint_with_alpha(a)
        cr.restore()

    def cabecera(self, cr, a, w, al):
        self.app_icono(cr, a.pix, 18, 16, 18, 5, al)
        DM.rotulo(cr, (a.app or "AVISO").upper(), 44, 25, 9.5, ARENA_SEC, alpha=al, espacio=2.2)
        DM.rotulo(cr, hace(a.t0), w - 18, 25, 9.5, ARENA_SEC, "r", alpha=al, espacio=2.2)

    def pinta_musica(self, cr, w, h):
        al = self.alfa
        _n, p = self.musica.sonando()
        if not p:
            return
        pix = icono_escritorio(p["entrada"] or p["ident"], 32)
        self.app_icono(cr, pix, 7, 6, 32, 16, al)
        t = p["titulo"] + (" — " + p["artista"] if p["artista"] else "")
        texto(cr, t, 48, h / 2, 13.5, 600, CREMA, alpha=al, ancho=w - 100)
        barras(cr, w - 42, h / 2, time.monotonic(), al)

    def pinta_osd(self, cr, a, w, h):
        ic = DM.IC["sol"] if a.brillo else DM.IC["spkx" if a.valor == 0 else "spk"]
        pildora(cr, 8, 7, w - 16, 30, a.valor / 100, icono=ic, nombre="Brillo" if a.brillo else "Volumen",
                num=a.valor, a=self.alfa)

    def pinta_progreso(self, cr, a, w, h):
        al = self.alfa
        self.app_icono(cr, a.pix, 9, 8, 28, None, al)
        texto(cr, a.resumen or a.app, 46, h / 2, 13.5, 600, CREMA, alpha=al, ancho=130)
        pildora(cr, 186, 11, w - 186 - 12, 22, None if a.indet else a.valor / 100, num=a.valor,
                etiqueta=a.etiqueta, a=al)

    def pinta_progreso_amp(self, cr, a, w, h):
        al = self.alfa
        self.cabecera(cr, a, w, al)
        texto(cr, a.resumen, 18, 52, 15, 700, CREMA, alpha=al, ancho=w - 36)
        y = 64
        if a.cuerpo:
            y += 4 + parrafo(cr, a.cuerpo, 18, y + 2, 13.5, w - 36, 3, ARENA, .85 * al)
        pildora(cr, 18, y + 4, w - 36, 26, None if a.indet else a.valor / 100, num=a.valor,
                etiqueta=a.etiqueta, a=al)
        self.botonera(cr, a, w, y + 38, al)

    def pinta_simple(self, cr, a, w, h):
        al = self.alfa
        self.app_icono(cr, a.pix, 16, 15, 40, 10, al)
        DM.rotulo(cr, (a.app or "AVISO").upper(), 68, 21, 9, ARENA_SEC, alpha=al, espacio=2.2)
        DM.rotulo(cr, hace(a.t0), w - 20, 21, 9, ARENA_SEC, "r", alpha=al, espacio=2.2)
        texto(cr, a.resumen, 68, 40, 14.5, 700, CREMA, alpha=al, ancho=w - 88)
        if a.cuerpo:
            parrafo(cr, a.cuerpo, 68, 50, 12.5, w - 88, 2, ARENA, .85 * al)

    def pinta_tarjeta(self, cr, a, w, h):
        al = self.alfa
        self.cabecera(cr, a, w, al)
        texto(cr, a.resumen, 18, 52, 15.5, 700, CREMA, alpha=al, ancho=w - 36)
        y = 64
        if a.cuerpo:
            y += 4 + parrafo(cr, a.cuerpo, 18, y, 13.5, w - 36, 3, ARENA, .9 * al)
        self.botonera(cr, a, w, y + 8, al)

    def botonera(self, cr, a, w, y, al):
        if not a.botones:
            return
        n = len(a.botones)
        bw = (w - 36 - 10 * (n - 1)) / n
        for i, (clave, etiqueta) in enumerate(a.botones):
            bx = 18 + i * (bw + 10)
            boton(cr, bx, y, bw, 34, etiqueta, i == 0, 1.0 if self.hover_btn == i else 0.0,
                  1.0 if self.pulsado == i else 0.0, al)
            # zona en coordenadas de la ventana
            ox = self.W - self.objetivo()[0] * Z
            self.zonas.append((ox + bx * Z, y * Z, ox + (bx + bw) * Z, (y + 34) * Z, clave, i))

    # ---------- raton ----------
    def boton_en(self, x, y):
        for x0, y0, x1, y1, clave, i in self.zonas:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return i, clave
        return -1, None

    def on_enter(self, w, e):
        self.raton = True
        if self.actual and self.actual[0] == "aviso":
            a = self.avisos.get(self.actual[1])
            if a and a.tipo == "progreso":
                self.ampliado = True
                self.animar()
        return False

    def on_leave(self, w, e):
        if e.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.raton = False
        self.hover_btn = -1
        if self.ampliado:
            self.ampliado = False
            self.animar()
        self.da.queue_draw()
        return False

    # ---------- arrastrar a izquierda o derecha: la borra ----------
    ARR_UMBRAL = 70        # px de arrastre para soltarla y que se vaya

    def on_motion(self, w, e):
        arr = getattr(self, "arr", None)
        if DEPURA and arr is not None:
            log("DEP motion", round(e.x_root), int(e.state), arr.get("movida"))
        if arr is not None and e.state & Gdk.ModifierType.BUTTON1_MASK:
            dx = e.x_root - arr["x0"]
            if abs(dx) > 6:
                arr["movida"] = True
            if arr["movida"]:
                arr["dx"] = dx
                self.move(arr["wx"] + round(dx), arr["wy"])
                self.set_opacity(max(.2, 1 - abs(dx) / 260))
                if self.pulsado != -1:
                    self.pulsado = -1
                    self.da.queue_draw()
            return False
        i, _c = self.boton_en(e.x, e.y)
        if i != self.hover_btn:
            self.hover_btn = i
            self.da.queue_draw()
        return False

    def on_press(self, w, e):
        if DEPURA:
            log("DEP press", e.button, e.type, round(e.x_root))
        if e.button == 1 and e.type == Gdk.EventType.BUTTON_PRESS and not getattr(self, "lanzando", False):
            wx, wy = self.get_position()
            self.arr = {"x0": e.x_root, "wx": wx, "wy": wy, "dx": 0.0, "movida": False}
        if e.button == 1:
            self.pulsado, _c = self.boton_en(e.x, e.y)
            self.da.queue_draw()
        return True

    def soltar_arrastre(self, arr):
        """Fin del arrastre: lejos -> sale volando hacia ese lado y se borra; cerca -> vuelve."""
        dx = arr["dx"]
        lado = 1 if dx > 0 else -1
        act = self.actual
        if abs(dx) < self.ARR_UMBRAL or act is None:
            def volver():
                arr["dx"] *= .6
                if abs(arr["dx"]) < 1:
                    self.move(arr["wx"], arr["wy"])
                    self.set_opacity(1)
                    self.colocar()
                    return False
                self.move(arr["wx"] + round(arr["dx"]), arr["wy"])
                self.set_opacity(max(.2, 1 - abs(arr["dx"]) / 260))
                return True
            GLib.timeout_add(16, volver)
            return
        self.lanzando = True

        def volar():
            arr["dx"] += lado * 38
            op = max(0.0, 1 - abs(arr["dx"]) / 300)
            self.move(arr["wx"] + round(arr["dx"]), arr["wy"])
            self.set_opacity(op)
            if op > 0:
                return True
            if act[0] == "musica":
                self.musica.hasta = 0.0
                self.elegir()
            elif act[1] in self.avisos:
                self.quitar_hist(act[1])
                self.cerrar(act[1], 2)
            self.y_act = None
            self.colocar()                       # vuelve a su sitio (invisible) para el siguiente
            if self.actual is not None:
                self.set_opacity(1)
            self.lanzando = False
            return False
        GLib.timeout_add(16, volar)

    def on_release(self, w, e):
        if DEPURA:
            log("DEP release", e.button, round(e.x_root), getattr(self, "arr", None))
        arr, self.arr = getattr(self, "arr", None), None
        if e.button == 1 and arr is not None and arr["movida"]:
            self.pulsado = -1
            self.soltar_arrastre(arr)
            return True
        act = self.actual
        if act is None:
            return True
        if act[0] == "musica":
            if e.button == 1:
                _n, p = self.musica.sonando()
                if p:
                    clase = p["entrada"] or p["ident"]
                    subprocess.Popen(["wmctrl", "-xa", clase], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        a = self.avisos.get(act[1])
        if a is None:
            return True
        if e.button == 3:                       # derecho: la borra (tambien del historial)
            self.quitar_hist(a.id)
            self.cerrar(a.id, 2)
            return True
        if e.button != 1:
            return True
        i, clave = self.boton_en(e.x, e.y)
        pulsado, self.pulsado = self.pulsado, -1
        if i >= 0 and i == pulsado:
            self.accion(a.id, clave)
            self.cerrar(a.id, 2)
        elif i < 0:                             # izquierdo en el cuerpo: la abre
            if a.default:
                self.accion(a.id, "default")
            elif a.tipo != "progreso":
                clave = f"{os.getpid()}-{a.id}"
                h = next((h for h in self.hist if h["hid"] == clave), None)
                self.abrir_entrada(h or {"entrada": a.hints.get("desktop-entry") or a.app})
            if a.tipo != "progreso" or a.default:
                self.quitar_hist(a.id)
                self.cerrar(a.id, 2)
        self.da.queue_draw()
        return True


def main():
    try:
        viejo = int(open(PIDF).read())
        if viejo != os.getpid() and "isla.py" in open(f"/proc/{viejo}/cmdline").read():
            os.kill(viejo, signal.SIGTERM)
            time.sleep(.3)
    except (OSError, ValueError):
        pass
    open(PIDF, "w").write(str(os.getpid()))
    Isla()
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    log("isla en marcha")
    Gtk.main()


if __name__ == "__main__":
    main()
