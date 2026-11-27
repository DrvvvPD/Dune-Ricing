#!/usr/bin/env python3
"""Widgets de escritorio (inspirados en Desk Widgets de whoissaaif, MIT): calendario
con la agenda, tiempo, musica, temporizador y notas. Un solo proceso GTK.

Mismo cristal que menus/agenda (menulib.draw_glass), Overpass, iconos Phosphor,
naranja solo para lo importante. Tamaños de Apple (170 / 364 pt) a la escala de
la pantalla (x1.25).

  widgets.py            arranca (pid en /tmp/deskwidgets.pid). Viven en el escritorio,
                        siempre por debajo de las ventanas.
"""
import os, sys, json, math, time, signal, datetime, threading, hashlib, subprocess, urllib.request
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Gdk, GLib, Gio, Pango, PangoCairo, GdkPixbuf, GdkX11, Wnck
import cairo
try:
    from PIL import Image, ImageFilter, ImageChops   # el halo del reloj (si no hay PIL, sin halo)
except ImportError:
    Image = None

sys.path.insert(0, "@HOME@/.config/polybar")
import menulib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dunedig                                     # los numeros del reloj cartel (estilo Dune)
from menulib import draw_glass

# ---------------- ajustes ----------------
def _ajustes():
    """~/.config/dune/ajustes.json: nombre, ciudad, ine (municipio de AEMET, solo España) y lat/lon."""
    a = {"nombre": "", "ciudad": "", "ine": "", "lat": None, "lon": None}
    try:
        with open(os.path.expanduser("~/.config/dune/ajustes.json")) as f:
            a.update(json.load(f))
    except (OSError, ValueError):
        pass
    return a


AJUSTES = _ajustes()
CIUDAD = (AJUSTES["ciudad"] or "Madrid", str(AJUSTES["ine"] or ""))   # tiempo: nombre, codigo INE (vacio = Open-Meteo)
FUENTE_TIEMPO = "AEMET" if CIUDAD[1] else "OPEN-METEO"
X0, Y0 = 40, 60                             # esquina de la columna de widgets
U = 1.25                                    # pt de Apple -> px de esta pantalla
SMALL = int(170 * U)                        # 212
GAP = int(24 * U) + 1                       # 31  (2 pequeños + hueco = 1 mediano)
MED = 2 * SMALL + GAP                       # 455
PAD = int(16 * U)                           # 20
TIMER_MIN = 25                              # temporizador por defecto
Z = 1.15                                    # tamaño de todos los widgets (1.0 = Apple)

COL = 553                                   # ancho de la columna (x Z = 636 px, recuadro rojo)
GRANDE_H = 260                              # alto del reloj Dune (x Z = 299 px)
CUADRO = 245                                # tiempo y notas: cuadrados apilados bajo el reloj
ZC = Z * 1.15 * 1.15 * 1.05                 # ...con zoom propio (+15 % dos veces, +5 %: 245 x ZC = 391 px)
DUNE = "Dune Rise"                          # ~/.local/share/fonts/DuneRise (OFL), sin tildes
NOMBRE = AJUSTES["nombre"] or os.environ.get("USER", "").capitalize()

PIDF = "/tmp/deskwidgets.pid"
NOTAS_AGENDA = os.path.expanduser("~/.local/share/agenda/notas.json")
DATA = os.path.expanduser("~/.local/share/deskwidgets")
CACHE = os.path.expanduser("~/.cache/deskwidgets")
os.makedirs(DATA, exist_ok=True)
os.makedirs(CACHE, exist_ok=True)

FG = (0.961, 0.961, 0.969)
SEC = (0.596, 0.596, 0.616)      # #98989d
DIM = (0.42, 0.42, 0.42)         # #6b6b6b
LINE = (1, 1, 1, 0.10)
ACC = (1.0, 0.416, 0.0)          # #ff6a00
FONT = "Overpass"
ICONOS = "Phosphor-Fill"

DIAS = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
INICIALES = ["L", "M", "X", "J", "V", "S", "D"]
MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]


# ---------------- dibujo ----------------
FOPT = cairo.FontOptions()
FOPT.set_antialias(cairo.ANTIALIAS_GRAY)        # sobre cristal: sin subpixel (bordes de color)
FOPT.set_hint_style(cairo.HINT_STYLE_SLIGHT)


def texto(cr, s, x, y, size, weight=400, color=FG, align="l", ancho=None, fam=FONT,
          alpha=1.0, tachado=False, espacio=0):
    """Escribe s con la parte superior en y. Devuelve (ancho, alto) en px."""
    lay = PangoCairo.create_layout(cr)
    PangoCairo.context_set_font_options(lay.get_context(), FOPT)
    fd = Pango.FontDescription(fam)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    if tachado:
        lay.set_markup(f"<s>{GLib.markup_escape_text(s)}</s>", -1)
    else:
        lay.set_text(s, -1)
    if espacio:
        at = Pango.AttrList()
        at.insert(Pango.attr_letter_spacing_new(int(espacio * Pango.SCALE)))
        lay.set_attributes(at)
    if ancho:
        lay.set_width(int(ancho * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.END)
    w, h = lay.get_pixel_size()
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    cr.move_to(x, y)
    cr.set_source_rgba(*color[:3], alpha)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()               # que el siguiente arco no arrastre una linea desde aqui
    return w, h


def texto_centrado(cr, s, x, cy, size, weight=400, color=FG, align="l", espacio=0, alpha=1.0, fam=FONT):
    """Como texto(), pero centrado en vertical en cy por la TINTA (no por la caja de
    linea, que deja mayusculas y minusculas descolocadas). Devuelve el ancho."""
    lay = PangoCairo.create_layout(cr)
    PangoCairo.context_set_font_options(lay.get_context(), FOPT)
    fd = Pango.FontDescription(fam)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    lay.set_text(s, -1)
    if espacio:
        at = Pango.AttrList()
        at.insert(Pango.attr_letter_spacing_new(int(espacio * Pango.SCALE)))
        lay.set_attributes(at)
    ink, logi = lay.get_pixel_extents()
    w = logi.width - espacio                  # sin el espacio de despues de la ultima letra
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    cr.move_to(x, cy - ink.y - ink.height / 2)
    cr.set_source_rgba(*color[:3], alpha)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()
    return w


def icono(cr, cp, x, y, size, color=FG, align="l", alpha=1.0):
    return texto(cr, chr(cp), x, y, size, color=color, align=align, fam=ICONOS, alpha=alpha)


def redondo(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


# --- estetica "cartel de Dune" (la del reloj): crema/arena, mayusculas espaciadas
CREMA = (0.988, 0.949, 0.851)       # #fcf2d9
ARENA = (0.976, 0.886, 0.741)       # #f9e2bd
ARENA_SEC = (0.80, 0.72, 0.61)      # secundario, gris arena
ARENA_GLOW = (0.953, 0.812, 0.635)  # #f3cfa2
OJOS_CIAN = (0.165, 0.847, 0.816)   # #2ad8d0: cian de los ojos de la figura del fondo


def numero_dune(cr, txt, x, y, H, align="l", esp=0.30, t=None, brillo=True):
    """Numero con la tipografia del reloj cartel: trazo fino crema->arena y un
    resplandor arenoso suave (trazos anchos y tenues, sin rasterizar). Devuelve el ancho."""
    t = max(P_MIN_TRAZO, dunedig.P["T"] * H) if t is None else t
    w = dunedig.ancho(txt, H, esp)
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    if brillo and Image is not None:
        cr.save()
        surf, ix, iy = _brillo_dune(cr, txt, x, y, H, esp, t)
        cr.identity_matrix()
        cr.set_source_rgba(*ARENA_GLOW, 0.55)
        cr.mask_surface(surf, ix, iy)
        cr.restore()
    gr = cairo.LinearGradient(0, y, 0, y + H)
    gr.add_color_stop_rgb(0, 0.996, 0.980, 0.941)
    gr.add_color_stop_rgb(0.45, *CREMA)
    gr.add_color_stop_rgb(1, 0.945, 0.816, 0.651)
    cr.set_source(gr)
    dunedig.dibujar(cr, txt, x, y, H, esp, t)
    return w


P_MIN_TRAZO = 1.15
_BRILLOS = {}


def _brillo_dune(cr, txt, x, y, H, esp, t):
    """Resplandor (difuminado gaussiano real) del numero, en pixeles de pantalla.
    Se calcula una vez por texto/posicion y se guarda: repintar solo lo copia."""
    m = cr.get_matrix()
    sc = math.hypot(m.xx, m.yx)
    dx, dy = cr.user_to_device(x, y)
    clave = (txt, H, esp, t, round(sc, 3), round(dx, 1), round(dy, 1))
    if clave in _BRILLOS:
        return _BRILLOS[clave][:3]
    pad = int(H * sc * 0.5) + 6
    ix, iy = math.floor(dx) - pad, math.floor(dy) - pad
    pw = (int(dunedig.ancho(txt, H, esp) * sc) + 2 * pad + 3) & ~3
    ph = int(H * sc) + 2 * pad
    s = cairo.ImageSurface(cairo.FORMAT_A8, pw, ph)
    c = cairo.Context(s)
    c.translate(dx - ix, dy - iy)
    c.scale(sc, sc)
    dunedig.dibujar(c, txt, 0, 0, H, esp, t)
    s.flush()
    mk = Image.frombuffer("L", (pw, ph), bytes(s.get_data()), "raw", "L", s.get_stride(), 1)
    r = H * sc
    g = Image.blend(mk.filter(ImageFilter.GaussianBlur(max(1.5, r * 0.05))),
                    mk.filter(ImageFilter.GaussianBlur(max(3, r * 0.22))), 0.5).point(lambda v: min(255, v * 2))
    buf = bytearray(g.tobytes())
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, pw, ph, pw)
    if len(_BRILLOS) > 64:
        _BRILLOS.clear()
    _BRILLOS[clave] = (surf, ix, iy, buf)
    return surf, ix, iy


def icono_dune(cr, cp, x, y, size, align="l"):
    """Icono con el mismo acabado que los numeros Dune: degradado crema -> arena
    de arriba abajo y resplandor arenoso (difuminado real, cacheado como el de los numeros)."""
    lay = PangoCairo.create_layout(cr)
    PangoCairo.context_set_font_options(lay.get_context(), FOPT)
    fd = Pango.FontDescription(ICONOS)
    fd.set_absolute_size(size * Pango.SCALE)
    lay.set_font_description(fd)
    lay.set_text(chr(cp), -1)
    w, h = lay.get_pixel_size()
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    if Image is not None:
        m = cr.get_matrix()
        sc = math.hypot(m.xx, m.yx)
        dx, dy = cr.user_to_device(x, y)
        clave = ("icono", cp, size, round(sc, 3), round(dx, 1), round(dy, 1))
        if clave not in _BRILLOS:
            pad = int(size * sc * 0.5) + 6
            ix, iy = math.floor(dx) - pad, math.floor(dy) - pad
            pw = (int(w * sc) + 2 * pad + 3) & ~3
            ph = int(h * sc) + 2 * pad
            sf = cairo.ImageSurface(cairo.FORMAT_A8, pw, ph)
            c = cairo.Context(sf)
            c.translate(dx - ix, dy - iy)
            c.scale(sc, sc)
            l2 = PangoCairo.create_layout(c)
            PangoCairo.context_set_font_options(l2.get_context(), FOPT)
            l2.set_font_description(fd)
            l2.set_text(chr(cp), -1)
            PangoCairo.show_layout(c, l2)
            sf.flush()
            mk = Image.frombuffer("L", (pw, ph), bytes(sf.get_data()), "raw", "L", sf.get_stride(), 1)
            r = size * sc * 0.75                     # el glifo llena ~3/4 del cuerpo: mismo halo que un numero de ese alto
            g = Image.blend(mk.filter(ImageFilter.GaussianBlur(max(1.5, r * 0.05))),
                            mk.filter(ImageFilter.GaussianBlur(max(3, r * 0.22))), 0.5).point(lambda v: min(255, v * 2))
            buf = bytearray(g.tobytes())
            if len(_BRILLOS) > 64:
                _BRILLOS.clear()
            _BRILLOS[clave] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, pw, ph, pw), ix, iy, buf)
        surf, ix, iy, _ = _BRILLOS[clave]
        cr.save()
        cr.identity_matrix()
        cr.set_source_rgba(*ARENA_GLOW, 0.55)
        cr.mask_surface(surf, ix, iy)
        cr.restore()
    ink, _ = lay.get_pixel_extents()
    gy0, gy1 = y + ink.y, y + ink.y + max(1, ink.height)
    gr = cairo.LinearGradient(0, gy0, 0, gy1)
    gr.add_color_stop_rgb(0, 0.996, 0.980, 0.941)
    gr.add_color_stop_rgb(0.45, *CREMA)
    gr.add_color_stop_rgb(1, 0.945, 0.816, 0.651)
    cr.move_to(x, y)
    PangoCairo.layout_path(cr, lay)
    cr.set_source(gr)
    cr.fill()
    return w, h


def horizonte(cr, x0, x1, y, alpha=0.55):
    """Separador como el horizonte de los carteles: brilla en el centro y se apaga."""
    lg = cairo.LinearGradient(x0, 0, x1, 0)
    lg.add_color_stop_rgba(0, *ARENA, 0)
    lg.add_color_stop_rgba(0.5, *ARENA, alpha)
    lg.add_color_stop_rgba(1, *ARENA, 0)
    cr.set_source(lg)
    cr.rectangle(x0, y, x1 - x0, 1)
    cr.fill()

def hmm(m):
    """Minutos -> 'h:mm' para los numeros grandes (2:06)."""
    m = int(round(m))
    return f"{m // 60}:{m % 60:02d}"


def titular_sol(wd, hoy, mnow, orto, ocaso):
    """(numero, rotulo) del momento: luz que queda o cuanto falta para amanecer."""
    if mnow < orto:
        return hmm(orto - mnow), "PARA EL AMANECER"
    if mnow < ocaso:
        return hmm(ocaso - mnow), "DE LUZ RESTANTE"
    man = wd.orto_ocaso(hoy + datetime.timedelta(days=1))[0]
    return hmm(1440 - mnow + man), "PARA EL AMANECER"


def curva_sol(cr, hoy, mnow, orto, ocaso, x0, x1, yh, arriba, abajo, paso=10, lw=1.8, rs=1.0, luna=False):
    """Arco del sol en estetica cartel: arena tenue de dia, punteado de noche,
    horizonte que se apaga en los extremos y el sol con destello anamorfico arenoso.
    luna=True: ademas el arco fino de la luna (misma escala) y su fase. Por defecto
    NO: de dia la luna no se dibuja en el cielo (parecia visible junto al sol);
    de noche el widget pasa a la cara LUNA (curva_noche)."""
    es = [sol_altura(hoy, m) for m in range(0, 1441, paso)]
    el = [luna_altura(hoy, m) for m in range(0, 1441, paso)] if luna else []
    emax = max(1.0, max(es), max(el, default=0))
    emin = max(1.0, -min(min(es), min(el, default=0)))
    X = lambda m: x0 + (x1 - x0) * m / 1440
    Y = lambda e: yh - (e / emax * arriba if e >= 0 else e / emin * abajo)
    ps = [(X(i * paso), Y(e)) for i, e in enumerate(es)]
    pl = [(X(i * paso), Y(e)) for i, e in enumerate(el)]

    def camino(pts):
        cr.move_to(*pts[0])
        for q in pts[1:]:
            cr.line_to(*q)
    # la luna: arco cian fino arriba, punteado muy tenue abajo
    for caja, alpha, dash in () if not luna else (((x0, yh - arriba - 12, x1 - x0, arriba + 12), 0.55, None),
                              ((x0 - 2, yh + 1, x1 - x0 + 4, abajo + 6), 0.22, [1.5, 4])):
        cr.save()
        cr.rectangle(*caja)
        cr.clip()
        camino(pl)
        cr.set_source_rgba(*OJOS_CIAN, alpha)
        cr.set_line_width(lw * 0.6)
        if dash:
            cr.set_dash(dash)
        cr.stroke()
        cr.restore()
    cr.save()                                        # de dia: relleno de arena
    cr.rectangle(x0, yh - arriba - 12, x1 - x0, arriba + 12)
    cr.clip()
    camino(ps)
    cr.line_to(x1, yh)
    cr.line_to(x0, yh)
    cr.close_path()
    gr = cairo.LinearGradient(0, yh - arriba, 0, yh)
    gr.add_color_stop_rgba(0, *ARENA_GLOW, 0.26)
    gr.add_color_stop_rgba(1, *ARENA_GLOW, 0.0)
    cr.set_source(gr)
    cr.fill()
    camino(ps)
    cr.set_source_rgba(*CREMA, 0.92)
    cr.set_line_width(lw)
    cr.stroke()
    cr.restore()
    cr.save()                                        # de noche: tenue y punteada
    cr.rectangle(x0 - 2, yh + 1, x1 - x0 + 4, abajo + 6)
    cr.clip()
    camino(ps)
    cr.set_source_rgba(*ARENA_SEC, 0.38)
    cr.set_line_width(lw * 0.7)
    cr.set_dash([2, 5])
    cr.stroke()
    cr.restore()
    horizonte(cr, x0 - 10, x1 + 10, yh, 0.7)
    for m in (orto, ocaso):
        cr.set_source_rgba(*CREMA, 0.9)
        cr.arc(X(m), yh + 0.5, 2.4 * rs, 0, 2 * math.pi)
        cr.fill()
    alt = sol_altura(hoy, mnow)
    sx, sy = X(mnow), Y(alt)
    if alt >= 0:
        r = 22 * rs
        halo = cairo.RadialGradient(sx, sy, 0, sx, sy, r)
        halo.add_color_stop_rgba(0, *ACC, 0.65)
        halo.add_color_stop_rgba(0.35, *ACC, 0.25)
        halo.add_color_stop_rgba(1, *ACC, 0)
        cr.set_source(halo)
        cr.arc(sx, sy, r, 0, 2 * math.pi)
        cr.fill()
        fl = cairo.LinearGradient(sx - 3 * r, 0, sx + 3 * r, 0)   # destello horizontal
        fl.add_color_stop_rgba(0, *ACC, 0)
        fl.add_color_stop_rgba(0.5, *ACC, 0.6)
        fl.add_color_stop_rgba(1, *ACC, 0)
        cr.set_source(fl)
        cr.rectangle(sx - 3 * r, sy - 0.6, 6 * r, 1.2)
        cr.fill()
        cr.set_source_rgba(*ACC, 1)
        cr.arc(sx, sy, 5.5 * rs, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.9)
        cr.arc(sx, sy, 2.3 * rs, 0, 2 * math.pi)
        cr.fill()
    else:
        cr.set_source_rgba(*ARENA_SEC, 0.75)
        cr.set_line_width(1.2)
        cr.arc(sx, sy, 3.6 * rs, 0, 2 * math.pi)
        cr.stroke()
    if luna:
        la = luna_altura(hoy, mnow)
        fr, crece = luna_fase(hoy, mnow)
        disco_luna(cr, sx, Y(la), 5.2 * rs, fr, crece, la >= 0)
    return X, emax

# ---------------- base ----------------
class Widget(Gtk.Window):
    foco = False          # True = acepta teclado (notas)

    def __init__(self, w, h, x, y, z=Z):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.W, self.H, self.z = w, h, z
        self.set_wmclass("deskwidgets", "Deskwidgets")
        self.set_title("Escritorio")   # lo que muestra la barra si tienen el foco
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_accept_focus(self.foco)
        self.set_keep_below(True)
        self.stick()
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self.set_default_size(int(w * self.z), int(h * self.z))
        self.set_size_request(int(w * self.z), int(h * self.z))
        self.move(x, y)
        self.xy = (x, y)

        self.da = Gtk.DrawingArea()
        self.da.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.SCROLL_MASK |
                           Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.da.connect("draw", self._draw)
        self.da.connect("button-press-event", lambda w, e: self.clic(e.x / self.z, e.y / self.z, e.button, e) or True)
        self.da.connect("scroll-event", lambda w, e: self.rueda(e) or True)
        self.da.connect("motion-notify-event", lambda w, e: self.mueve(e.x / self.z, e.y / self.z))
        self.da.connect("leave-notify-event", lambda w, e: self.mueve(-1, -1))
        self.raiz = Gtk.Overlay()
        self.raiz.add(self.da)
        self.add(self.raiz)
        self.hover = None

    def _draw(self, w, cr):
        draw_glass(w, cr, borde=menulib.BORDE_ORO)   # a tamaño real (radio 16 = picom); borde oro como los menus
        cr.scale(self.z, self.z)                  # el contenido se dibuja en unidades logicas
        self.dibujar(cr, self.W, self.H)
        return False

    def dibujar(self, cr, w, h):
        pass

    def clic(self, x, y, b, e):
        pass

    def rueda(self, e):
        pass

    def zonas(self):
        """[(nombre, x0, y0, x1, y1)] zonas con efecto al pasar el raton."""
        return []

    def mueve(self, x, y):
        h = None
        for n, a, b, c, d in self.zonas():
            if a <= x <= c and b <= y <= d:
                h = n
                break
        if h != self.hover:
            self.hover = h
            self.da.queue_draw()
        return False

    def en(self, nombre, x, y):
        for n, a, b, c, d in self.zonas():
            if n == nombre and a <= x <= c and b <= y <= d:
                return True
        return False

    def redibuja(self):
        self.da.queue_draw()
        return True


# ---------------- reloj grande (letra de Dune) ----------------
def sin_tildes(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


class Reloj(Widget):
    def __init__(self, x, y):
        super().__init__(COL, GRANDE_H, x, y)
        self.panel = None                                   # SolPanel (lo crea Escritorio)
        self.cada_minuto()

    def clic(self, x, y, b, e):
        if b == 1 and self.panel is not None:
            self.panel.alternar()

    def cada_minuto(self):
        self.da.queue_draw()
        if self.panel is not None:
            GLib.timeout_add(100, lambda: self.panel.preparar(forzar=True) and False)
        GLib.timeout_add(int((60 - time.time() % 60) * 1000) + 50, self.cada_minuto)
        return False

    def capa(self, cr, txt, size, espacio=0):
        lay = PangoCairo.create_layout(cr)
        PangoCairo.context_set_font_options(lay.get_context(), FOPT)
        fd = Pango.FontDescription(DUNE)
        fd.set_absolute_size(size * Pango.SCALE)
        lay.set_font_description(fd)
        lay.set_text(txt, -1)
        if espacio:
            at = Pango.AttrList()
            at.insert(Pango.attr_letter_spacing_new(int(espacio * Pango.SCALE)))
            lay.set_attributes(at)
        ink = lay.get_pixel_extents()[0]
        return lay, ink

    def pinta(self, cr, lay, ink, cx, cy, color):
        """Coloca la TINTA (no la caja de la letra) centrada en (cx, cy)."""
        cr.move_to(cx - ink.x - ink.width / 2, cy - ink.y - ink.height / 2)
        cr.set_source_rgba(*color, 1)
        PangoCairo.show_layout(cr, lay)
        cr.new_path()

    # --- brillo "Dune": halo de especia + luz rasante + horizonte + grano, tono segun el sol
    # Tono por altura del sol (grados): (altura, color, intensidad del halo)
    TONOS = [(-12, (0.663, 0.737, 0.878), 0.32),     # noche: plateado (lunas de Arrakis)
             (-4, (1.0, 0.353, 0.0), 0.85),          # crepusculo / hora dorada
             (8, (1.0, 0.353, 0.0), 0.85),
             (24, (1.0, 0.886, 0.722), 0.30)]        # mediodia: blanco calido
    ARENA = (0.945, 0.839, 0.682)                    # pie de los numeros (#f1d6ae)
    IBAD = (0.165, 0.847, 0.816)                     # la fecha: cian de los ojos de la figura del fondo
                                                     # (#1eb1ac en la imagen, mas luminoso: #2ad8d0)

    def tono(self, now):
        try:
            alt = sol_altura(now.date(), now.hour * 60 + now.minute)
        except Exception:
            return self.TONOS[-1][1:]
        T = self.TONOS
        if alt <= T[0][0]:
            return T[0][1:]
        for (a0, c0, i0), (a1, c1, i1) in zip(T, T[1:]):
            if alt <= a1:
                f = (alt - a0) / (a1 - a0)
                return tuple(x + (y - x) * f for x, y in zip(c0, c1)), i0 + (i1 - i0) * f
        return T[-1][1:]

    def halo(self, lay, ink, W, cy, cache="_halo", radios=(5, 16), grano=True):
        """Mascara A8 (en pixeles reales) del resplandor de un texto. Se calcula una vez
        por cambio de texto (hora: cada minuto; fecha: cada dia); el resto de
        repintados solo la copian."""
        clave = (lay.get_text(), ink.width, ink.height, cy)
        if getattr(self, cache, (None,))[0] == clave:
            return getattr(self, cache)[1]
        z = self.z
        pw = (int(self.W * z) + 3) & ~3                 # ancho multiplo de 4 = stride A8 sin relleno
        ph = int(self.H * z)
        m = cairo.ImageSurface(cairo.FORMAT_A8, pw, ph)
        c = cairo.Context(m)
        c.scale(z, z)
        c.move_to(W / 2 - ink.x - ink.width / 2, cy - ink.y - ink.height / 2)
        PangoCairo.show_layout(c, lay)
        m.flush()
        mk = Image.frombuffer("L", (pw, ph), bytes(m.get_data()), "raw", "L", m.get_stride(), 1)
        mk = mk.reduce(2)                               # difuminar a media resolucion (4x menos)
        g = Image.blend(mk.filter(ImageFilter.GaussianBlur(radios[0])),
                        mk.filter(ImageFilter.GaussianBlur(radios[1])), 0.5).point(lambda v: min(255, v * 2))
        g = g.resize((pw, ph), Image.BILINEAR)
        if grano:
            if getattr(self, "_grano", None) is None or self._grano.size != (pw, ph):
                self._grano = Image.effect_noise((pw, ph), 70).point(lambda v: 150 + v * 105 // 255)
            g = ImageChops.multiply(g, self._grano)     # textura de arena
        buf = bytearray(g.tobytes())
        surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, pw, ph, pw)
        setattr(self, cache, (clave, surf, buf))
        return surf

    def dibujar(self, cr, W, H):
        now = datetime.datetime.now()
        size = 210
        lay, ink = self.capa(cr, now.strftime("%H:%M"), size)
        if ink.width > W * 0.86:                            # que quepa con aire a los lados
            size *= W * 0.86 / ink.width
            lay, ink = self.capa(cr, now.strftime("%H:%M"), size)
        fecha = sin_tildes(f"{DIAS[now.weekday()]}  {now.day}  {MESES[now.month - 1]}")
        lay2, ink2 = self.capa(cr, fecha, 20, espacio=5)
        hueco = 28                                          # separacion hora - fecha
        total = ink.height + hueco + ink2.height            # el conjunto, centrado en el widget
        top = (H - total) / 2
        cy1 = top + ink.height / 2
        col, fuerza = self.tono(now)
        # 1) halo de especia (con grano), del color del sol
        if Image is not None:
            cr.save()
            cr.scale(1 / self.z, 1 / self.z)
            cr.set_source_rgba(*col, fuerza)
            cr.mask_surface(self.halo(lay, ink, W, cy1), 0, 0)
            cr.restore()
        # 2) horizonte encendido entre la hora y la fecha
        yh = top + ink.height + hueco / 2
        cr.save()
        cr.translate(W / 2, yh)
        cr.scale(W * 0.42, 22)
        rg = cairo.RadialGradient(0, 0, 0, 0, 0, 1)
        rg.add_color_stop_rgba(0, *col, 0.35 * min(1, fuerza / 0.55))
        rg.add_color_stop_rgba(1, *col, 0)
        cr.set_source(rg)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.fill()
        cr.restore()
        lg = cairo.LinearGradient(W * 0.12, 0, W * 0.88, 0)
        lg.add_color_stop_rgba(0, *col, 0)
        lg.add_color_stop_rgba(0.5, 1, 0.93, 0.8, 0.95)
        lg.add_color_stop_rgba(1, *col, 0)
        cr.set_source(lg)
        cr.rectangle(W * 0.12, yh - 0.6, W * 0.76, 1.2)
        cr.fill()
        # 3) luz rasante: filo del color del sol en el borde de arriba...
        x1 = W / 2 - ink.x - ink.width / 2
        y1 = cy1 - ink.y - ink.height / 2
        cr.move_to(x1, y1 - 1.3)
        cr.set_source_rgba(*col, 0.9)
        PangoCairo.show_layout(cr, lay)
        cr.new_path()
        # ...y los numeros de blanco (arriba) a arena (abajo)
        gr = cairo.LinearGradient(0, cy1 - ink.height / 2, 0, cy1 + ink.height / 2)
        gr.add_color_stop_rgba(0, *FG, 1)
        gr.add_color_stop_rgba(0.55, *FG, 1)
        gr.add_color_stop_rgba(1, *self.ARENA, 1)
        cr.move_to(x1, y1)
        cr.set_source(gr)
        PangoCairo.show_layout(cr, lay)
        cr.new_path()
        cy2 = top + ink.height + hueco + ink2.height / 2
        if Image is not None:                               # resplandor cian, como los ojos
            cr.save()
            cr.scale(1 / self.z, 1 / self.z)
            cr.set_source_rgba(*self.IBAD, 0.75)
            cr.mask_surface(self.halo(lay2, ink2, W, cy2, "_halo_fecha", (2, 7), False), 0, 0)
            cr.restore()
        self.pinta(cr, lay2, ink2, W / 2, cy2, self.IBAD)


# ---------------- calendario + agenda ----------------
def notas_agenda():
    try:
        d = json.load(open(NOTAS_AGENDA))
    except (OSError, ValueError):
        return {}
    out = {}
    for k, lst in d.items():
        norm = []
        for n in lst:
            if isinstance(n, str):
                norm.append((n, False))
            elif isinstance(n, dict):
                norm.append((n.get("t", ""), bool(n.get("d"))))
        if norm:
            out[k] = norm
    return out


def hora_de(t):
    """'09:16 analitica' -> ('09:16', 'analitica'); sin hora -> (None, t)."""
    p = t.split(" ", 1)
    if len(p) == 2 and ":" in p[0]:
        hh, mm = p[0].split(":", 1)
        if hh.isdigit() and mm.isdigit():
            return f"{int(hh):02d}:{mm}", p[1]
    return None, t


class Calendario(Widget):
    def __init__(self, x, y):
        super().__init__(MED, SMALL, x, y)
        self.mtime, self.data = 0, {}
        self.cargar()
        GLib.timeout_add_seconds(5, self.vigilar)

    def cargar(self):
        try:
            self.mtime = os.path.getmtime(NOTAS_AGENDA)
        except OSError:
            self.mtime = 0
        self.data = notas_agenda()
        self.hoy = datetime.date.today()

    def vigilar(self):
        try:
            m = os.path.getmtime(NOTAS_AGENDA)
        except OSError:
            m = 0
        if m != self.mtime or datetime.date.today() != self.hoy:
            self.cargar()
            self.da.queue_draw()
        return True

    def dibujar(self, cr, W, H):
        hoy = self.hoy
        izq = W * 0.47
        # --- izquierda: dia + planes de hoy
        texto(cr, DIAS[hoy.weekday()], PAD, PAD - 2, 13, 700, ACC)
        texto(cr, str(hoy.day), PAD - 2, PAD + 12, 50, 300, FG)
        notas = self.data.get(hoy.isoformat(), [])
        pend = sorted(notas, key=lambda n: (n[1], hora_de(n[0])[0] or "99"))
        y = PAD + 82
        if not notas:
            texto(cr, "Sin planes hoy", PAD, y + 4, 15, 400, SEC)
        for i, (t, hecha) in enumerate(pend[:3]):
            if i == 2 and len(pend) > 3:
                texto(cr, f"+{len(pend) - 2} más", PAD, y, 14, 600, SEC)
                break
            hh, txt = hora_de(t)
            cr.set_source_rgba(*(DIM if hecha else (ACC if hh else SEC)), 1)
            redondo(cr, PAD, y + 2, 3, 18, 1.5)
            cr.fill()
            x = PAD + 10
            if hh:
                w, _ = texto(cr, hh, x, y, 14, 600, DIM if hecha else ACC)
                x += w + 6
            texto(cr, txt, x, y, 14, 400, DIM if hecha else FG, ancho=izq - x - 8, tachado=hecha)
            y += 26
        # --- derecha: mes
        x0 = izq + 6
        cw = (W - PAD - x0) / 7
        texto(cr, MESES[hoy.month - 1], x0 + cw / 2 - 6, PAD - 2, 13, 700, ACC)
        for i, l in enumerate(INICIALES):
            texto(cr, l, x0 + cw * i + cw / 2, PAD + 20, 11, 600, SEC if i < 5 else DIM, "c")
        primero = hoy.replace(day=1)
        sig = (primero + datetime.timedelta(days=32)).replace(day=1)
        ndias = (sig - primero).days
        off = primero.weekday()
        filas = (off + ndias + 6) // 7
        rh = (H - PAD - (PAD + 40)) / max(filas, 5)
        for d in range(1, ndias + 1):
            k = off + d - 1
            cx = x0 + cw * (k % 7) + cw / 2
            cy = PAD + 40 + rh * (k // 7)
            es_hoy = d == hoy.day
            if es_hoy:
                cr.set_source_rgba(*ACC, 1)
                cr.arc(cx, cy + rh / 2 - 1, min(rh, cw) / 2 - 0.5, 0, 2 * math.pi)
                cr.fill()
            fecha = primero.replace(day=d)
            texto(cr, str(d), cx, cy + rh / 2 - 9, 13, 700 if es_hoy else 500,
                  FG if (es_hoy or k % 7 < 5) else SEC, "c")
            if not es_hoy and fecha.isoformat() in self.data:
                cr.set_source_rgba(*SEC, 1)
                cr.arc(cx, cy + rh - 2, 1.6, 0, 2 * math.pi)
                cr.fill()

    def clic(self, x, y, b, e):
        if b == 1:
            subprocess.Popen(["@HOME@/.config/polybar/calendar.sh"])


# ---------------- tiempo ----------------
WMO = {  # codigo -> (texto, icono dia, icono noche)
    0: ("Despejado", 0xe472, 0xe330), 1: ("Casi despejado", 0xe540, 0xe53e),
    2: ("Parcialmente nublado", 0xe540, 0xe53e), 3: ("Nublado", 0xe1aa, 0xe1aa),
    45: ("Niebla", 0xe53c, 0xe53c), 48: ("Niebla", 0xe53c, 0xe53c),
    51: ("Llovizna", 0xe1b4, 0xe1b4), 53: ("Llovizna", 0xe1b4, 0xe1b4), 55: ("Llovizna", 0xe1b4, 0xe1b4),
    56: ("Llovizna helada", 0xe1b4, 0xe1b4), 57: ("Llovizna helada", 0xe1b4, 0xe1b4),
    61: ("Lluvia débil", 0xe1b4, 0xe1b4), 63: ("Lluvia", 0xe1b4, 0xe1b4), 65: ("Lluvia fuerte", 0xe1b4, 0xe1b4),
    66: ("Lluvia helada", 0xe1b4, 0xe1b4), 67: ("Lluvia helada", 0xe1b4, 0xe1b4),
    71: ("Nieve débil", 0xe1b8, 0xe1b8), 73: ("Nieve", 0xe1b8, 0xe1b8), 75: ("Nieve fuerte", 0xe1b8, 0xe1b8),
    77: ("Nieve", 0xe1b8, 0xe1b8), 80: ("Chubascos", 0xe1b4, 0xe1b4), 81: ("Chubascos", 0xe1b4, 0xe1b4),
    82: ("Chubascos fuertes", 0xe1b4, 0xe1b4), 85: ("Chubascos de nieve", 0xe1b8, 0xe1b8),
    86: ("Chubascos de nieve", 0xe1b8, 0xe1b8), 95: ("Tormenta", 0xe1b2, 0xe1b2),
    96: ("Tormenta con granizo", 0xe1b2, 0xe1b2), 99: ("Tormenta con granizo", 0xe1b2, 0xe1b2),
}
TIEMPO_CACHE = os.path.join(CACHE, "tiempo-aemet.json")
GREETER_TIEMPO = "/usr/share/web-greeter/themes/dune/datos/tiempo.js"   # lo lee la pantalla de bloqueo


def exportar_greeter(d):
    """Deja el tiempo (previsiones por hora) donde lo lee el tema 'dune' de web-greeter."""
    try:
        if not d or not os.access(os.path.dirname(GREETER_TIEMPO), os.W_OK):
            return
        datos = {"ciudad": CIUDAD[0], "t": d.get("_t"),
                 "horas": [[h[0], h[1], h[3]] for h in (d.get("horas") or [])]}
        tmp = GREETER_TIEMPO + ".tmp"
        with open(tmp, "w") as f:
            f.write("window.TIEMPO = " + json.dumps(datos, ensure_ascii=False) + ";\n")
        os.replace(tmp, GREETER_TIEMPO)
    except Exception:
        pass


def icono_aemet(code):
    """Codigo de cielo de AEMET ('16', '12n'...) -> icono Phosphor-Fill."""
    noche = code.endswith("n")
    c = code.rstrip("n")
    if not c.isdigit():
        return 0xe1aa
    n = int(c)
    if n == 11:
        return 0xe330 if noche else 0xe472                  # despejado
    if n in (12, 13, 17):
        return 0xe53e if noche else 0xe540                  # poco nuboso / intervalos / nubes altas
    if n in (14, 15, 16):
        return 0xe1aa                                       # nuboso / cubierto
    d = n // 10
    if d in (2, 4):
        return 0xe1b4                                       # lluvia
    if d in (3, 7):
        return 0xe1b8                                       # nieve
    if d in (5, 6):
        return 0xe1b2                                       # tormenta
    if d == 8:
        return 0xe53c                                       # niebla, bruma, calima
    return 0xe1aa


def leer_aemet(ine):
    """Prevision horaria y diaria del XML abierto de AEMET (sin clave)."""
    import xml.etree.ElementTree as ET

    def baja(url):
        with urllib.request.urlopen(url, timeout=15) as r:
            return ET.fromstring(r.read())

    def num(e):
        try:
            return int(e.text)
        except (AttributeError, TypeError, ValueError):
            return None

    h = baja(f"https://www.aemet.es/xml/municipios_h/localidad_h_{ine}.xml")
    horas, sol, probs = {}, {}, {}
    for dia in h.find("prediccion").findall("dia"):
        f = dia.get("fecha")
        sol[f] = [dia.get("orto"), dia.get("ocaso")]
        for e in dia:
            per = e.get("periodo")
            if not per:
                continue
            if e.tag == "prob_precipitacion":           # periodos tipo '0713': de 07 a 13
                probs.setdefault(f, []).append([int(per[:2]), int(per[2:]), num(e)])
                continue
            k = f"{f}T{per[:2]}"
            x = horas.setdefault(k, {})
            if e.tag == "estado_cielo" and e.text:
                x.update(code=e.text, desc=e.get("descripcion"))
            elif e.tag == "temperatura":
                x["t"] = num(e)
            elif e.tag == "sens_termica":
                x["sens"] = num(e)
            elif e.tag == "humedad_relativa":
                x["hum"] = num(e)
            elif e.tag == "racha_max":
                x["racha"] = num(e)
            elif e.tag == "precipitacion":
                x["lluvia"] = e.text
            elif e.tag == "viento":
                x["vdir"] = e.findtext("direccion")
                x["vvel"] = num(e.find("velocidad"))
    for k, x in horas.items():                          # prob. de lluvia de su tramo
        f, hh = k[:10], int(k[11:13])
        for a, b, p in probs.get(f, []):
            dentro = a <= hh < b if a < b else (hh >= a or hh < b)
            if dentro and p is not None:
                x["prob"] = p
    lista = [[k, v["t"], v.get("code", ""), v.get("desc", "")] for k, v in sorted(horas.items())
             if v.get("t") is not None]
    extra = {k: v for k, v in horas.items() if v.get("t") is not None}

    d = baja(f"https://www.aemet.es/xml/municipios/localidad_{ine}.xml")
    dias, info = {}, {}
    for dia in d.find("prediccion").findall("dia"):
        f = dia.get("fecha")
        t = dia.find("temperatura")
        try:
            dias[f] = [int(t.find("maxima").text), int(t.find("minima").text)]
        except (AttributeError, TypeError, ValueError):
            continue
        cielo = {e.get("periodo"): e for e in dia.findall("estado_cielo") if e.text}
        e = None                                        # (un Element sin hijos es "falso": nada de `or`)
        for per in ("00-24", None, "12-24"):
            if per in cielo:
                e = cielo[per]
                break
        if e is None and cielo:
            e = next(iter(cielo.values()))
        pp = {e2.get("periodo"): num(e2) for e2 in dia.findall("prob_precipitacion")}
        prob = pp.get("00-24")
        if prob is None:
            prob = pp.get(None)
        if prob is None:
            prob = max([v for v in pp.values() if v is not None], default=None)
        info[f] = {"code": e.text if e is not None else "", "desc": e.get("descripcion") if e is not None else "",
                   "prob": prob, "uv": num(dia.find("uv_max"))}
    return {"horas": lista, "extra": extra, "sol": sol, "dias": dias, "info": info, "_t": time.time()}


def _wmo_a_aemet(w, dia=True):
    """Codigo WMO de Open-Meteo -> codigo de cielo estilo AEMET (para icono_aemet)."""
    if w in (0, 1, 2, 3):
        c = {0: "11", 1: "12", 2: "13", 3: "15"}[w]
    elif w in (45, 48):
        c = "81"
    elif w in (71, 73, 75, 77, 85, 86):
        c = "36"
    elif w in (95, 96, 99):
        c = "52"
    elif 51 <= w <= 82:
        c = "25"
    else:
        c = "15"
    return c if dia or c in ("25", "36", "52", "81") else c + "n"


def leer_openmeteo(lat, lon):
    """Prevision de Open-Meteo (todo el mundo, sin clave) con la misma forma que leer_aemet()."""
    import urllib.parse
    q = urllib.parse.urlencode({
        "latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 7,
        "hourly": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,"
                  "precipitation_probability,weather_code,wind_speed_10m,wind_direction_10m,"
                  "wind_gusts_10m,is_day",
        "daily": "temperature_2m_max,temperature_2m_min,weather_code,precipitation_probability_max,"
                 "uv_index_max,sunrise,sunset"})
    with urllib.request.urlopen("https://api.open-meteo.com/v1/forecast?" + q, timeout=15) as r:
        j = json.loads(r.read())
    h, d = j["hourly"], j["daily"]
    rosa = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]
    rnd = lambda v: None if v is None else int(round(v))
    extra, lista = {}, []
    for i, t in enumerate(h["time"]):
        if h["temperature_2m"][i] is None:
            continue
        k = t[:13]
        w = h["weather_code"][i] or 0
        code = _wmo_a_aemet(w, h["is_day"][i] != 0)
        desc = WMO.get(w, ("",))[0]
        dv = h["wind_direction_10m"][i]
        x = {"t": rnd(h["temperature_2m"][i]), "sens": rnd(h["apparent_temperature"][i]),
             "hum": rnd(h["relative_humidity_2m"][i]), "racha": rnd(h["wind_gusts_10m"][i]),
             "lluvia": "%g" % round(h["precipitation"][i] or 0, 1),
             "vdir": rosa[int((dv + 22.5) % 360 // 45)] if dv is not None else "",
             "vvel": rnd(h["wind_speed_10m"][i]), "prob": h["precipitation_probability"][i],
             "code": code, "desc": desc}
        extra[k] = x
        lista.append([k, x["t"], code, desc])
    sol, dias, info = {}, {}, {}
    for i, f in enumerate(d["time"]):
        sol[f] = [d["sunrise"][i][11:16], d["sunset"][i][11:16]]
        if d["temperature_2m_max"][i] is not None:
            dias[f] = [rnd(d["temperature_2m_max"][i]), rnd(d["temperature_2m_min"][i])]
        w = d["weather_code"][i] or 0
        info[f] = {"code": _wmo_a_aemet(w), "desc": WMO.get(w, ("",))[0],
                   "prob": d["precipitation_probability_max"][i], "uv": rnd(d["uv_index_max"][i])}
    return {"horas": lista, "extra": extra, "sol": sol, "dias": dias, "info": info, "_t": time.time()}


class Tiempo(Widget):
    def __init__(self, x, y, ancho=SMALL, alto=SMALL, z=Z):
        super().__init__(ancho, alto, x, y, z)
        self.d = None
        try:
            self.d = json.load(open(TIEMPO_CACHE))
        except (OSError, ValueError):
            pass
        exportar_greeter(self.d)
        self.pedir()
        GLib.timeout_add_seconds(30 * 60, self.pedir)       # AEMET actualiza varias veces al dia
        GLib.timeout_add_seconds(60, self.redibuja)         # la hora actual avanza sola por la lista
        self.panel = None                                   # TiempoPanel (lo crea Escritorio)

    def pedir(self):
        def hilo():
            try:
                d = leer_aemet(CIUDAD[1]) if CIUDAD[1] else leer_openmeteo(LAT, LON)
                with open(TIEMPO_CACHE, "w") as f:
                    json.dump(d, f)
                GLib.idle_add(self.llega, d)
            except Exception:
                GLib.timeout_add_seconds(120, lambda: self.pedir() and False)
        threading.Thread(target=hilo, daemon=True).start()
        return True

    def llega(self, d):
        self.d = d
        exportar_greeter(d)
        self.da.queue_draw()
        if self.panel is not None:
            GLib.idle_add(lambda: self.panel.preparar() and False)
        return False

    def actual(self):
        """Indice de la hora actual en la lista horaria (o la mas cercana)."""
        hs = self.d.get("horas") or []
        ahora = datetime.datetime.now().strftime("%Y-%m-%dT%H")
        for i, x in enumerate(hs):
            if x[0] >= ahora:
                return i if x[0] == ahora or i == 0 else i - 1
        return len(hs) - 1 if hs else None

    def dibujar(self, cr, W, H):
        texto(cr, CIUDAD[0].upper(), PAD, PAD - 1, 12, 700, ARENA, espacio=3.5)
        i = self.actual() if self.d else None
        if i is None:
            texto(cr, "SIN DATOS", PAD, H / 2 - 8, 12, 700, ARENA_SEC, espacio=3)
            return
        hs = self.d["horas"]
        _, t, code, desc = hs[i]
        icono_dune(cr, icono_aemet(code), W - PAD, PAD - 4, 26, "r")
        numero_dune(cr, f"{t}°", PAD, PAD + 28, 44)
        texto(cr, (desc or "—").upper(), PAD, PAD + 86, 11, 700, CREMA, ancho=W - 2 * PAD, espacio=1.8)
        mm = self.d.get("dias", {}).get(datetime.date.today().isoformat())
        if mm:
            texto(cr, f"MÁX {mm[0]}°  ·  MÍN {mm[1]}°", PAD, PAD + 104, 10, 600, ARENA_SEC,
                  ancho=W - 2 * PAD - 44, espacio=1.4)
        texto(cr, FUENTE_TIEMPO, W - PAD, PAD + 105, 9, 700, DIM, "r", espacio=2)
        self.horas(cr, W, H, PAD + 130, hs[i + 1:i + 5])

    def horas(self, cr, W, H, top, prox):
        """Proximas horas en una fila abajo."""
        horizonte(cr, PAD, W - PAD, top)
        n = 4
        cw = (W - 2 * PAD) / n
        bot = H - PAD
        for k, (hora, t, code, _) in enumerate(prox):
            cx = PAD + cw * k + cw / 2
            texto(cr, hora[11:13], cx, top + 9, 11, 700, ARENA_SEC, "c", espacio=1)
            icono(cr, icono_aemet(code), cx, (top + 26 + bot - 18) / 2 - 10, 19, CREMA, "c")
            numero_dune(cr, f"{t}°", cx, bot - 16, 13, "c", esp=0.28)

    def clic(self, x, y, b, e):
        if b != 1:
            return
        if not self.d or time.time() - self.d.get("_t", 0) > 30 * 60:
            self.pedir()
        if self.panel is not None and self.d and self.d.get("extra"):
            self.panel.alternar()


DIAS_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def glass(cr, w, h, recortado=False):
    """El cristal de menulib.draw_glass, pero de cualquier tamaño (para animar).
    recortado: ya hay un clip con su forma -> rellenar con paint (mucho mas barato)."""
    r = menulib.RADIUS
    if w < 2 * r or h < 2 * r:
        return
    cr.set_source_rgba(0, 0, 0, menulib.GLASS)
    if recortado:
        cr.paint()
    else:
        menulib.rounded_rect(cr, 0, 0, w, h, r)
        cr.fill()
    menulib.rounded_rect(cr, 0.5, 0.5, w - 1, h - 1, r - 0.5)
    cr.set_source_rgba(*menulib.BORDE_ORO)           # borde oro, igual que menus y agenda
    cr.set_line_width(1)
    cr.stroke()
    hl = cairo.LinearGradient(r, 0, w - r, 0)
    hl.add_color_stop_rgba(0, 1, 1, 1, 0)
    hl.add_color_stop_rgba(0.5, 1, 1, 1, 0.16)
    hl.add_color_stop_rgba(1, 1, 1, 1, 0)
    cr.set_source(hl)
    cr.move_to(r, 1.5)
    cr.line_to(w - r, 1.5)
    cr.stroke()


def ease_out_quint(t):
    return 1 - (1 - t) ** 5


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def ease_in_out_sine(t):
    return (1 - math.cos(math.pi * t)) / 2


def ease_in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


class Desplegable(Gtk.Window):
    """Panel que sale DEL PROPIO WIDGET: el cristal crece desde el
    rectangulo del widget hasta el panel (y vuelve al cerrar).

    Ventana override-redirect (sin gestor) de TAMAÑO FIJO (panel + margen para la
    sombra), siempre mapeada: en reposo, fuera de la pantalla. Nunca se redimensiona
    (redimensionar con el compositor deja imagenes dobles) y picom no la anima, ni
    le pone blur ni sombra: el esmerilado y la sombra los dibuja ella misma (el fondo
    se captura una vez al abrir, reducido = difuminado). Cada fotograma solo pinta
    superficies ya preparadas en el servidor X."""
    M = 40                           # margen para la sombra
    T_ABRIR = 0.42                   # s
    T_CERRAR = 0.30
    FUERA = (-20000, -20000)
    BLUR = 5                         # mitades de reduccion del fondo (2^4 = /16: mas = mas difuminado)

    FUNDIR = True                    # True: el widget se desvanece; False: se queda (el panel lo amplia)
    TODOS = []                       # todos los desplegables: solo uno abierto a la vez
    ARRIBA = False                   # True: crece hacia ARRIBA (anclado al borde inferior del widget)
    HIJOS = False                    # True: tiene widgets GTK reales encima (se pintan tras on_draw)

    def __init__(self, w, ancho_px, alto_px, LW, LH, titulo):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.wd = w
        Desplegable.TODOS.append(self)
        self.Lw, self.Lh = ancho_px, alto_px          # tamaño final en pixeles
        self.LW, self.LH = LW, LH                     # tamaño logico del contenido
        self.k = ancho_px / LW
        self.wa = int(w.W * w.z)
        self.ha = int(w.H * w.z)
        self.Sw, self.Sh = ancho_px + 2 * self.M, alto_px + 2 * self.M
        self.set_wmclass("deskpanel", "Deskpanel")
        self.set_title(titulo)
        # OPACA a proposito: pinta una copia nitida de lo que tiene detras, asi picom
        # no dibuja (ni difumina) nada de lo de debajo en cada fotograma
        self.set_app_paintable(True)
        self.set_default_size(self.Sw, self.Sh)
        self.set_size_request(self.Sw, self.Sh)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.on_draw)
        self.connect("key-press-event", self.on_key)
        self.connect("button-press-event", self.on_button)
        # si otra cosa le quita raton/teclado (Alt+Tab, rofi, un atajo...), cerrarse
        self.connect("grab-broken-event", lambda *_: self.cerrar() or False)
        Desplegable.vigilar_ventanas()
        self.p = 0.0
        self.estado = "cerrado"      # cerrado | entrando | abriendo | abierto | cerrando
        self.cerrado_t = 0.0
        self.tick = None
        self.sp = None               # contenido del panel (pre-dibujado)
        self.sp_clave = None
        self.sw = None               # contenido del widget
        self.bg = None               # fondo reducido (difuminado)
        self.nitida = None           # copia nitida de lo de detras (la ventana es opaca)
        self.move(*self.FUERA)
        self.show_all()
        GLib.idle_add(lambda: self.preparar() and False)   # una vez (devolver True = repetir sin fin -> 100 % CPU)
        GLib.timeout_add_seconds(60, self.preparar)

    _vigilando = False

    @classmethod
    def vigilar_ventanas(cls):
        """El panel es override-redirect (por encima de todo): si se abre o se activa otra
        ventana que no es nuestra, se cierra en vez de quedarse cortando la pantalla."""
        if cls._vigilando:
            return
        cls._vigilando = True
        sc = Wnck.Screen.get_default()
        yo = os.getpid()

        def ajena(w):
            try:
                return w is not None and w.get_pid() != yo and \
                    w.get_window_type() not in (Wnck.WindowType.DESKTOP, Wnck.WindowType.DOCK)
            except Exception:
                return False

        def cerrar_todos(*_):
            for d in cls.TODOS:
                if d.estado in ("entrando", "abriendo", "abierto"):
                    d.cerrar()

        sc.connect("window-opened", lambda s_, w: ajena(w) and cerrar_todos())
        sc.connect("active-window-changed", lambda s_, prev: ajena(s_.get_active_window()) and cerrar_todos())
        sc.connect("active-workspace-changed", cerrar_todos)

    def origen(self):
        x, y = self.wd.xy
        if self.ARRIBA:
            return x - self.M, y + self.ha - self.Lh - self.M
        return x - self.M, y - self.M

    def dy(self):
        """Desplazamiento vertical del cristal dentro de la ventana (crecer hacia arriba)."""
        return self.Lh - self.tam()[1] if self.ARRIBA else 0

    # ganchos para paneles interactivos
    def al_abrir(self):
        pass

    def al_cerrar(self):
        pass

    def clic_panel(self, x, y, e):
        """Clic dentro del panel abierto, en unidades logicas."""
        pass

    # --- superficies pre-dibujadas (las subclases dan clave(), listo() y contenido())
    def listo(self):
        return True

    def preparar(self, forzar=False):
        """Pre-dibuja panel y widget. forzar: tambien abierto (p. ej. cambio de minuto)."""
        if (self.estado != "cerrado" and not forzar) or not self.listo():
            return True
        if self.sp is not None and self.sp_clave == self.clave():
            return True
        win = self.get_window()
        if win is None:
            return True
        sp = win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, self.Lw, self.Lh)
        cr = cairo.Context(sp)
        cr.scale(self.k, self.k)
        self.contenido(cr)
        self.sp, self.sp_clave = sp, self.clave()
        self.sw = self.foto_widget()                    # el widget, con los mismos datos
        if self.estado != "cerrado":
            self.queue_draw()
        return True

    def foto_widget(self):
        sw = self.get_window().create_similar_surface(cairo.CONTENT_COLOR_ALPHA, self.wa, self.ha)
        cr = cairo.Context(sw)
        cr.scale(self.wd.z, self.wd.z)
        self.wd.dibujar(cr, self.wd.W, self.wd.H)
        return sw

    def ventana_escritorio(self):
        """La ventana de xfdesktop (el fondo de pantalla, sin nada encima)."""
        sc = Wnck.Screen.get_default()
        if not getattr(self, "_wnck_listo", False):
            sc.force_update()
            self._wnck_listo = True
        xid = next((w.get_xid() for w in sc.get_windows()
                    if w.get_window_type() == Wnck.WindowType.DESKTOP), None)
        if xid is None:
            return None
        if getattr(self, "_escritorio", (None,))[0] != xid:   # xfdesktop pudo reiniciarse
            self._escritorio = (xid, GdkX11.X11Window.foreign_new_for_display(
                Gdk.Display.get_default(), xid))
        return self._escritorio[1]

    def foto_fondo(self):
        """Lo que hay detras del panel. Todo en el servidor X (~4 ms): copia nitida
        del root (ya compuesto por picom) y una version reducida por mitades
        sucesivas, que al ampliarla con filtro bilineal queda difuminada."""
        x0, y0 = self.origen()
        gw = self.get_window()
        root = Gdk.get_default_root_window()
        nitida = gw.create_similar_surface(cairo.CONTENT_COLOR, self.Sw, self.Sh)
        cr = cairo.Context(nitida)
        cr.set_source_rgb(0, 0, 0)
        cr.paint()
        Gdk.cairo_set_source_window(cr, root, -x0, -y0)
        cr.paint()
        self.nitida = nitida
        # el esmerilado, solo del fondo de pantalla (sin los widgets de debajo)
        fondo = gw.create_similar_surface(cairo.CONTENT_COLOR, self.Sw, self.Sh)
        cr = cairo.Context(fondo)
        cr.set_source_surface(nitida, 0, 0)
        cr.paint()
        dw = self.ventana_escritorio()
        if dw is not None:
            Gdk.cairo_set_source_window(cr, dw, -x0, -y0)
            cr.paint()
        cur, cw, ch = fondo, self.Sw, self.Sh
        for _ in range(self.BLUR):
            nw, nh = max(1, cw // 2), max(1, ch // 2)
            n = gw.create_similar_surface(cairo.CONTENT_COLOR, nw, nh)
            c = cairo.Context(n)
            c.scale(nw / cw, nh / ch)
            c.set_source_surface(cur, 0, 0)
            c.get_source().set_filter(cairo.FILTER_BILINEAR)
            c.paint()
            cur, cw, ch = n, nw, nh
        return (cur, 0, 0, self.Sw / cw, self.Sh / ch)

    # --- abrir / cerrar
    def alternar(self):
        if self.estado in ("entrando", "abriendo", "abierto"):
            self.cerrar()
        elif time.time() - self.cerrado_t > 0.4:
            self.abrir_tras_otros()

    def abrir_tras_otros(self):
        """Si hay otro desplegable abierto, primero se cierra entero (animacion
        incluida y fuera de pantalla, para que no salga en la foto del fondo) y luego abre este."""
        otros = [d for d in Desplegable.TODOS if d is not self and d.estado != "cerrado"]
        for d in otros:
            d.cerrar()
        if not otros:
            self.abrir()
            return
        def esperar():
            if any(d.estado != "cerrado" or d.bg is not None for d in otros):
                return True                             # aun cerrandose / sin salir
            if self.estado == "cerrado":
                self.abrir()
            return False
        GLib.timeout_add(30, esperar)

    def abrir(self):
        cita = getattr(Desplegable, "CITA", None)       # abrir un widget retira la letania
        if cita is not None and cita.estado != "oculta":
            if getattr(cita, "retirada", None) is None:  # (un fundido corto; luego se abre)
                cita.retirar(lambda: self.estado == "cerrado" and self.abrir())
            return
        self.preparar()
        if self.sp is None:
            return
        self.bg = self.foto_fondo()                     # (con la ventana aun fuera)
        self._base = None
        if self.sw is None:
            self.sw = self.foto_widget()
        self.p = 0.0
        self.estado = "entrando"                        # 1) pintar el estado inicial (= el widget)
        self.queue_draw()

    def entrar(self):
        """2) ya pintado igual que el widget: ponerlo en su sitio y empezar a crecer."""
        if self.estado != "entrando":
            return False
        self.move(*self.origen())
        self.estado = "abriendo"
        self.animar(1.0, self.T_ABRIR, ease_out_cubic)
        GLib.timeout_add(30, self.agarrar)
        return False

    def agarrar(self):
        """Teclado y raton para esta ventana: Escape y clic fuera cierran."""
        if self.estado not in ("abriendo", "abierto"):
            return False
        seat = Gdk.Display.get_default().get_default_seat()
        r = seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True, None, None, None, None)
        print('grab', r, flush=True)
        return False

    def cerrar(self):
        if self.estado in ("cerrado", "cerrando"):
            return
        if self.estado == "entrando":
            self.estado = "cerrado"
            return
        self.al_cerrar()
        self.estado = "cerrando"
        self.cerrado_t = time.time()
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.animar(0.0, self.T_CERRAR, ease_in_out_sine)

    def animar(self, dst, dur, curva):
        self.a_src, self.a_dst, self.a_dur, self.a_curva = self.p, dst, dur, curva
        self.a_t0 = self.a_last = None
        if self.tick is None:
            self.tick = self.add_tick_callback(self.paso)

    def paso(self, widget, clock):
        now = clock.get_frame_time() / 1e6
        if self.a_t0 is None:
            self.a_t0 = self.a_last = now
        elif now - self.a_last > 0.034:                 # fotograma perdido: no saltar,
            self.a_t0 += now - self.a_last - 1 / 60     # seguir donde iba
        self.a_last = now
        t = min(1.0, (now - self.a_t0) / self.a_dur)
        antes = self.tam()
        self.p = self.a_src + (self.a_dst - self.a_src) * self.a_curva(t)
        ahora = self.tam()
        # solo la zona que cambia (cristal + sombra): menos trabajo para picom
        m = 36
        if self.ARRIBA:
            self.queue_draw()
        else:
            self.queue_draw_area(self.M - m, self.M - m,
                                 int(max(antes[0], ahora[0])) + 2 * m,
                                 int(max(antes[1], ahora[1])) + 2 * m + 10)
        if t >= 1.0:
            self.tick = None
            if self.a_dst >= 1.0:
                self.estado = "abierto"
                self.al_abrir()
            else:
                self.estado = "cerrado"
                self.p = 0.0
                GLib.timeout_add(40, self.salir)        # tras pintar el ultimo fotograma
            return False
        return True

    def salir(self):
        if self.estado == "cerrado":
            self.move(*self.FUERA)
            self.bg = self.nitida = self._base = None
            GLib.idle_add(lambda: self.preparar() and False)
        return False

    def on_key(self, w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.escape()
            return True
        if e.keyval in (Gdk.KEY_Super_L, Gdk.KEY_Super_R):
            # la tecla Windows tiene prioridad: el panel tiene el teclado agarrado y el
            # atajo de xfce no llega, asi que se cierra y se lanza su orden nosotros
            self.cerrar()
            GLib.timeout_add(60, self.lanzar_super)
            return True
        return self.HIJOS is False          # con widgets GTK dentro, las teclas siguen hasta ellos

    def escape(self):
        self.cerrar()

    @staticmethod
    def lanzar_super():
        """La orden del atajo Super_L de xfce (leida en el momento: si cambia, sigue valiendo)."""
        try:
            cmd = subprocess.run(["xfconf-query", "-c", "xfce4-keyboard-shortcuts",
                                  "-p", "/commands/custom/Super_L"],
                                 capture_output=True, text=True, timeout=2).stdout.strip()
        except Exception:
            cmd = ""
        if cmd:
            subprocess.Popen(["sh", "-c", cmd], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return False

    def tam(self):
        e = self.p
        return self.wa + (self.Lw - self.wa) * e, self.ha + (self.Lh - self.ha) * e

    def on_button(self, w, e):
        cw, ch = self.tam()
        x, y = e.x - self.M, e.y - self.M - self.dy()
        if 0 <= x < cw and 0 <= y < ch and self.estado == "abierto" and e.button in (1, 2):
            self.clic_panel(x / self.k, y / self.k, e)
        if not (0 <= x < cw and 0 <= y < ch):
            self.cerrar()                               # clic fuera
            if e.button == 1:                           # ...sobre otro widget con desplegable: se abre
                for d in Desplegable.TODOS:             # el suyo (cuando este termine de cerrarse)
                    wx, wy = d.wd.xy
                    if d is not self and wx <= e.x_root < wx + d.wa and wy <= e.y_root < wy + d.ha:
                        d.abrir_tras_otros()
                        break
        return True

    # --- dibujo: sombra + fondo difuminado + cristal + dos imagenes
    def on_draw(self, widget, cr):
        if self.estado == "abierto" and self.nitida is not None and self.sp is not None:
            return self.dibuja_abierto(cr)
        self._base = None
        cr.set_operator(cairo.OPERATOR_SOURCE)
        if self.nitida is not None:
            cr.set_source_surface(self.nitida, 0, 0)     # lo de detras, tal cual
        else:
            cr.set_source_rgb(0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.nitida is None:
            return True
        w, h = self.tam()
        M, R = self.M, menulib.RADIUS
        oy = self.dy()
        self.sombra(cr, M, M + oy, w, h)                # como la de picom: 10 px abajo, 40 %
        cr.save()
        menulib.rounded_rect(cr, M, M + oy, w, h, R)
        cr.clip()
        if self.bg is not None:                         # esmerilado
            surf, ox, oy, fx, fy = self.bg
            cr.save()
            cr.translate(ox, oy)
            cr.scale(fx, fy)
            cr.set_source_surface(surf, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BILINEAR)
            cr.paint()
            cr.restore()
        cr.translate(M, M + oy)
        glass(cr, w, h, recortado=True)
        p = self.p
        a_w = max(0.0, 1 - p / 0.3) if self.FUNDIR else 1.0   # el widget se desvanece al principio
        if a_w > 0 and self.sw is not None:
            cr.set_source_surface(self.sw, 0, 0)
            cr.paint_with_alpha(a_w)
        a_p = min(1.0, max(0.0, (p - 0.15) / 0.55))     # el panel aparece creciendo con el cristal
        if a_p > 0:
            if self.estado == "abierto":
                cr.set_source_surface(self.sp, 0, 0)     # en reposo: 1:1, nitido
                cr.paint()
            else:
                f = w / self.Lw
                cr.scale(f, f)
                cr.set_source_surface(self.sp, 0, 0)
                cr.get_source().set_filter(cairo.FILTER_BILINEAR)
                cr.paint_with_alpha(a_p)
        cr.restore()
        if self.estado == "entrando":
            GLib.idle_add(self.entrar)                  # pintado el primer fotograma: a su sitio
        return not (self.HIJOS and self.estado == "abierto")   # False: GTK pinta los hijos encima

    def dibuja_abierto(self, cr):
        """Abierto: fondo nitido + sombra + esmerilado + cristal no cambian, asi que se
        componen UNA vez en una superficie del servidor; cada fotograma solo copia esa
        base y el contenido (y GTK solo repinta la zona invalidada)."""
        M, R = self.M, menulib.RADIUS
        if getattr(self, "_base", None) is None:
            base = self.get_window().create_similar_surface(cairo.CONTENT_COLOR, self.Sw, self.Sh)
            c = cairo.Context(base)
            c.set_source_surface(self.nitida, 0, 0)
            c.paint()
            self.sombra(c, M, M, self.Lw, self.Lh)
            c.save()
            menulib.rounded_rect(c, M, M, self.Lw, self.Lh, R)
            c.clip()
            if self.bg is not None:
                surf, ox, oy, fx, fy = self.bg
                c.save()
                c.translate(ox, oy)
                c.scale(fx, fy)
                c.set_source_surface(surf, 0, 0)
                c.get_source().set_filter(cairo.FILTER_BILINEAR)
                c.paint()
                c.restore()
            c.translate(M, M)
            glass(c, self.Lw, self.Lh, recortado=True)
            c.restore()
            self._base = base
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_surface(self._base, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.set_source_surface(self.sp, M, M)
        cr.paint()
        return not self.HIJOS                           # False: GTK pinta los hijos encima

    # --- sombra en 9 trozos: se dibuja una vez y en cada fotograma solo se copia
    SE = 48                                         # cuanto sobresale (difuminado + desplazamiento)

    def sombra(self, cr, x, y, w, h):
        E, R = self.SE, menulib.RADIUS
        A = E + R + 2                               # esquinas fijas; el centro (2 px) se estira
        if getattr(self, "_sombra", None) is None:
            n = 2 * A + 2
            sh = self.get_window().create_similar_surface(cairo.CONTENT_COLOR_ALPHA, n, n)
            c = cairo.Context(sh)
            b = n - 2 * E
            for i in range(12, 0, -1):
                g = i * 2.6
                menulib.rounded_rect(c, E - g, E - g + 10, b + 2 * g, b + 2 * g, R + g)
                c.set_source_rgba(0, 0, 0, 0.40 * 0.11 * (1 - i / 13) ** 1.6)
                c.fill()
            self._sombra = (sh, n)
        sh, n = self._sombra
        X0, Y0, W, H = x - E, y - E, w + 2 * E, h + 2 * E
        cols = ((0, A, X0, A), (A, 2, X0 + A, W - 2 * A), (A + 2, A, X0 + W - A, A))
        filas = ((0, A, Y0, A), (A, 2, Y0 + A, H - 2 * A), (A + 2, A, Y0 + H - A, A))
        for sx, sw, dx, dw in cols:
            for sy, sh_, dy, dh in filas:
                if dw <= 0 or dh <= 0:
                    continue
                if sx == A and sy == A:
                    continue                        # el centro queda tapado por el cristal
                cr.save()
                cr.rectangle(dx, dy, dw, dh)
                cr.clip()
                cr.translate(dx, dy)
                cr.scale(dw / sw, dh / sh_)
                cr.set_source_surface(sh, -sx, -sy)
                cr.get_source().set_filter(cairo.FILTER_FAST)
                cr.paint()
                cr.restore()


# ---------------- el sol (calculo astronomico, sin red) ----------------
try:                                                # ~/.config/dune/ajustes.json (por defecto, Madrid)
    LAT, LON = float(AJUSTES["lat"]), float(AJUSTES["lon"])
except (TypeError, ValueError):
    LAT, LON = 40.4168, -3.7038


def _sol_basico(fecha):
    """Declinacion (rad) y ecuacion del tiempo (min) para un dia (NOAA)."""
    g = 2 * math.pi / 365 * (fecha.timetuple().tm_yday - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
           - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
           - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    return dec, eqt


def _utc_offset_min(fecha):
    return datetime.datetime(fecha.year, fecha.month, fecha.day, 12).astimezone().utcoffset().total_seconds() / 60


def sol_hora(fecha, elev):
    """(sube, baja) en minutos locales desde las 00:00 cuando el sol cruza 'elev' grados.
    None si ese dia no lo cruza."""
    dec, eqt = _sol_basico(fecha)
    lat = math.radians(LAT)
    c = (math.sin(math.radians(elev)) - math.sin(lat) * math.sin(dec)) / (math.cos(lat) * math.cos(dec))
    if not -1 <= c <= 1:
        return None
    ha = math.degrees(math.acos(c))
    off = _utc_offset_min(fecha)
    medio = 720 - 4 * LON - eqt + off
    return medio - 4 * ha, medio + 4 * ha


def sol_mediodia(fecha):
    _, eqt = _sol_basico(fecha)
    return 720 - 4 * LON - eqt + _utc_offset_min(fecha)


def sol_altura(fecha, minutos):
    """Altura del sol (grados) a esa hora local."""
    dec, eqt = _sol_basico(fecha)
    lat = math.radians(LAT)
    tst = minutos - _utc_offset_min(fecha) + eqt + 4 * LON
    ha = math.radians(tst / 4 - 180)
    s_ = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(ha)
    return math.degrees(math.asin(max(-1, min(1, s_))))


# ---------------- la luna (efemeride de baja precision, ~0.3 grados) ----------------
def luna_altura(fecha, minutos):
    """Altura de la luna (grados) a esa hora local (Meeus simplificado + paralaje)."""
    off = _utc_offset_min(fecha)
    base = datetime.datetime(fecha.year, fecha.month, fecha.day)
    t = base + datetime.timedelta(minutes=minutos - off)          # UTC
    d = (t - datetime.datetime(2000, 1, 1, 12)).total_seconds() / 86400
    r = math.radians
    L = r(218.316 + 13.176396 * d)
    M = r(134.963 + 13.064993 * d)
    Ms = r(357.529 + 0.98560028 * d)
    D = r(297.850 + 12.190749 * d)
    F = r(93.272 + 13.229350 * d)
    lon = L + r(6.289 * math.sin(M) + 1.274 * math.sin(2 * D - M) + 0.658 * math.sin(2 * D)
                + 0.214 * math.sin(2 * M) - 0.186 * math.sin(Ms) - 0.114 * math.sin(2 * F))
    lat = r(5.128 * math.sin(F))
    eps = r(23.439 - 0.0000004 * d)
    ra = math.atan2(math.sin(lon) * math.cos(eps) - math.tan(lat) * math.sin(eps), math.cos(lon))
    dec = math.asin(math.sin(lat) * math.cos(eps) + math.cos(lat) * math.sin(eps) * math.sin(lon))
    gmst = r(280.46061837 + 360.98564736629 * d)
    ha = gmst + r(LON) - ra
    la = r(LAT)
    s_ = math.sin(la) * math.sin(dec) + math.cos(la) * math.cos(dec) * math.cos(ha)
    alt = math.degrees(math.asin(max(-1, min(1, s_))))
    return alt - 0.95 * math.cos(math.radians(alt))              # paralaje horizontal


def luna_fase(fecha, minutos):
    """(fraccion iluminada 0..1, creciente?) por la elongacion sol-luna."""
    e = luna_elongacion(fecha, minutos)
    return (1 - math.cos(e)) / 2, e < math.pi


def luna_elongacion(fecha, minutos):
    """Elongacion sol-luna en longitud ecliptica (rad, 0..2pi): 0 nueva, pi llena."""
    off = _utc_offset_min(fecha)
    t = datetime.datetime(fecha.year, fecha.month, fecha.day) + datetime.timedelta(minutes=minutos - off)
    d = (t - datetime.datetime(2000, 1, 1, 12)).total_seconds() / 86400
    r = math.radians
    L = r(218.316 + 13.176396 * d)
    M = r(134.963 + 13.064993 * d)
    Ms = r(357.529 + 0.98560028 * d)
    D = r(297.850 + 12.190749 * d)
    F = r(93.272 + 13.229350 * d)
    lon = L + r(6.289 * math.sin(M) + 1.274 * math.sin(2 * D - M) + 0.658 * math.sin(2 * D)
                + 0.214 * math.sin(2 * M) - 0.186 * math.sin(Ms) - 0.114 * math.sin(2 * F))
    g = r(357.528 + 0.9856003 * d)
    ls = r(280.460 + 0.9856474 * d) + r(1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    return (lon - ls) % (2 * math.pi)


def luna_orto_ocaso(fecha):
    """(sale, se_pone) en minutos desde las 00:00 de 'fecha' (la puesta puede caer
    mañana, > 1440). None si hoy no sale. Umbral -0.83 (refraccion + semidiametro)."""
    h0, paso = -0.83, 10
    def cruces(m0, m1, sube):
        a = luna_altura(fecha, m0) - h0
        for m in range(m0 + paso, m1 + 1, paso):
            b = luna_altura(fecha, m) - h0
            if (a < 0 <= b) if sube else (a >= 0 > b):
                return m - paso + paso * a / (a - b)
            a = b
        return None
    sale = cruces(0, 1440, True)
    if sale is None:
        return None, None
    return sale, cruces(int(sale), int(sale) + 1800, False)


_LUNACIONES = {}


def luna_proximas(ahora):
    """[(nombre, datetime)] de la proxima llena y la proxima nueva (busqueda + biseccion)."""
    clave = ahora.strftime("%Y%m%d%H")
    if clave in _LUNACIONES:
        return _LUNACIONES[clave]
    hoy = ahora.date()
    m0 = ahora.hour * 60 + ahora.minute
    e = lambda m: luna_elongacion(hoy, m)
    res = []
    for nombre, meta in (("LLENA", math.pi), ("NUEVA", 2 * math.pi)):
        f = lambda m: (e(m) - meta + math.pi) % (2 * math.pi) - math.pi    # <0 antes, >0 despues
        a = m0
        for b in range(m0 + 60, m0 + 31 * 1440, 60):
            if f(a) < 0 <= f(b) and f(b) - f(a) < 1:
                for _ in range(12):
                    c = (a + b) / 2
                    a, b = (c, b) if f(c) < 0 else (a, c)
                res.append((nombre, datetime.datetime(hoy.year, hoy.month, hoy.day) + datetime.timedelta(minutes=b)))
                break
            a = b
    _LUNACIONES.clear()
    _LUNACIONES[clave] = res
    return res


def disco_luna(cr, x, y, R, frac, crece, arriba=True):
    """La luna con su fase real: parte iluminada del cian de los ojos de la figura,
    cara oscura con borde cian; bajo el horizonte, apagada."""
    a = 1.0 if arriba else 0.45
    if arriba:
        h = cairo.RadialGradient(x, y, 0, x, y, R * 3.2)
        h.add_color_stop_rgba(0, *OJOS_CIAN, 0.35 * max(frac, 0.25))
        h.add_color_stop_rgba(1, *OJOS_CIAN, 0)
        cr.set_source(h)
        cr.arc(x, y, R * 3.2, 0, 2 * math.pi)
        cr.fill()
    cr.set_source_rgba(0.04, 0.06, 0.07, 0.9 * a)
    cr.arc(x, y, R, 0, 2 * math.pi)
    cr.fill()
    cr.set_source_rgba(*OJOS_CIAN, 0.55 * a)
    cr.set_line_width(0.8)
    cr.arc(x, y, R, 0, 2 * math.pi)
    cr.stroke()
    lado = 1 if crece else -1                        # hemisferio norte: la creciente luce a la derecha
    k = 1 - 2 * frac                                 # 1 nueva, 0 cuarto, -1 llena
    pts = [(lado * R * math.cos(t), R * math.sin(t))
           for t in (-math.pi / 2 + math.pi * i / 40 for i in range(41))]
    pts += [(lado * k * R * math.cos(t), R * math.sin(t))
            for t in (math.pi / 2 - math.pi * i / 40 for i in range(41))]
    cr.save()
    cr.translate(x, y)
    cr.move_to(*pts[0])
    for q in pts[1:]:
        cr.line_to(*q)
    cr.close_path()
    cr.set_source_rgba(*OJOS_CIAN, a)
    cr.fill()
    cr.restore()

def hm(minutos):
    m = int(round(minutos)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def duracion(minutos):
    m = int(round(minutos))
    h, m = divmod(m, 60)
    return f"{h} h {m} min" if h else f"{m} min"


class SolPanel(Desplegable):
    """El reloj crece hacia abajo: progreso del dia con la curva del sol."""
    FUNDIR = False                   # la hora se queda; debajo aparece lo nuevo
    HORIZONTE = -0.833               # orto/ocaso (refraccion + radio del sol)

    def __init__(self, w, alto_px, aemet=None):
        ancho = int(w.W * w.z)
        self.aemet = aemet               # -> datos de leer_aemet() (orto/ocaso oficiales)
        super().__init__(w, ancho, alto_px, w.W, alto_px / w.z, "Sol")

    def orto_ocaso(self, fecha):
        """Orto y ocaso de AEMET si los hay; si no, calculados."""
        try:
            o, c = (self.aemet() or {})["sol"][fecha.isoformat()]
            a = lambda t: int(t[:2]) * 60 + int(t[3:5])
            return a(o), a(c)
        except (KeyError, TypeError, ValueError):
            return sol_hora(fecha, self.HORIZONTE)

    def clave(self):
        return datetime.datetime.now().strftime("%Y-%m-%dT%H:%M")

    def contenido(self, cr):
        W, H = self.LW, self.LH
        hoy = datetime.date.today()
        ahora = datetime.datetime.now()
        mnow = ahora.hour * 60 + ahora.minute + ahora.second / 60
        orto, ocaso = self.orto_ocaso(hoy)
        alba, anochece = sol_hora(hoy, -6) or (None, None)
        dorada = sol_hora(hoy, 6)
        mediodia = sol_mediodia(hoy)
        ayer = sol_hora(hoy - datetime.timedelta(days=1), self.HORIZONTE)
        hoy_calc = sol_hora(hoy, self.HORIZONTE)       # (la diferencia, con el mismo metodo)
        luz = ocaso - orto
        alt = sol_altura(hoy, mnow)
        top = GRANDE_H
        cr.set_source_rgba(*LINE)
        cr.rectangle(PAD, top, W - 2 * PAD, 1)
        cr.fill()
        # --- titular
        if mnow < orto:
            titular = f"Amanece en {duracion(orto - mnow)}"
        elif mnow < ocaso:
            titular = f"Quedan {duracion(ocaso - mnow)} de luz"
        else:
            manana = self.orto_ocaso(hoy + datetime.timedelta(days=1))[0]
            titular = f"Amanece en {duracion(1440 - mnow + manana)}"
        texto(cr, titular, PAD, top + 16, 22, 600, FG)
        donde = f"Sol a {abs(alt):.0f}° " + ("sobre el horizonte" if alt >= 0 else "bajo el horizonte")
        texto(cr, donde, W - PAD, top + 23, 13, 500, SEC, "r")
        # --- curva del dia: altura del sol de 00:00 a 24:00
        x0, x1 = PAD + 6, W - PAD - 6
        yh = top + 152                                   # horizonte
        arriba, abajo = 92, 34
        emax = max(1.0, sol_altura(hoy, mediodia))
        emin = max(1.0, -min(sol_altura(hoy, 0), sol_altura(hoy, 1439)))
        def X(m):
            return x0 + (x1 - x0) * m / 1440
        def Y(e):
            return yh - (e / emax * arriba if e >= 0 else e / emin * abajo)
        pts = [(X(m), Y(sol_altura(hoy, m))) for m in range(0, 1441, 8)]
        def camino():
            cr.move_to(*pts[0])
            for q in pts[1:]:
                cr.line_to(*q)
        # relleno bajo la curva, solo de dia
        cr.save()
        cr.rectangle(x0, yh - arriba - 10, x1 - x0, arriba + 10)
        cr.clip()
        camino()
        cr.line_to(x1, yh)
        cr.line_to(x0, yh)
        cr.close_path()
        gr = cairo.LinearGradient(0, yh - arriba, 0, yh)
        gr.add_color_stop_rgba(0, *ACC, 0.32)
        gr.add_color_stop_rgba(1, *ACC, 0.02)
        cr.set_source(gr)
        cr.fill()
        camino()                                         # trazo de dia
        cr.set_source_rgba(*FG, 0.9)
        cr.set_line_width(2)
        cr.stroke()
        cr.restore()
        cr.save()                                        # trazo de noche, tenue
        cr.rectangle(x0 - 2, yh, x1 - x0 + 4, abajo + 6)
        cr.clip()
        camino()
        cr.set_source_rgba(*FG, 0.22)
        cr.set_line_width(1.5)
        cr.set_dash([3, 4])
        cr.stroke()
        cr.restore()
        cr.set_source_rgba(*FG, 0.18)                    # horizonte
        cr.rectangle(x0, yh, x1 - x0, 1)
        cr.fill()
        for m, lab in ((orto, hm(orto)), (ocaso, hm(ocaso))):   # orto y ocaso
            cr.set_source_rgba(*FG, 0.85)
            cr.arc(X(m), yh + 0.5, 3, 0, 2 * math.pi)
            cr.fill()
            texto(cr, lab, X(m), yh + abajo + 6, 12, 600, SEC, "c")
        for m, lab in ((0, "00"), (720, "12"), (1440, "24")):
            texto(cr, lab, X(m), yh + abajo + 6, 11, 600, DIM, "c" if 0 < m < 1440 else ("l" if m == 0 else "r"))
        # el sol ahora
        sx, sy = X(mnow), Y(alt)
        if alt >= 0:
            halo = cairo.RadialGradient(sx, sy, 0, sx, sy, 22)
            halo.add_color_stop_rgba(0, *ACC, 0.55)
            halo.add_color_stop_rgba(1, *ACC, 0)
            cr.set_source(halo)
            cr.arc(sx, sy, 22, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(*ACC, 1)
            cr.arc(sx, sy, 7, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(1, 1, 1, 0.9)
            cr.arc(sx, sy, 3, 0, 2 * math.pi)
            cr.fill()
        else:
            cr.set_source_rgba(*FG, 0.55)
            cr.set_line_width(1.5)
            cr.arc(sx, sy, 5, 0, 2 * math.pi)
            cr.stroke()
        # --- recuadros
        dif = (hoy_calc[1] - hoy_calc[0]) - (ayer[1] - ayer[0]) if ayer else 0
        dif_txt = ("+" if dif >= 0 else "−") + f"{abs(dif):.0f} min vs ayer"
        tiles = [
            ("AMANECER", hm(orto), f"alba {hm(alba)}" if alba is not None else None),
            ("ATARDECER", hm(ocaso), f"anochece {hm(anochece)}" if anochece is not None else None),
            ("LUZ", duracion(luz), dif_txt),
            ("HORA DORADA", hm(dorada[1]) if dorada else "—", f"hasta {hm(ocaso)}" if dorada else None),
        ]
        y0, th, gap = yh + abajo + 32, 60, 8
        tw = (W - 2 * PAD - 3 * gap) / 4
        for n, (lab, val, sub) in enumerate(tiles):
            x = PAD + n * (tw + gap)
            cr.set_source_rgba(1, 1, 1, 0.08)
            redondo(cr, x, y0, tw, th, 12)
            cr.fill()
            texto(cr, lab, x + 10, y0 + 7, 10, 700, ACC if lab == "HORA DORADA" else SEC, espacio=0.5)
            texto(cr, val, x + 10, y0 + 21, 17, 600, FG, ancho=tw - 16)
            if sub:
                texto(cr, sub, x + 10, y0 + 42, 10, 500, SEC, ancho=tw - 16)
        texto(cr, f"Mediodía solar {hm(mediodia)}  ·  altura máx. {emax:.0f}°", W / 2, H - PAD - 4, 11, 500, DIM, "c")
        return False


class TiempoPanel(Desplegable):
    """Todo el tiempo de AEMET: cuadrado desde el widget hasta el final de las notas."""
    LADO = 490                       # lado logico del contenido

    def __init__(self, w, lado_px):
        super().__init__(w, lado_px, lado_px, self.LADO, self.LADO, "Tiempo")

    def listo(self):
        return bool(self.wd.d and self.wd.d.get("extra"))

    def clave(self):
        d = self.wd.d or {}
        return (d.get("_t"), datetime.datetime.now().strftime("%Y-%m-%dT%H"))

    def contenido(self, cr):
        """Contenido del panel en unidades logicas (LADO x LADO), estetica cartel de Dune."""
        W = H = self.LADO
        d = self.wd.d
        i = self.wd.actual()
        if i is None:
            texto(cr, "SIN DATOS", W / 2, H / 2, 13, 700, ARENA_SEC, "c", espacio=3)
            return False
        hs = d["horas"]
        clave, t, code, desc = hs[i]
        ex = d.get("extra", {}).get(clave, {})
        hoy = datetime.date.today().isoformat()
        # --- cabecera: ciudad y temperatura a la izquierda; icono, estado y datos a la derecha
        texto(cr, CIUDAD[0].upper(), PAD, PAD - 1, 13, 700, ARENA, espacio=4)
        numero_dune(cr, f"{t}°", PAD, PAD + 30, 62)
        icono_dune(cr, icono_aemet(code), W - PAD, PAD - 8, 50, "r")
        texto(cr, (desc or "—").upper(), W - PAD, PAD + 52, 12, 700, CREMA, "r", ancho=W * 0.55, espacio=1.8)
        mm = d.get("dias", {}).get(hoy)
        if mm:
            texto(cr, f"MÁX {mm[0]}°   MÍN {mm[1]}°", W - PAD, PAD + 72, 11, 600, ARENA_SEC, "r", espacio=1.4)
        # --- recuadros
        info = d.get("info", {}).get(hoy, {})
        viento = "—"
        if ex.get("vvel") is not None:
            viento = "Calma" if ex.get("vdir") == "C" or ex["vvel"] == 0 else f"{ex['vdir']} {ex['vvel']} km/h"
        tiles = [
            ("SENSACIÓN", f"{ex['sens']}°" if ex.get("sens") is not None else "—", None),
            ("HUMEDAD", f"{ex['hum']} %" if ex.get("hum") is not None else "—", None),
            ("VIENTO", viento, f"rachas {ex['racha']} km/h" if ex.get("racha") else None),
            ("LLUVIA", f"{ex['prob']} %" if ex.get("prob") is not None else "—",
             f"UV máx. {info['uv']}" if info.get("uv") is not None else None),
        ]
        y0, th, gap = PAD + 120, 58, 8
        tw = (W - 2 * PAD - 3 * gap) / 4
        for n, (lab, val, sub) in enumerate(tiles):
            x = PAD + n * (tw + gap)
            cr.set_source_rgba(1, 1, 1, 0.07)
            redondo(cr, x, y0, tw, th, 12)
            cr.fill()
            texto(cr, lab, x + 10, y0 + 8, 9, 700, ARENA_SEC, espacio=1.6, ancho=tw - 14)
            texto(cr, val, x + 10, y0 + 22, 16, 600, CREMA, ancho=tw - 16)
            if sub:
                texto(cr, sub, x + 10, y0 + 41, 10, 500, ARENA_SEC, ancho=tw - 16)
        # --- proximas horas
        y = y0 + th + 16
        texto(cr, "PRÓXIMAS HORAS", PAD, y, 10, 700, ACC, espacio=3)
        prox = hs[i + 1:i + 9]
        cw = (W - 2 * PAD) / 8
        for n, (k2, t2, c2, _) in enumerate(prox):
            cx = PAD + cw * n + cw / 2
            e2 = d.get("extra", {}).get(k2, {})
            texto(cr, k2[11:13], cx, y + 19, 11, 700, ARENA_SEC, "c", espacio=1)
            icono(cr, icono_aemet(c2), cx, y + 35, 19, CREMA, "c")
            numero_dune(cr, f"{t2}°", cx, y + 60, 13, "c", esp=0.28)
            if e2.get("prob"):
                texto(cr, f"{e2['prob']}%", cx, y + 78, 10, 600, ARENA_SEC, "c")
        # --- proximos dias
        y += 96
        horizonte(cr, PAD, W - PAD, y)
        y += 10
        texto(cr, "PRÓXIMOS DÍAS", PAD, y, 10, 700, ACC, espacio=3)
        dias = sorted(k for k in d.get("dias", {}) if k >= hoy)[:6]
        if not dias:
            return False
        lo = min(d["dias"][k][1] for k in dias)
        hi = max(d["dias"][k][0] for k in dias)
        rh = (H - PAD - 8 - (y + 18)) / len(dias)
        bx0, bx1 = PAD + 250, W - PAD - 40
        for n, k in enumerate(dias):
            ry = y + 18 + n * rh
            mx, mn = d["dias"][k]
            inf = d.get("info", {}).get(k, {})
            fecha = datetime.date.fromisoformat(k)
            nombre = "HOY" if k == hoy else DIAS_CORTOS[fecha.weekday()].upper()
            cy = ry + rh / 2
            texto(cr, nombre, PAD, cy - 8, 12, 700, CREMA, espacio=2)
            icono(cr, icono_aemet(inf.get("code", "")), PAD + 72, cy - 10, 18, CREMA, "c")
            if inf.get("prob"):
                texto(cr, f"{inf['prob']}%", PAD + 100, cy - 8, 11, 600, ARENA_SEC)
            texto(cr, f"{mn}°", bx0 - 10, cy - 9, 14, 500, ARENA_SEC, "r")
            cr.set_source_rgba(*ARENA, 0.14)
            redondo(cr, bx0, cy - 1.5, bx1 - bx0, 3, 1.5)
            cr.fill()
            span = max(1, hi - lo)
            a = bx0 + (bx1 - bx0) * (mn - lo) / span
            b = bx0 + (bx1 - bx0) * (mx - lo) / span
            g = cairo.LinearGradient(a, 0, max(a + 4, b), 0)
            g.add_color_stop_rgba(0, *ARENA, 0.75)
            g.add_color_stop_rgba(1, *CREMA, 1)
            cr.set_source(g)
            redondo(cr, a, cy - 1.5, max(4, b - a), 3, 1.5)
            cr.fill()
            texto(cr, f"{mx}°", bx1 + 10, cy - 9, 14, 600, CREMA)
        texto(cr, "FUENTE: " + FUENTE_TIEMPO, W - PAD, H - PAD - 2, 8, 700, DIM, "r", espacio=2)
        return False


# ---------------- musica (MPRIS por D-Bus) ----------------
class Musica(Widget):
    def __init__(self, x, y):
        super().__init__(MED, SMALL, x, y)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.player = None        # nombre de bus
        self.meta = {}
        self.estado = "Stopped"
        self.pos = 0              # us
        self.pos_t = time.monotonic()
        self.arte = None          # GdkPixbuf
        self.arte_url = None
        self.bus.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                                  "/org/mpris/MediaPlayer2", None, Gio.DBusSignalFlags.NONE,
                                  self.cambio, None)
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", None, Gio.DBusSignalFlags.NONE,
                                  lambda *a: GLib.timeout_add(300, self.buscar), None)
        self.buscar()
        GLib.timeout_add(1000, self.tic)

    def call(self, dest, iface, method, args=None, sig=None):
        try:
            return self.bus.call_sync(dest, "/org/mpris/MediaPlayer2", iface, method, args, sig,
                                      Gio.DBusCallFlags.NONE, 500, None)
        except GLib.Error:
            return None

    def prop(self, dest, name):
        r = self.call(dest, "org.freedesktop.DBus.Properties", "Get",
                      GLib.Variant("(ss)", ("org.mpris.MediaPlayer2.Player", name)))
        return r.unpack()[0] if r else None

    def buscar(self):
        try:
            r = self.bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                                   "ListNames", None, None, Gio.DBusCallFlags.NONE, 500, None)
            nombres = [n for n in r.unpack()[0] if n.startswith("org.mpris.MediaPlayer2.")]
        except GLib.Error:
            nombres = []
        elegido = None
        for n in nombres:                      # el que suena; si no, el primero
            if self.prop(n, "PlaybackStatus") == "Playing":
                elegido = n
                break
        if elegido is None and self.player in nombres:
            elegido = self.player
        if elegido is None and nombres:
            elegido = nombres[0]
        self.player = elegido
        self.leer()
        return False

    def leer(self):
        if not self.player:
            self.meta, self.estado = {}, "Stopped"
        else:
            self.meta = self.prop(self.player, "Metadata") or {}
            self.estado = self.prop(self.player, "PlaybackStatus") or "Stopped"
            self.pos = self.prop(self.player, "Position") or 0
            self.pos_t = time.monotonic()
        self.cargar_arte(self.meta.get("mpris:artUrl"))
        self.da.queue_draw()

    def cambio(self, conn, sender, path, iface, signal_, params, data):
        changed = params.unpack()[1]
        if "PlaybackStatus" in changed and changed["PlaybackStatus"] == "Playing" and sender:
            # cambiar al reproductor que empieza a sonar
            GLib.idle_add(self.buscar)
            return
        GLib.idle_add(lambda: self.leer() or False)

    def tic(self):
        if self.player and self.estado == "Playing":
            p = self.prop(self.player, "Position")
            if p is not None:
                self.pos, self.pos_t = p, time.monotonic()
            self.da.queue_draw()
        return True

    def cargar_arte(self, url):
        if url == self.arte_url:
            return
        self.arte_url, self.arte = url, None
        if not url:
            return
        S = int((SMALL - 2 * PAD) * self.z)      # pixeles reales

        def listo(path):
            try:
                pb = GdkPixbuf.Pixbuf.new_from_file(path)
                w, h = pb.get_width(), pb.get_height()
                k = S / min(w, h)
                pb = pb.scale_simple(max(S, int(w * k)), max(S, int(h * k)), GdkPixbuf.InterpType.BILINEAR)
                if url == self.arte_url:
                    self.arte = pb
                    self.da.queue_draw()
            except GLib.Error:
                pass
            return False

        if url.startswith("file://"):
            listo(urllib.request.url2pathname(url[7:]))
            return

        def hilo():
            f = os.path.join(CACHE, "arte-" + hashlib.md5(url.encode()).hexdigest())
            try:
                if not os.path.exists(f):
                    with urllib.request.urlopen(url, timeout=10) as r, open(f, "wb") as o:
                        o.write(r.read())
                GLib.idle_add(listo, f)
            except Exception:
                pass
        threading.Thread(target=hilo, daemon=True).start()

    # --- botones
    def botones(self, W, H):
        cy = H - PAD - 16
        x0 = SMALL + 6
        cx = x0 + (W - PAD - x0) / 2
        return {"prev": (cx - 58, cy), "play": (cx, cy), "next": (cx + 58, cy)}

    def zonas(self):
        if not self.player:
            return []
        return [(n, x - 22, y - 20, x + 22, y + 20) for n, (x, y) in self.botones(self.W, self.H).items()]

    def dibujar(self, cr, W, H):
        S = SMALL - 2 * PAD
        # caratula
        redondo(cr, PAD, PAD, S, S, 12)
        cr.save()
        cr.clip()
        if self.arte is not None:
            cr.scale(1 / self.z, 1 / self.z)          # pintar la imagen a pixeles reales (nitida)
            Sr = S * self.z
            Gdk.cairo_set_source_pixbuf(cr, self.arte, PAD * self.z - (self.arte.get_width() - Sr) / 2,
                                        PAD * self.z - (self.arte.get_height() - Sr) / 2)
            cr.paint()
        else:
            cr.set_source_rgba(1, 1, 1, 0.08)
            cr.paint()
            icono(cr, 0xe340, PAD + S / 2, PAD + S / 2 - 26, 44, SEC, "c")
        cr.restore()
        x0 = SMALL + 6
        aw = W - PAD - x0
        if not self.player or not self.meta.get("xesam:title"):
            texto(cr, "Nada sonando", x0, PAD + 50, 18, 600, FG)
            texto(cr, "Pon música en Spotify, Firefox…", x0, PAD + 76, 14, 400, SEC, ancho=aw)
            return
        app = self.player.split(".")[3] if self.player.count(".") >= 3 else ""
        texto(cr, app.upper(), x0, PAD - 2, 11, 700, ACC if self.estado == "Playing" else SEC, ancho=aw)
        texto(cr, self.meta.get("xesam:title", ""), x0, PAD + 18, 18, 600, FG, ancho=aw)
        art = self.meta.get("xesam:artist") or []
        texto(cr, ", ".join(art) if isinstance(art, list) else str(art), x0, PAD + 44, 15, 400, SEC, ancho=aw)
        # progreso
        L = self.meta.get("mpris:length") or 0
        p = self.pos + ((time.monotonic() - self.pos_t) * 1e6 if self.estado == "Playing" else 0)
        y = H - PAD - 64
        cr.set_source_rgba(1, 1, 1, 0.16)
        redondo(cr, x0, y, aw, 4, 2)
        cr.fill()
        if L > 0:
            f = max(0.0, min(1.0, p / L))
            cr.set_source_rgba(*FG, 1)
            redondo(cr, x0, y, max(4, aw * f), 4, 2)
            cr.fill()
            mmss = lambda us: "%d:%02d" % (int(us / 1e6) // 60, int(us / 1e6) % 60)
            texto(cr, mmss(p), x0, y + 8, 11, 500, SEC)
            texto(cr, "-" + mmss(max(0, L - p)), x0 + aw, y + 8, 11, 500, SEC, "r")
        # controles
        for n, (cx, cy) in self.botones(W, H).items():
            if self.hover == n:
                cr.set_source_rgba(1, 1, 1, 0.10)
                cr.arc(cx, cy, 20, 0, 2 * math.pi)
                cr.fill()
            cp = {"prev": 0xe5a4, "next": 0xe5a6,
                  "play": 0xe39e if self.estado == "Playing" else 0xe3d0}[n]
            icono(cr, cp, cx, cy - (17 if n == "play" else 13), 28 if n == "play" else 21, FG, "c")

    def clic(self, x, y, b, e):
        if not self.player or b != 1:
            return
        for n in ("prev", "play", "next"):
            if self.en(n, x, y):
                m = {"prev": "Previous", "play": "PlayPause", "next": "Next"}[n]
                self.call(self.player, "org.mpris.MediaPlayer2.Player", m)
                GLib.timeout_add(150, lambda: self.leer() or False)
                return


# ---------------- temporizador ----------------
class Temporizador(Widget):
    def __init__(self, x, y):
        super().__init__(SMALL, SMALL, x, y)
        self.total = TIMER_MIN * 60
        self.resto = self.total
        self.fin = None           # monotonic de fin si esta en marcha
        GLib.timeout_add(250, self.tic)

    def queda(self):
        return max(0.0, self.fin - time.monotonic()) if self.fin else self.resto

    def tic(self):
        if self.fin:
            if time.monotonic() >= self.fin:
                self.fin, self.resto = None, self.total
                self.avisar()
            self.da.queue_draw()
        return True

    def avisar(self):
        subprocess.Popen(["notify-send", "-a", "Temporizador", "-i", "alarm-symbolic",
                          "Tiempo terminado", f"Han pasado {self.total // 60} minutos"])
        snd = "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"
        if os.path.exists(snd):
            subprocess.Popen(["paplay", snd])

    def dibujar(self, cr, W, H):
        q = self.queda()
        marcha = self.fin is not None
        cx, cy, r = W / 2, H / 2 + 6, (W - 2 * PAD) / 2 - 12
        texto(cr, "CONCENTRACIÓN", PAD, PAD - 2, 11, 700, ACC if marcha else SEC)
        cr.set_line_width(7)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_source_rgba(1, 1, 1, 0.12)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.stroke()
        f = q / self.total if self.total else 0
        if f > 0:
            cr.set_source_rgba(*(ACC if (marcha or q < self.total) else SEC), 1)
            cr.arc(cx, cy, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * f)
            cr.stroke()
        s = int(math.ceil(q))
        texto(cr, "%d:%02d" % (s // 60, s % 60), cx, cy - 22, 34, 300, FG, "c")
        if marcha:
            pista = "pausar"
        elif q < self.total:
            pista = "seguir · clic der. reinicia"
        else:
            pista = "clic: empezar · rueda: min"
        texto(cr, pista, cx, cy + 18, 11, 500, SEC, "c", ancho=r * 1.7)

    def clic(self, x, y, b, e):
        if b == 1:
            if self.fin:
                self.resto, self.fin = self.queda(), None
            else:
                self.fin = time.monotonic() + self.resto
        elif b == 3:
            self.fin, self.resto = None, self.total
        self.da.queue_draw()

    def rueda(self, e):
        if self.fin or self.resto != self.total:
            return
        d = 0
        if e.direction == Gdk.ScrollDirection.UP:
            d = 5
        elif e.direction == Gdk.ScrollDirection.DOWN:
            d = -5
        elif e.direction == Gdk.ScrollDirection.SMOOTH:
            d = -5 if e.delta_y > 0 else 5
        m = max(5, min(120, self.total // 60 + d))
        self.total = self.resto = m * 60
        self.da.queue_draw()


# ---------------- notas ----------------
NOTAS_TXT = os.path.join(DATA, "notas.txt")          # la nota unica de antes (se migra una vez)
NOTAS_JSON = os.path.join(DATA, "notas.json")


class Bloc:
    """Las notas: [{id, titulo, texto, creada, editada}] en notas.json (escritura atomica)."""

    def __init__(self):
        self.notas = []
        try:
            self.notas = json.load(open(NOTAS_JSON))
        except (OSError, ValueError):
            try:
                txt = open(NOTAS_TXT).read().strip()
            except OSError:
                txt = ""
            if txt:
                self.nueva(texto=txt)
                self.guardar()

    def ordenadas(self):
        return sorted(self.notas, key=lambda n: n["editada"], reverse=True)

    def get(self, i):
        return next((n for n in self.notas if n["id"] == i), None)

    def nueva(self, titulo="", texto=""):
        t = time.time()
        n = {"id": f"{t:.6f}", "titulo": titulo, "texto": texto, "creada": t, "editada": t}
        self.notas.append(n)
        return n

    def borrar(self, i):
        self.notas = [n for n in self.notas if n["id"] != i]

    def guardar(self):
        tmp = NOTAS_JSON + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.notas, f, ensure_ascii=False, indent=1)
        os.replace(tmp, NOTAS_JSON)


def parrafo(cr, s, size, weight, ancho, lineas, fam=FONT):
    """Layout con ajuste de linea y como mucho 'lineas' lineas (elipsis al final)."""
    lay = PangoCairo.create_layout(cr)
    PangoCairo.context_set_font_options(lay.get_context(), FOPT)
    fd = Pango.FontDescription(fam)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    lay.set_width(int(ancho * Pango.SCALE))
    lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    lay.set_ellipsize(Pango.EllipsizeMode.END)
    lay.set_height(-lineas)
    lay.set_text(s, -1)
    return lay


def pinta_lay(cr, lay, x, y, color, alpha=1.0):
    cr.move_to(x, y)
    cr.set_source_rgba(*color[:3], alpha)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()
    return lay.get_pixel_size()


# ---------------- horario: nota fijada del bloc ----------------
# DATA/horario.json: {franjas ["15:00-17:00", ...], dias, clases [{dia 0-4, franja, codigo,
# nombre, correo|profe, nota?, desde/hasta "MM-DD" | fechas ["MM-DD", ...]}]}.
# Las clases con desde/hasta solo cuentan en ese tramo; las de fechas, solo esos dias.
HORARIO_JSON = os.path.join(DATA, "horario.json")
DIAS_HOR = ["LUN", "MAR", "MIÉ", "JUE", "VIE"]
DIAS_LARGO = ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"]
_horario = {"mt": None, "d": None}


def horario():
    """El horario (se relee solo si cambia el fichero) o None."""
    try:
        mt = os.path.getmtime(HORARIO_JSON)
    except OSError:
        return None
    if mt != _horario["mt"]:
        try:
            _horario["d"] = json.load(open(HORARIO_JSON))
        except (OSError, ValueError):
            _horario["d"] = None
        _horario["mt"] = mt
    return _horario["d"]


def hor_fecha(mmdd, hoy):
    """'MM-DD' del curso (sep -> ago) que contiene 'hoy'."""
    m, d = map(int, mmdd.split("-"))
    y0 = hoy.year if hoy.month >= 9 else hoy.year - 1
    return datetime.date(y0 if m >= 9 else y0 + 1, m, d)


def hor_corto(f):
    return f"{f.day} {MESES_C[f.month - 1]}"


def hor_estado(c, dia):
    """(toca ese dia, texto corto de fechas)."""
    if "fechas" in c:
        fs = [hor_fecha(x, dia) for x in c["fechas"]]
        if dia in fs:
            return True, "hoy" if dia == datetime.date.today() else hor_corto(dia)
        fut = [f for f in fs if f > dia]
        return False, ("próx. " + hor_corto(fut[0])) if fut else "terminada"
    if "desde" in c:
        a, b = hor_fecha(c["desde"], dia), hor_fecha(c["hasta"], dia)
        if dia < a:
            return False, "desde " + hor_corto(a)
        if dia > b:
            return False, "terminada"
        return True, "hasta " + hor_corto(b)
    return True, ""


def hor_url(h, cl):
    """El aula virtual de una clase (aulas[codigo], su 'aula' o la general) o None."""
    return (h.get("aulas") or {}).get(cl["codigo"]) or cl.get("aula") or h.get("aula_general")


def hor_celda(h, d, f):
    return [c for c in h["clases"] if c["dia"] == d and c["franja"] == f]


def hor_del_dia(h, dia):
    """Por franja, la clase que toca ese dia (o None)."""
    if dia.weekday() > 4:
        return [None] * len(h["franjas"])
    return [next((c for c in hor_celda(h, dia.weekday(), f) if hor_estado(c, dia)[0]), None)
            for f in range(len(h["franjas"]))]


def hor_franja(h, now):
    """(franja en curso o None, primera franja que aun no ha terminado)."""
    hm_ = now.strftime("%H:%M")
    ahora, sig = None, len(h["franjas"])
    for i, fr in enumerate(h["franjas"]):
        a, b = fr.split("-")
        if a <= hm_ < b:
            ahora = i
        if hm_ < b and sig == len(h["franjas"]):
            sig = i
    return ahora, sig


def hor_dia(h, now):
    """El dia que enseña el widget: hoy si aun le queda clase; si no, el proximo con clase.
    -> (fecha, etiqueta)"""
    hoy = now.date()
    _, sig = hor_franja(h, now)
    if any(c is not None for c in hor_del_dia(h, hoy)[sig:]):
        return hoy, "HOY"
    for n in range(1, 15):
        d = hoy + datetime.timedelta(days=n)
        if any(hor_del_dia(h, d)):
            return d, "MAÑANA" if n == 1 else DIAS_LARGO[d.weekday()]
    return hoy, "HOY"


def hor_clave(now=None):
    """Lo que hace cambiar el dibujo del horario: el fichero, el dia y la franja."""
    h = horario()
    if not h:
        return None
    now = now or datetime.datetime.now()
    return (_horario["mt"], now.date(), hor_franja(h, now))


def chip(cr, x, y, txt, color=ARENA_GLOW, alpha=1.0):
    """Etiqueta en capsula (AHORA / SIGUIENTE)."""
    w = texto(cr, txt, 0, -1000, 8, 800, color, espacio=1.2)[0]
    cr.set_source_rgba(*color, 0.18 * alpha)
    redondo(cr, x, y, w + 10, 13, 6.5)
    cr.fill()
    texto(cr, txt, x + 5, y + 1.5, 8, 800, color, espacio=1.2, alpha=alpha)
    return w + 10


class Notas(Widget):
    """Bloc de notas: el widget enseña las ultimas; al pulsar se abre el desplegable (NotasPanel).
    Si hay horario, el widget enseña la nota fijada: las clases de hoy (o del proximo dia)."""

    def __init__(self, x, y, ancho=COL, alto=SMALL, z=Z):
        super().__init__(ancho, alto, x, y, z)
        self.bloc = Bloc()
        self.panel = None
        self.hclave = hor_clave()
        self.armar_minuto()

    def armar_minuto(self):
        GLib.timeout_add(int((60 - time.time() % 60) * 1000) + 50, self.minuto)

    def minuto(self):
        """Cambia de franja o de dia (o el fichero): se repinta; si no, nada."""
        k = hor_clave()
        if k != self.hclave:
            self.hclave = k
            self.da.queue_draw()
            if self.panel is not None:
                self.panel.preparar(forzar=True)
        self.armar_minuto()
        return False

    def dibujar(self, cr, W, H):
        texto(cr, "NOTAS", PAD, PAD - 1, 12, 700, ARENA, espacio=3.5)
        icono_dune(cr, 0xe34c, W - PAD, PAD - 4, 24, "r")
        h = horario()
        if h:
            return self.dibujar_horario(cr, W, H, h)
        notas = self.bloc.ordenadas()
        n = len(notas)
        texto(cr, (f"{n} NOTA" + ("S" if n != 1 else "")) if n else "SIN NOTAS",
              PAD, PAD + 22, 11, 700, CREMA, espacio=1.8)
        horizonte(cr, PAD, W - PAD, PAD + 44, 0.55)
        if not notas:
            texto(cr, "TOCA PARA AÑADIR UNA", PAD, PAD + 60, 10, 700, ARENA_SEC, espacio=1.6)
            return
        y, fin = PAD + 56, H - PAD
        for nota in notas:
            tit = nota["titulo"].strip() or nota["texto"].strip().split("\n")[0]
            cuerpo = nota["texto"].strip() if nota["titulo"].strip() else "\n".join(nota["texto"].strip().split("\n")[1:])
            lt = parrafo(cr, tit or "Nota vacía", 14, 600, W - 2 * PAD, 1)
            lc = parrafo(cr, cuerpo.replace("\n", "  ·  "), 11, 400, W - 2 * PAD, 1) if cuerpo else None
            alto = lt.get_pixel_size()[1] + (lc.get_pixel_size()[1] + 1 if lc else 0)
            if y + alto > fin:
                break
            pinta_lay(cr, lt, PAD, y, CREMA)
            if lc:
                pinta_lay(cr, lc, PAD, y + lt.get_pixel_size()[1] + 1, ARENA_SEC)
            y += alto + 10

    def dibujar_horario(self, cr, W, H, h):
        now = datetime.datetime.now()
        dia, etiqueta = hor_dia(h, now)
        hoy = dia == now.date()
        icono(cr, 0xe3e2, PAD, PAD + 21, 11, ARENA_GLOW)                  # chincheta
        texto(cr, f"{etiqueta} · {DIAS_LARGO[dia.weekday()]} {dia.day}" if etiqueta != DIAS_LARGO[dia.weekday()]
              else f"{etiqueta} {dia.day}", PAD + 16, PAD + 22, 11, 700, CREMA, espacio=1.8)
        horizonte(cr, PAD, W - PAD, PAD + 44, 0.55)
        ya, sig = hor_franja(h, now) if hoy else (None, 0)
        clases = hor_del_dia(h, dia)
        marca = ya if ya is not None and clases[ya] else next(
            (f for f in range(sig, len(clases)) if clases[f]), None)
        y = PAD + 54
        for f, cl in enumerate(clases):
            a, b = h["franjas"][f].split("-")
            al = 0.45 if f < sig else 1.0                                 # ya pasadas: apagadas
            texto(cr, f"{a[:2]}–{b[:2]}", PAD, y + 1, 10, 700, ARENA_SEC, alpha=al, espacio=1)
            if cl is None:
                texto(cr, "Libre", PAD + 40, y, 13, 600, ARENA_SEC, alpha=al * 0.8)
            else:
                w_ = texto(cr, cl["codigo"], PAD + 40, y, 13, 700, CREMA, alpha=al)[0]
                if f == marca:
                    chip(cr, PAD + 40 + w_ + 6, y + 1, "AHORA" if f == ya else "SIGUIENTE")
                pinta_lay(cr, parrafo(cr, cl["nombre"], 10, 400, W - 2 * PAD - 40, 1), PAD + 40, y + 17, ARENA_SEC, al)
            y += 44
        n = len(self.bloc.notas)
        texto(cr, f"+ {n} NOTA" + ("S" if n != 1 else "") if n else "TOCA PARA AÑADIR NOTAS",
              PAD, H - PAD - 12, 9, 700, ARENA_SEC, espacio=1.6, alpha=0.7)

    def clic(self, x, y, b, e):
        """Izquierdo: abre el bloc con el horario ya desplegado (la semana).
        Derecho: abre el bloc directamente en una nota nueva."""
        p = self.panel
        if p is None or b not in (1, 3):
            return
        if p.estado == "cerrado" and time.time() - p.cerrado_t > 0.4:   # (si no, alternar no abre)
            p.hor_sel = None
            if b == 1:
                p.hor_abierta = horario() is not None
            else:
                p.preparar_nueva()                      # crece ya con el editor, sin pasar por la lista
        p.t_abre = e.time
        p.alternar()


NOTAS_CSS = b"""
.bloc, .bloc text { background: transparent; background-color: transparent; color: #fcf2d9;
  font-family: "Overpass"; caret-color: #f3cfa2; border: none; box-shadow: none; outline: none;
  padding: 0; margin: 0; min-height: 0; }
.bloc selection, .bloc text selection { background-color: rgba(243,207,162,0.35); color: #ffffff; }
entry.bloc { font-size: %(t)dpx; font-weight: 700; }
textview.bloc, textview.bloc text { font-size: %(c)dpx; }
.bloc scrollbar, scrolledwindow.bloc { background: transparent; border: none; }
"""


class NotasPanel(Desplegable):
    """El bloc abierto (estilo Keep): tarjetas con titulo y nota en dos columnas;
    clic en una -> se edita en el mismo panel; + -> nota nueva. Crece hacia arriba.
    Animaciones ligeras (mismas curvas que el resto): hover, papelera, borrado,
    recolocar tarjetas, aviso de deshacer y fundido lista <-> editor."""
    LADO = 490
    ARRIBA = True
    HIJOS = True
    T_ABRIR = 0.30                    # mas directo que el resto (0.42)
    TOP = PAD + 56                    # donde empiezan las tarjetas
    GAP = 10
    T_DESHACER = 6.0                  # s para poder deshacer un borrado
    T_HOVER, T_PULSA, T_SALE, T_ENTRA, T_MUEVE, T_AVISO, T_MODO = 0.15, 0.12, 0.20, 0.26, 0.30, 0.24, 0.22

    def __init__(self, w, lado_px):
        self.modo, self.actual, self.scroll, self.zonas = "lista", None, 0.0, []
        self.version = 0
        self.encima = None               # tarjeta bajo el raton (enseña su papelera)
        self.sobre_papelera = None
        self.borrada = None              # (nota, indice) de la ultima borrada, para deshacer
        self.deshacer_id = None
        self.va = {}                     # animaciones: clave -> [desde, hasta, t0, dur, curva]
        self.tick_n = None
        self.suave = False               # False: posiciones directas (al abrir); True: se deslizan
        self.vistas = set()              # tarjetas ya pintadas (las nuevas entran con fundido)
        self.saliendo = {}               # id -> (nota, x, y, h): tarjetas borrandose
        self.sp_viejo = None             # la imagen anterior, para el fundido de modo
        self.hor_abierta = False         # la nota fijada del horario: plegada (hoy) / la semana
        self.hor_sel = None              # (dia, franja) con la ficha abierta
        super().__init__(w, lado_px, lado_px, self.LADO, self.LADO, "Notas")
        self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("scroll-event", self.on_scroll)
        self.connect("motion-notify-event", self.on_motion)
        gw = self.get_window()                    # ya esta realizada (show_all): add_events no basta
        if gw is not None:
            gw.set_events(gw.get_events() | Gdk.EventMask.POINTER_MOTION_MASK
                          | Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        k = self.k
        prov = Gtk.CssProvider()
        prov.load_from_data(NOTAS_CSS % {b"t": round(19 * k), b"c": round(14 * k)})
        self.fijo = Gtk.Fixed()
        self.titulo = Gtk.Entry()
        self.titulo.set_placeholder_text("Título")
        self.titulo.set_has_frame(False)
        self.cuerpo = Gtk.TextView()
        self.cuerpo.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.sc = Gtk.ScrolledWindow()
        self.sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.sc.add(self.cuerpo)
        for wdg in (self.titulo, self.cuerpo, self.sc):
            wdg.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            wdg.get_style_context().add_class("bloc")
        # posicion del editor (logico -> ventana): dentro de la tarjeta grande
        ex, ey, ew = PAD + 16, self.TOP + 14, self.LADO - 2 * PAD - 32
        self.titulo.set_size_request(int(ew * k), int(30 * k))
        self.sc.set_size_request(int(ew * k), int((self.LADO - PAD - 40 - (ey + 44)) * k))
        self.fijo.put(self.titulo, self.M + int(ex * k), self.M + int(ey * k))
        self.fijo.put(self.sc, self.M + int(ex * k), self.M + int((ey + 44) * k))
        self.add(self.fijo)
        self.titulo.connect("changed", self.cambio)
        self.cuerpo.get_buffer().connect("changed", self.cambio)
        self.titulo.connect("activate", lambda *_: self.cuerpo.grab_focus())
        self.guardar_id = None

    # --- datos
    @property
    def bloc(self):
        return self.wd.bloc

    def clave(self):
        return (self.modo, self.actual, round(self.scroll), self.version, self.encima,
                hor_clave(), self.hor_abierta, self.hor_sel)

    # --- animaciones
    def val(self, clave, defecto=0.0):
        a = self.va.get(clave)
        if a is None:
            return defecto
        v0, v1, t0, dur, curva = a
        t = min(1.0, (time.monotonic() - t0) / dur)
        return v0 + (v1 - v0) * curva(t)

    def ir(self, clave, destino, dur, curva=ease_out_cubic, desde=None):
        v0 = self.val(clave, destino) if desde is None else desde
        self.va[clave] = [v0, destino, time.monotonic(), dur, curva]
        if self.tick_n is None and self.get_window() is not None:
            self.tick_n = self.add_tick_callback(self._tick)

    def fijar(self, clave, v):
        self.va[clave] = [v, v, 0.0, 1.0, ease_out_cubic]

    def activo(self):
        now = time.monotonic()
        return any(now - a[2] < a[3] for a in self.va.values())

    def _tick(self, widget, clock):
        self.repinta(self.zona_tick())
        if self.modo == "editar":
            self.fijo.set_opacity(self.val("modo", 1.0))
        if not self.activo():
            self.tick_n = None
            self.sp_viejo = None
            for i in [i for i in self.saliendo if self.val(("a", i), 0) <= 0.001]:
                del self.saliendo[i]
            self.repinta()
            return False
        return True

    def repinta(self, zona=None):
        """Solo el contenido del panel. zona=(x, y, w, h) logica: repinta y manda al
        servidor solo ese trozo (un hover o una papelera no rehacen todo el panel)."""
        win = self.get_window()
        if win is None or self.estado == "cerrado":
            return
        k = self.k
        nuevo = self.sp is None or getattr(self, "_sp_propia", None) is not self.sp
        if nuevo:
            self.sp = win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, self.Lw, self.Lh)
            self._sp_propia = self.sp
            zona = None
        cr = cairo.Context(self.sp)
        if zona is not None:
            zx, zy, zw, zh = zona
            px, py = int(zx * k) - 2, int(zy * k) - 2
            pw, ph = int(zw * k) + 5, int(zh * k) + 5
            cr.rectangle(px, py, pw, ph)
            cr.clip()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        v = self.val("modo", 1.0)
        if self.sp_viejo is not None and v < 1:            # fundido entre lista y editor
            cr.set_source_surface(self.sp_viejo, 0, 0)
            cr.paint_with_alpha(1 - v)
        cr.scale(k, k)
        if v < 1:
            cr.translate(0, (1 - v) * 6)
            cr.push_group()
            self.contenido(cr)
            cr.pop_group_to_source()
            cr.paint_with_alpha(v)
        else:
            self.contenido(cr)
        self.sp_clave = self.clave()
        if zona is None:
            self.queue_draw_area(self.M, self.M, self.Lw, self.Lh)
        else:
            self.queue_draw_area(self.M + px, self.M + py, pw, ph)

    def zona_tick(self):
        """Que trozo cambia en este fotograma: None = todo el panel."""
        now = time.monotonic()
        activas = [c for c, a in self.va.items() if now - a[2] < a[3] + 0.05]
        if not activas or self.saliendo:
            return None
        zonas = []
        geo = getattr(self, "geo", {})
        cw = (self.LADO - 2 * PAD - self.GAP) / 2
        for c in activas:
            if isinstance(c, tuple) and c[0] in ("h", "ht", "p") and c[1] in geo:
                x, y, h = geo[c[1]]
                zonas.append((x - 2, y - self.scroll - 2, cw + 4, h + 4))
            elif c in ("aviso", "cuenta"):
                zonas.append(((self.LADO - 268) / 2 - 2, self.LADO - PAD - 40 - 2, 272, 56))
            else:
                return None                                # se mueve algo grande: todo
        x0 = min(z[0] for z in zonas)
        y0 = min(z[1] for z in zonas)
        x1 = max(z[0] + z[2] for z in zonas)
        y1 = max(z[1] + z[3] for z in zonas)
        return (x0, y0, x1 - x0, y1 - y0)

    def refrescar(self):
        """Cambio de datos: el contenido, la foto del widget (para cerrar) y el widget."""
        self.version += 1
        if self.estado == "cerrado":
            self.sp = None
            self.preparar()
        else:
            self.repinta()
            self.sw = self.foto_widget()
        self.wd.redibuja()

    def cambiar_modo(self, modo, actual):
        self.sp_viejo = None
        if self.estado == "abierto" and self.sp is not None:   # copia: sp se reutiliza y se repinta encima
            self.sp_viejo = self.get_window().create_similar_surface(cairo.CONTENT_COLOR_ALPHA, self.Lw, self.Lh)
            c = cairo.Context(self.sp_viejo)
            c.set_source_surface(self.sp, 0, 0)
            c.paint()
        self.modo, self.actual = modo, actual
        self.encima = self.sobre_papelera = None
        for c in [c for c in self.va if isinstance(c, tuple) and c[0] in ("h", "ht")]:
            self.fijar(c, 0.0)                    # sin resaltes viejos: los rehace el siguiente movimiento
        self.ir("modo", 1.0, self.T_MODO, desde=0.0)

    # --- dibujo
    def contenido(self, cr):
        W = H = self.LADO
        if self.modo == "editar":
            return self.contenido_editor(cr, W, H)
        notas = self.bloc.ordenadas()
        hor = horario()
        texto(cr, "NOTAS", PAD, PAD - 1, 13, 700, ARENA, espacio=4)
        n = len(notas)
        cuenta = (f"{n} NOTA" + ("S" if n != 1 else "")) if n else "SIN NOTAS"
        texto(cr, ("1 FIJADA · " + cuenta) if hor else cuenta, PAD, PAD + 20, 11, 700, CREMA, espacio=1.8)
        icono_dune(cr, 0xe3d6, W - PAD, PAD - 6, 34, "r")             # + nota nueva
        self.zonas = [("nueva", W - PAD - 40, PAD - 8, 44, 44)]
        horizonte(cr, PAD, W - PAD, PAD + 44, 0.55)
        if not notas and not self.saliendo and not hor:
            texto(cr, "PULSA + PARA ESCRIBIR LA PRIMERA", W / 2, H / 2, 11, 700, ARENA_SEC, "c", espacio=1.8)
            self.aviso(cr, W, H)
            return False
        # dos columnas tipo Keep: cada tarjeta va a la columna mas corta
        cw = (W - 2 * PAD - self.GAP) / 2
        cols = [0.0, 0.0]
        cr.save()
        cr.rectangle(0, self.TOP - 4, W, H - self.TOP + 4)
        cr.clip()
        base = 0.0                                                     # las notas, debajo de la fijada
        if hor:
            hc = self.hor_tarjeta(cr, hor, W, H)
            base = hc + self.GAP
            if not notas and not self.saliendo:
                texto(cr, "PULSA + PARA ESCRIBIR UNA NOTA", W / 2, self.TOP + base + 20 - self.scroll,
                      10, 700, ARENA_SEC, "c", espacio=1.8, alpha=0.7)
        for i, (nota, x, y, h) in list(self.saliendo.items()):      # las que se van, debajo
            a = self.val(("a", i), 0)
            if a > 0.001:
                self.tarjeta(cr, nota, x, y - self.scroll, cw, a, 1 - a)
        for nota in notas:
            i = nota["id"]
            lt, lc = self.textos(cr, nota, cw)
            h = 24 + (lt.get_pixel_size()[1] if lt else 0) + (lc.get_pixel_size()[1] if lc else 0) + (6 if lt and lc else 0)
            c = 0 if cols[0] <= cols[1] else 1
            tx, ty = PAD + c * (cw + self.GAP), cols[c]
            cols[c] += h + self.GAP
            x, y = self.pos(("x", i), tx), self.TOP + base + self.pos(("y", i), ty)   # se deslizan si cambian
            if i not in self.vistas:                                       # nueva (o deshecha): entra
                self.vistas.add(i)
                if self.suave:
                    self.ir(("a", i), 1.0, self.T_ENTRA, desde=0.0)
                else:
                    self.fijar(("a", i), 1.0)
            a = self.val(("a", i), 1.0)
            y -= self.scroll
            if y > H or y + h < self.TOP - 4:
                continue
            self.tarjeta(cr, nota, x, y + (1 - a) * 8, cw, a, 0, lt, lc, h)
            self.geo = getattr(self, "geo", {})
            self.geo[i] = (x, y + self.scroll, h)
            if self.val(("h", i)) > 0.5:
                self.zonas.append(("borrar:" + i, x + cw - 30, y + 2, 28, 28))
            self.zonas.append((i, x, y, cw, h))
        cr.restore()
        self.alto_lista = base + max(cols)
        if hor and self.hor_sel is not None:
            self.hor_ficha(cr, hor, W, H)
        if self.alto_lista > H - self.TOP - PAD:                        # sombra de "hay mas"
            g = cairo.LinearGradient(0, H - 40, 0, H)
            g.add_color_stop_rgba(0, 0, 0, 0, 0)
            g.add_color_stop_rgba(1, 0, 0, 0, 0.35)
            cr.set_source(g)
            cr.rectangle(0, H - 40, W, 40)
            cr.fill()
        self.aviso(cr, W, H)
        return False

    # --- la nota fijada: horario (plegada = un dia; desplegada = la semana)
    H_PLEGADA = 168
    T_HOR = 0.34

    def hor_alto(self):
        e = self.val("hx", 1.0 if self.hor_abierta else 0.0)
        return self.H_PLEGADA + (self.LADO - self.TOP - PAD - self.H_PLEGADA) * e, e

    def hor_tarjeta(self, cr, h, W, H):
        hc, e = self.hor_alto()
        x, y, w = PAD, self.TOP - self.scroll, W - 2 * PAD
        self.hor_geo = {}
        self.zonas.append(("hor", x, y, w, 36 if self.hor_abierta else hc))
        if y + hc < self.TOP - 4 or y > H:
            return hc
        now = datetime.datetime.now()
        cr.set_source_rgba(1, 1, 1, 0.09 - 0.03 * e)
        redondo(cr, x, y, w, hc, 12)
        cr.fill()
        cr.set_source_rgba(*ARENA_GLOW, 0.22)
        cr.set_line_width(1)
        redondo(cr, x + 0.5, y + 0.5, w - 1, hc - 1, 12)
        cr.stroke()
        icono(cr, 0xe3e2, x + 12, y + 11, 13, ARENA_GLOW)
        texto(cr, "HORARIO", x + 30, y + 12, 12, 700, CREMA, espacio=2.2)
        dia, etiqueta = hor_dia(h, now)
        lunes = now.date() + datetime.timedelta(days=-now.weekday() if now.weekday() < 5 else 7 - now.weekday())
        if e < 0.5:
            sub = f"{etiqueta} · {DIAS_LARGO[dia.weekday()]}" if etiqueta in ("HOY", "MAÑANA") else f"{etiqueta} {dia.day}"
            sub += "  ·  VER SEMANA"
        else:
            sub = f"SEMANA DEL {lunes.day} {MESES_C[lunes.month - 1].upper()}  ·  PLEGAR"
        texto(cr, sub, x + w - 40, y + 13, 10, 700, ARENA_SEC, "r", espacio=1.6)
        icono(cr, 0xe13c if e >= 0.5 else 0xe136, x + w - 14, y + 11, 14, ARENA_SEC, "r")
        cr.save()
        cr.rectangle(x, y + 34, w, hc - 36)
        cr.clip()
        if e < 0.6:                                                    # el dia: se funde al abrir
            img = self.hor_dia_img(cr, h, w, now, dia)
            self.hor_blit(cr, img, x, y + 40 - 6, 1 - e / 0.6)
        if e > 0.15:                                                   # la semana: aparece al bajar
            img, geo = self.hor_tabla_img(cr, h, w - 12, self.LADO - self.TOP - PAD - 42, lunes, now)
            self.hor_blit(cr, img, x + 6, y + 36, min(1.0, (e - 0.15) / 0.6))
            sel = geo.get(self.hor_sel)                                # la celda con ficha: encima de la foto
            if sel is not None and e > 0.95:
                gx, gy, gw, gh = sel
                cr.set_source_rgba(*ARENA_GLOW, 0.45)
                cr.set_line_width(1.2)
                redondo(cr, x + 6 + gx + 0.6, y + 36 + gy + 0.6, gw - 1.2, gh - 1.2, 8)
                cr.stroke()
            if e > 0.95:
                for (d, f), (gx, gy, gw, gh) in geo.items():
                    self.hor_geo[(d, f)] = (x + 6 + gx, y + 36 + gy, gw, gh)
                    self.zonas.append((f"hor:{d}:{f}", x + 6 + gx, y + 36 + gy, gw, gh))
        cr.restore()
        return hc

    @staticmethod
    def hor_blit(cr, img, x, y, alpha):
        """Pega una foto pre-dibujada pixel a pixel: sin escalar ni interpolar (copiarla con
        la escala k y su inversa obligaba a cairo a remuestrearla entera en cada fotograma)."""
        cr.save()
        dx, dy = cr.user_to_device(x, y)
        cr.identity_matrix()
        cr.set_source_surface(img, round(dx), round(dy))
        if alpha >= 0.999:
            cr.paint()
        elif alpha > 0.001:
            cr.paint_with_alpha(alpha)
        cr.restore()

    def hor_foto(self, cr, w, alto):
        """Superficie para una foto del horario, del mismo tipo que la de destino
        (en pantalla, la del servidor X: pegarla no la vuelve a subir cada vez)."""
        k = getattr(self, "k", 1.0)
        sf = cr.get_target().create_similar(cairo.CONTENT_COLOR_ALPHA, int(w * k) + 2, int(alto * k) + 2)
        c = cairo.Context(sf)
        c.scale(k, k)
        return sf, c

    def hor_dia_img(self, cr, h, w, now, dia):
        """Las filas del dia (plegada), pre-dibujadas: el panel entero se repinta con cada
        animacion (hover de tarjetas, papelera...) y maquetar sus ~15 textos era lo caro."""
        k = getattr(self, "k", 1.0)
        clave = (hor_clave(now), dia, round(w), round(k * 1000))
        c = getattr(self, "_hor_dia", None)
        if c is not None and c[0] == clave:
            return c[1]
        sf, c2 = self.hor_foto(cr, w, 42 * len(h["franjas"]) + 10)
        self.hor_dia_filas(c2, h, 0, 6, w, now, dia)
        self._hor_dia = (clave, sf)
        return sf

    def hor_dia_filas(self, cr, h, x, y, w, now, dia):
        hoy = dia == now.date()
        ya, sig = hor_franja(h, now) if hoy else (None, 0)
        clases = hor_del_dia(h, dia)
        marca = ya if ya is not None and clases[ya] else next(
            (f for f in range(sig, len(clases)) if clases[f]), None)
        for f, cl in enumerate(clases):
            a, b = h["franjas"][f].split("-")
            al = 0.45 if f < sig else 1.0
            if f == marca:
                cr.set_source_rgba(*ARENA_GLOW, 0.10)
                redondo(cr, x + 6, y - 5, w - 12, 38, 8)
                cr.fill()
            texto(cr, f"{a} – {b}", x + 14, y + 2, 10, 700, ARENA_SEC, alpha=al, espacio=1)
            if cl is None:
                texto(cr, "Libre", x + 112, y + 6, 13, 600, ARENA_SEC, alpha=al * 0.8)
            else:
                texto(cr, cl["codigo"], x + 112, y, 13, 700, CREMA, alpha=al)
                pinta_lay(cr, parrafo(cr, cl["nombre"], 10, 400, w - 112 - 90, 1), x + 112, y + 16, ARENA_SEC, al)
            if f == marca:
                t = "AHORA" if f == ya else "SIGUIENTE"
                chip(cr, x + w - 22 - texto(cr, t, 0, -1000, 8, 800, ARENA_GLOW, espacio=1.2)[0], y + 3, t)
            y += 42

    def hor_tabla_img(self, destino, h, w, alto, lunes, now):
        """La tabla pre-dibujada a resolucion de pantalla (maquetar ~40 textos cuesta
        ~10 ms): solo se rehace si cambia la franja, el dia o el fichero. La celda
        elegida se marca encima (elegir una no rehace la tabla)."""
        k = getattr(self, "k", 1.0)
        clave = (hor_clave(now), lunes, round(w), round(alto), round(k * 1000))
        c = getattr(self, "_hor_img", None)
        if c is not None and c[0] == clave:
            return c[1], c[2]
        sf, cr = self.hor_foto(destino, w, alto)
        geo = self.hor_tabla(cr, h, 0, 0, w, alto, lunes, now)
        self._hor_img = (clave, sf, geo)
        return sf, geo

    def hor_tabla(self, cr, h, x, y, w, alto, lunes, now):
        geo = {}
        hora_w, gap, cab = 40, 4, 22
        nf = len(h["franjas"])
        cw = (w - hora_w - 4 * gap) / 5
        fh = (alto - cab - (nf - 1) * gap) / nf
        hoy = now.date()
        dh = (hoy - lunes).days
        ya = hor_franja(h, now)[0] if 0 <= dh < 5 else None
        if 0 <= dh < 5:                                                # la columna de hoy
            cx = x + hora_w + dh * (cw + gap)
            cr.set_source_rgba(*ARENA_GLOW, 0.07)
            redondo(cr, cx - 2, y - 2, cw + 4, alto + 4, 10)
            cr.fill()
        for d in range(5):
            cx = x + hora_w + d * (cw + gap)
            texto(cr, DIAS_HOR[d], cx + cw / 2, y + 3, 10, 800, ARENA_GLOW if d == dh else ARENA_SEC, "c", espacio=2)
        for f in range(nf):
            fy = y + cab + f * (fh + gap)
            a, b = h["franjas"][f].split("-")
            texto(cr, a[:2], x + hora_w - 10, fy + 4, 13, 700, CREMA, "r")
            texto(cr, b[:2], x + hora_w - 10, fy + 22, 10, 600, ARENA_SEC, "r")
            for d in range(5):
                cx = x + hora_w + d * (cw + gap)
                dia = lunes + datetime.timedelta(days=d)
                ahora = d == dh and f == ya
                cr.set_source_rgba(1, 1, 1, 0.11 if ahora else 0.065)
                redondo(cr, cx, fy, cw, fh, 8)
                cr.fill()
                if ahora:
                    cr.set_source_rgba(*ARENA_GLOW, 0.75)
                    cr.set_line_width(1.2)
                    redondo(cr, cx + 0.6, fy + 0.6, cw - 1.2, fh - 1.2, 8)
                    cr.stroke()
                cs = hor_celda(h, d, f)
                if cs:
                    geo[(d, f)] = (cx, fy, cw, fh)
                n = len(cs)
                for k, cl in enumerate(cs):
                    sy = fy + 6 + k * (fh - 10) / n
                    toca, txt = hor_estado(cl, dia)
                    al = 1.0 if toca else (0.75 if "fechas" in cl and txt != "terminada" else 0.5)
                    if k:
                        cr.set_source_rgba(1, 1, 1, 0.10)
                        cr.rectangle(cx + 6, sy - 3, cw - 12, 0.8)
                        cr.fill()
                    texto(cr, cl["codigo"], cx + 6, sy, 9.5, 800, CREMA, alpha=al, ancho=cw - 10)
                    hh = pinta_lay(cr, parrafo(cr, cl["nombre"], 8, 400, cw - 12, 4 if n == 1 else 2),
                                   cx + 6, sy + 13, ARENA_SEC, al)[1]
                    extra = " · ".join(p for p in (cl.get("nota", ""), txt) if p)
                    if extra:
                        texto(cr, extra, cx + 6, sy + 15 + hh, 7.5, 700, ARENA_GLOW if txt == "hoy" else ARENA_SEC,
                              alpha=al, ancho=cw - 10)
                if ahora and n == 1:
                    chip(cr, cx + 6, fy + fh - 19, "AHORA")
        return geo

    def hor_ficha(self, cr, h, W, H):
        """Ficha de una celda: nombre entero, profe o correo y las fechas."""
        geo = getattr(self, "hor_geo", {}).get(self.hor_sel)
        if geo is None:
            return
        zx, zy, zw, zh = geo
        d, f = self.hor_sel
        hoy = datetime.date.today()
        pw = 250
        bloques = []                                                   # (codigo, layout nombre, quien, fechas)
        clases = hor_celda(h, d, f)
        con_aula = any(hor_url(h, cl) for cl in clases)
        for cl in clases:
            if "fechas" in cl:
                fs = "Días: " + ", ".join(hor_corto(hor_fecha(x, hoy)) for x in cl["fechas"])
            elif "desde" in cl:
                fs = f"Del {hor_corto(hor_fecha(cl['desde'], hoy))} al {hor_corto(hor_fecha(cl['hasta'], hoy))}"
            else:
                fs = ""
            cod = cl["codigo"] + (f"  ·  {cl['nota']}" if cl.get("nota") else "")
            bloques.append((cod, parrafo(cr, cl["nombre"], 10, 400, pw - 28, 3),
                            cl.get("correo") or cl.get("profe", ""), fs))
        alto_b = [20 + l.get_pixel_size()[1] + 16 + (16 if fs else 0) for _, l, _, fs in bloques]
        ph = 34 + sum(alto_b) + 12 * (len(bloques) - 1) + 8 + (18 if con_aula else 0)
        arriba, abajo = self.TOP + 30, H - PAD - ph                    # limites en vertical
        if zx - pw - 8 >= PAD:                                         # a la izquierda de la celda
            px, py = zx - pw - 8, min(max(zy + zh / 2 - ph / 2, arriba), abajo)
        elif zx + zw + 8 + pw <= W - PAD:                              # a la derecha
            px, py = zx + zw + 8, min(max(zy + zh / 2 - ph / 2, arriba), abajo)
        else:                                                          # columnas del medio: encima o debajo
            px = min(max(zx + zw / 2 - pw / 2, PAD), W - PAD - pw)
            if zy + zh + 8 <= abajo:
                py = zy + zh + 8
            elif zy - ph - 8 >= arriba:
                py = zy - ph - 8
            else:
                py = min(max(zy + zh / 2 - ph / 2, arriba), abajo)
        v = self.val("ficha", 1.0)
        cr.push_group()
        cr.set_source_rgba(0, 0, 0, 0.35)
        redondo(cr, px + 2, py + 4, pw, ph, 12)
        cr.fill()
        cr.set_source_rgba(0.13, 0.08, 0.06, 0.96)
        redondo(cr, px, py, pw, ph, 12)
        cr.fill()
        cr.set_source_rgba(*ARENA_GLOW, 0.35)
        cr.set_line_width(1)
        redondo(cr, px + 0.5, py + 0.5, pw - 1, ph - 1, 12)
        cr.stroke()
        a, b = h["franjas"][f].split("-")
        texto(cr, f"{DIAS_LARGO[d]} · {a} – {b}", px + 14, py + 12, 10, 800, ARENA_GLOW, espacio=1.6)
        yy = py + 34
        self.hor_ficha_geo = []                                        # (clase, y0, y1): a cual va el doble clic
        for i, ((cod, lay, quien, fs), ab) in enumerate(zip(bloques, alto_b)):
            self.hor_ficha_geo.append((clases[i], yy - 6 if i else py, yy + ab + 6))
            if i:
                cr.set_source_rgba(1, 1, 1, 0.10)
                cr.rectangle(px + 14, yy - 7, pw - 28, 0.8)
                cr.fill()
            texto(cr, cod, px + 14, yy, 12, 800, CREMA)
            hh = pinta_lay(cr, lay, px + 14, yy + 18, ARENA_SEC)[1]
            texto(cr, quien, px + 14, yy + 20 + hh, 10, 600, OJOS_CIAN)
            if fs:
                texto(cr, fs, px + 14, yy + 36 + hh, 9, 600, ARENA_SEC, ancho=pw - 28)
            yy += ab + 12
        if con_aula:
            texto(cr, "DOBLE CLIC: ABRIR AULA VIRTUAL", px + 14, py + ph - 22, 8, 800, ARENA_SEC,
                  espacio=1.4, alpha=0.7)
        cr.pop_group_to_source()
        cr.paint_with_alpha(v)
        self.zonas.insert(0, ("hor_ficha", px, py, pw, ph))

    def hor_plegar(self, abrir):
        e = self.hor_alto()[1]                                         # desde donde este (sin valor: la otra punta)
        self.hor_abierta, self.hor_sel = abrir, None
        self.ir("hx", 1.0 if abrir else 0.0, self.T_HOR, ease_in_out_cubic, desde=e)
        self.repinta()

    def hor_aula(self, h, d, f, y):
        """Clic central en una asignatura de la semana: abre su aula virtual
        (aulas[codigo] del json; si no tiene, la lista de cursos)."""
        cs = hor_celda(h, d, f)
        geo = getattr(self, "hor_geo", {}).get((d, f))
        if not cs or geo is None:
            return
        gy, gh = geo[1], geo[3]
        n = len(cs)
        cl = cs[min(n - 1, max(0, int((y - gy - 6) / ((gh - 10) / n))))]   # en celdas partidas, la de arriba o la de abajo
        self.hor_abrir_aula(h, cl)

    def hor_abrir_aula(self, h, cl):
        url = hor_url(h, cl)
        if not url:
            return
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error as err:
            print("aula virtual:", err, file=sys.stderr)
            return
        self.hor_sel = None
        self.cerrar()                                                  # que se vea el navegador

    def hor_clic(self, x, y, e=None):
        """Clics de la nota fijada. True si el clic era suyo."""
        h = horario()
        if self.modo != "lista" or not h:
            return False
        dentro = next((z for z, zx, zy, zw, zh in self.zonas
                       if z.startswith("hor") and zx <= x < zx + zw and zy <= y < zy + zh), None)
        if e is not None and e.button == 2:                            # clic central: abre el aula (solo con la semana abierta)
            if e.type == Gdk.EventType.BUTTON_PRESS and dentro and dentro.startswith("hor:") and self.hor_abierta:
                d, f = map(int, dentro.split(":")[1:])
                self.hor_aula(h, d, f, y)
            return dentro is not None or self.hor_sel is not None
        if self.hor_sel is not None and dentro == "hor_ficha":         # doble clic en la ficha: abre el aula virtual
            if e is not None and e.type == Gdk.EventType._2BUTTON_PRESS:
                cl = next((c for c, y0, y1 in getattr(self, "hor_ficha_geo", []) if y0 <= y < y1), None)
                if cl is not None and hor_url(h, cl):
                    self.hor_abrir_aula(h, cl)
            return True                                                # un clic en la ficha no hace nada
        if e is not None and e.type in (Gdk.EventType._2BUTTON_PRESS, Gdk.EventType._3BUTTON_PRESS):
            return dentro is not None or self.hor_sel is not None      # el 2o/3er clic rapido ya no hace nada extra
        if self.hor_sel is not None:                                   # ficha abierta: un clic fuera la cierra
            celda = tuple(map(int, dentro.split(":")[1:])) if dentro and dentro.startswith("hor:") else None
            self.hor_sel = celda if celda != self.hor_sel else None
            if self.hor_sel:
                self.ir("ficha", 1.0, 0.15, desde=0.0)
            self.repinta()
            return True
        if dentro == "hor":
            self.hor_plegar(not self.hor_abierta)
            return True
        if dentro and dentro.startswith("hor:"):
            self.hor_sel = tuple(map(int, dentro.split(":")[1:]))
            self.ir("ficha", 1.0, 0.15, desde=0.0)
            self.repinta()
            return True
        return False

    def pos(self, clave, destino):
        a = self.va.get(clave)
        if a is None or not self.suave:
            self.fijar(clave, destino)
            return destino
        if abs(a[1] - destino) > 0.5:
            self.ir(clave, destino, self.T_MUEVE)
        return self.val(clave, destino)

    def textos(self, cr, nota, cw):
        """Layouts de la tarjeta, cacheados por contenido (maquetar texto es lo caro)."""
        cache = self.__dict__.setdefault("_lays", {})
        clave = (nota["titulo"], nota["texto"], round(cw))
        hit = cache.get(nota["id"])
        if hit is not None and hit[0] == clave:
            for l in hit[1]:
                if l is not None:
                    PangoCairo.update_layout(cr, l)
            return hit[1]
        lays = self._textos(cr, nota, cw)
        cache[nota["id"]] = (clave, lays)
        return lays

    def _textos(self, cr, nota, cw):
        tit, cuerpo = nota["titulo"].strip(), nota["texto"].strip()
        lt = parrafo(cr, tit, 14, 700, cw - 24, 2) if tit else None
        lc = parrafo(cr, cuerpo, 12, 400, cw - 24, 9) if cuerpo else None
        if not lt and not lc:
            lc = parrafo(cr, "Nota vacía", 12, 400, cw - 24, 1)
        return lt, lc

    def tarjeta(self, cr, nota, x, y, cw, alpha, encoge, lt=None, lc=None, h=None):
        """Una tarjeta: cristal que se aclara con el raton, titulo, texto y papelera."""
        i = nota["id"]
        if lt is None and lc is None:
            lt, lc = self.textos(cr, nota, cw)
        if h is None:
            h = 24 + (lt.get_pixel_size()[1] if lt else 0) + (lc.get_pixel_size()[1] if lc else 0) + (6 if lt and lc else 0)
        hv, pv = self.val(("h", i)), self.val(("p", i))
        cr.save()
        if encoge:                                                      # al irse encoge un poco
            s = 1 - 0.05 * encoge
            cr.translate(x + cw / 2, y + h / 2)
            cr.scale(s, s)
            cr.translate(-(x + cw / 2), -(y + h / 2))
        cr.push_group()
        cr.set_source_rgba(1, 1, 1, 0.07 + 0.035 * hv)
        redondo(cr, x, y, cw, h, 12)
        cr.fill()
        if hv > 0.01:                                                   # filo de arena al pasar
            cr.set_source_rgba(*ARENA_GLOW, 0.16 * hv)
            cr.set_line_width(1)
            redondo(cr, x + 0.5, y + 0.5, cw - 1, h - 1, 12)
            cr.stroke()
        yy = y + 12
        if lt:
            yy += pinta_lay(cr, lt, x + 12, yy, CREMA)[1] + 6
        if lc:
            pinta_lay(cr, lc, x + 12, yy, ARENA_SEC if (nota["titulo"].strip() or nota["texto"].strip()) else DIM)
        if hv > 0.01 or pv > 0.01:                                      # papelera
            px, py = x + cw - 16, y + 16
            if pv > 0.01:                                               # pulsada: circulo gris
                cr.set_source_rgba(1, 1, 1, 0.16 * pv)
                cr.arc(px, py, 11 * (0.6 + 0.4 * pv), 0, 2 * math.pi)
                cr.fill()
            ht = self.val(("ht", i))
            base = [a + (b - a) * ht for a, b in zip(ARENA_SEC, CREMA)]
            col = [a + (b - a) * pv for a, b in zip(base, ACC)]
            icono(cr, 0xe4a6, px, py - 7, 12, col, "c", alpha=max(hv, pv))
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)
        cr.restore()

    def aviso(self, cr, W, H):
        """'Nota borrada | DESHACER': capsula de cristal con filo de arena; por la base
        se consume una linea de arena con el tiempo que queda. Toda ella deshace."""
        v = self.val("aviso", 0.0)
        if v <= 0.001:
            return
        aw, ah = 268, 40
        r = ah / 2
        x, y = (W - aw) / 2, H - PAD - ah + (1 - v) * 12
        cy = y + ah / 2
        cr.push_group()
        cr.set_source_rgba(0.13, 0.115, 0.10, 0.96)
        redondo(cr, x, y, aw, ah, r)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.05)
        redondo(cr, x, y, aw, ah, r)
        cr.fill()
        cr.set_source_rgba(*ARENA_GLOW, 0.22)
        cr.set_line_width(1)
        redondo(cr, x + 0.5, y + 0.5, aw - 1, ah - 1, r - 0.5)
        cr.stroke()
        icono(cr, 0xe4a6, x + 22, cy - 7.5, 13, ARENA_SEC, "c")
        texto_centrado(cr, "Nota borrada", x + 38, cy, 13, 500, CREMA)
        cr.set_source_rgba(*ARENA_GLOW, 0.25)
        cr.rectangle(x + aw - 112, cy - 10, 1, 20)
        cr.fill()
        texto_centrado(cr, "DESHACER", x + aw - 20, cy, 11, 800, ARENA, "r", espacio=1.8)
        f = self.val("cuenta", 0.0)                                   # tiempo que queda (1 -> 0)
        if f > 0.002:
            cr.save()
            redondo(cr, x, y, aw, ah, r)
            cr.clip()
            g = cairo.LinearGradient(x, 0, x + aw * f, 0)
            g.add_color_stop_rgba(0, *ARENA_GLOW, 0.15)
            g.add_color_stop_rgba(1, *ARENA_GLOW, 0.7)
            cr.set_source(g)
            cr.rectangle(x, y + ah - 2, aw * f, 2)
            cr.fill()
            cr.restore()
        cr.pop_group_to_source()
        cr.paint_with_alpha(v)
        if self.borrada is not None:
            self.zonas.insert(0, ("deshacer", x, y, aw, ah))

    def contenido_editor(self, cr, W, H):
        nota = self.bloc.get(self.actual) or {}
        icono(cr, 0xe058, PAD, PAD - 3, 18, ARENA)                      # <- volver
        texto(cr, "NOTAS", PAD + 26, PAD - 1, 13, 700, ARENA, espacio=4)
        pv = self.val(("p", "editor"))
        if pv > 0.01:
            cr.set_source_rgba(1, 1, 1, 0.16 * pv)
            cr.arc(W - PAD - 8, PAD + 6, 15 * (0.6 + 0.4 * pv), 0, 2 * math.pi)
            cr.fill()
        col = [a + (b - a) * pv for a, b in zip(ARENA_SEC, ACC)]
        icono(cr, 0xe4a6, W - PAD, PAD - 2, 16, col, "r")               # papelera
        self.zonas = [("volver", PAD - 6, PAD - 10, 110, 40), ("borrar", W - PAD - 30, PAD - 10, 40, 40)]
        if nota:
            ed = datetime.datetime.fromtimestamp(nota["editada"])
            cuando = ed.strftime("%H:%M") if ed.date() == datetime.date.today() else ed.strftime("%d/%m/%Y")
            texto(cr, f"EDITADA {cuando}", PAD, PAD + 20, 10, 700, ARENA_SEC, espacio=1.6)
        horizonte(cr, PAD, W - PAD, PAD + 44, 0.55)
        cr.set_source_rgba(1, 1, 1, 0.07)
        redondo(cr, PAD, self.TOP, W - 2 * PAD, H - PAD - self.TOP - 26, 14)
        cr.fill()
        horizonte(cr, PAD + 16, W - PAD - 16, self.TOP + 14 + 36, 0.3)
        if not self.cuerpo.get_buffer().get_char_count():
            texto(cr, "Escribe una nota…", PAD + 16, self.TOP + 14 + 44, 14, 400, ARENA_SEC, alpha=0.6)
        texto(cr, "ESC PARA VOLVER", W / 2, H - PAD - 14, 9, 700, DIM, "c", espacio=2)
        return False

    # --- modos
    def editar(self, i):
        nota = self.bloc.get(i)
        if nota is None:
            return
        self.cambiar_modo("editar", i)
        self._cargando = True
        self.titulo.set_text(nota["titulo"])
        self.cuerpo.get_buffer().set_text(nota["texto"])
        self._cargando = False
        self.fijo.set_opacity(0.0)
        self.fijo.show_all()
        self.refrescar()
        (self.cuerpo if nota["titulo"] else self.titulo).grab_focus()

    def a_lista(self):
        if self.modo != "editar":
            return
        self.guardar_ya()
        i = self.actual
        nota = self.bloc.get(i)
        vacia = nota is not None and not nota["titulo"].strip() and not nota["texto"].strip()
        if vacia:
            self.bloc.borrar(i)                                          # las vacias no se quedan
            self.bloc.guardar()
        self.fijo.hide()
        self.cambiar_modo("lista", None)
        self.refrescar()

    def cambio(self, *_):
        if getattr(self, "_cargando", False) or self.modo != "editar":
            return
        nota = self.bloc.get(self.actual)
        if nota is None:
            return
        b = self.cuerpo.get_buffer()
        vacio_antes = not nota["texto"]
        nota["titulo"] = self.titulo.get_text()
        nota["texto"] = b.get_text(b.get_start_iter(), b.get_end_iter(), True)
        nota["editada"] = time.time()
        if vacio_antes != (not nota["texto"]):
            self.repinta()                                               # el "Escribe una nota…"
        if self.guardar_id:
            GLib.source_remove(self.guardar_id)
        self.guardar_id = GLib.timeout_add(500, self.guardar_ya)

    def guardar_ya(self):
        if self.guardar_id:
            GLib.source_remove(self.guardar_id)
            self.guardar_id = None
        self.bloc.guardar()
        self.wd.redibuja()
        return False

    # --- eventos
    def clic_panel(self, x, y, e):
        if self.modo == "editar" and self.val("modo", 1.0) < 0.6:
            return                                                       # aun entrando
        if e is not None and e.time - getattr(self, "t_abre", -10 ** 9) < 60:
            return                                                       # el mismo clic que lo abrio (llega tambien aqui)
        if self.hor_clic(x, y, e):
            return
        if e is not None and e.button != 1:
            return                                                       # el clic central solo sirve para los enlaces
        for z, zx, zy, zw, zh in self.zonas:
            if zx <= x < zx + zw and zy <= y < zy + zh:
                if z == "nueva":
                    self.editar(self.bloc.nueva()["id"])
                elif z.startswith("borrar:"):
                    self.pulsar(z[7:])
                elif z == "deshacer":
                    self.deshacer()
                elif z == "volver":
                    self.a_lista()
                elif z == "borrar":
                    self.pulsar("editor")
                elif self.modo == "lista":
                    self.editar(z)
                return

    def pulsar(self, i):
        """Papelera: circulo gris y naranja un instante, y entonces se borra."""
        if self.val(("p", i)) > 0.01:
            return
        self.ir(("p", i), 1.0, self.T_PULSA, desde=0.0)

        def ya():
            self.fijar(("p", i), 0.0)
            if i == "editor":
                j = self.actual
                self.fijo.hide()
                self.cambiar_modo("lista", None)
                self.borrar(j)
            else:
                self.borrar(i)
            return False
        GLib.timeout_add(int(self.T_PULSA * 1000) + 90, ya)

    def borrar(self, i):
        notas = self.bloc.notas
        idx = next((k for k, n in enumerate(notas) if n["id"] == i), None)
        if idx is None:
            return
        nota = notas[idx]
        self.borrada = (nota, idx)
        if i in getattr(self, "geo", {}) and self.modo == "lista" and self.sp_viejo is None:
            x, y, h = self.geo[i]
            self.saliendo[i] = (nota, x, y, h)                           # se desvanece en su sitio
            self.ir(("a", i), 0.0, self.T_SALE, ease_in_out_sine, desde=1.0)
        self.vistas.discard(i)                                           # si se deshace, vuelve a entrar
        for c in ("h", "ht", "p", "x", "y"):
            self.va.pop((c, i), None)
        self.bloc.borrar(i)
        self.bloc.guardar()
        self.encima = self.sobre_papelera = None
        if self.deshacer_id:
            GLib.source_remove(self.deshacer_id)
        self.deshacer_id = GLib.timeout_add(int(self.T_DESHACER * 1000), self.caduca_deshacer)
        self.ir("aviso", 1.0, self.T_AVISO)
        self.ir("cuenta", 0.0, self.T_DESHACER, lambda t: t, desde=1.0)
        self.refrescar()

    def deshacer(self):
        if self.borrada is None:
            return
        nota, idx = self.borrada
        self.saliendo.pop(nota["id"], None)
        self.bloc.notas.insert(idx, nota)
        self.bloc.guardar()
        self.fin_deshacer()

    def caduca_deshacer(self):
        self.deshacer_id = None                  # este temporizador ya termina solo
        return self.fin_deshacer()

    def fin_deshacer(self):
        self.borrada = None
        if self.deshacer_id:
            GLib.source_remove(self.deshacer_id)
            self.deshacer_id = None
        self.fijar("cuenta", self.val("cuenta"))       # la linea se queda quieta mientras se va
        self.ir("aviso", 0.0, 0.2, ease_in_out_sine)
        self.refrescar()
        return False

    def on_motion(self, w, e):
        if self.modo != "lista" or self.estado != "abierto":
            return False
        _, ox, oy = self.get_window().get_origin()      # coordenadas de raiz: el evento puede venir de otra ventana
        x = (e.x_root - ox - self.M) / self.k
        y = (e.y_root - oy - self.M - self.dy()) / self.k
        sobre = next((z for z, zx, zy, zw, zh in self.zonas
                      if self.bloc.get(z) and zx <= x < zx + zw and zy <= y < zy + zh), None)
        papel = next((z[7:] for z, zx, zy, zw, zh in self.zonas
                      if z.startswith("borrar:") and zx <= x < zx + zw and zy <= y < zy + zh), None)
        if sobre != self.encima:
            if self.encima:
                self.ir(("h", self.encima), 0.0, self.T_HOVER)
            if sobre:
                self.ir(("h", sobre), 1.0, self.T_HOVER)
            self.encima = sobre
        if papel != self.sobre_papelera:
            if self.sobre_papelera:
                self.ir(("ht", self.sobre_papelera), 0.0, self.T_HOVER)
            if papel:
                self.ir(("ht", papel), 1.0, self.T_HOVER)
            self.sobre_papelera = papel
        return False

    def on_scroll(self, w, e):
        if self.modo != "lista" or self.estado != "abierto":
            return False
        ok, dx, dy = e.get_scroll_deltas()
        if not ok:
            dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(e.direction, 0)
        tope = max(0.0, getattr(self, "alto_lista", 0) - (self.LADO - self.TOP - PAD))
        nuevo = min(tope, max(0.0, self.scroll + dy * 40))
        if nuevo != self.scroll:
            self.scroll = nuevo
            self.repinta()
        return True

    def escape(self):
        if self.modo == "editar":
            self.a_lista()
        elif self.hor_sel is not None:
            self.hor_sel = None
            self.repinta()
        else:
            self.cerrar()

    def preparar_nueva(self):
        """Clic derecho en el widget: el panel se abre directamente en una nota nueva
        (modo editor ya puesto, sin fundido lista -> editor)."""
        self.modo, self.actual = "editar", self.bloc.nueva()["id"]
        self.fijar("modo", 1.0)
        self._cargando = True
        self.titulo.set_text("")
        self.cuerpo.get_buffer().set_text("")
        self._cargando = False
        self.sp = None
        self.preparar()

    def al_abrir(self):
        self.suave = True
        if self.modo == "editar" and not self.fijo.get_visible():   # abierto desde el clic derecho
            self.fijo.set_opacity(1.0)
            self.fijo.show_all()
            self.titulo.grab_focus()

    def al_cerrar(self):
        if self.modo == "editar":
            self.a_lista()
        self.scroll = 0.0
        self.encima = self.sobre_papelera = None
        self.hor_sel = None
        self.suave = False
        self.saliendo.clear()
        self.sp_viejo = None
        self.va.clear()
        if self.borrada is not None:
            self.fin_deshacer()
        self.va.clear()
        self.sp = None
        self.preparar(forzar=True)               # la foto del cierre, sin hover ni avisos


# ---------------- la noche: cara LUNA del widget Sol ----------------
# De dia el widget muestra el sol (sin luna en el cielo); de anochecer a amanecer,
# la cara LUNA: icono de fase arriba a la derecha, tiempo de luna que queda y la
# curva de la luna SOLO durante la noche. El punto solo se enciende si la luna se
# ve de verdad: de noche, sobre el horizonte y con algo de luz (no luna nueva).
FASES_LUNA = ["LUNA NUEVA", "CRECIENTE", "CUARTO CRECIENTE", "GIBOSA CRECIENTE",
              "LUNA LLENA", "GIBOSA MENGUANTE", "CUARTO MENGUANTE", "MENGUANTE"]
LUNA_H0 = -0.83                      # sale / se pone (refraccion + semidiametro)
LUNA_MIN_LUZ = 0.03                  # menos iluminada que esto: no se ve
CIELO_NOCHE = ((0.06, 0.05, 0.04, 0.63), (0.05, 0.04, 0.03, 0.56), (0.05, 0.04, 0.03, 0.50))   # grafito calido; -10 % (antes 0.70/0.62/0.55)
MESES_C = "ene feb mar abr may jun jul ago sep oct nov dic".split()


def fase_idx(fecha, m):
    """0 nueva .. 4 llena .. 7 menguante (8 iconos)."""
    e = luna_elongacion(fecha, m) % (2 * math.pi)
    return int(round(e / (math.pi / 4))) % 8


def fase_corta(idx, fr):
    """('Gibosa', 'creciente · 73 %') para los recuadros."""
    p = FASES_LUNA[idx].replace("LUNA ", "").split(" ", 1)
    return p[0].capitalize(), (p[1].lower() + " · " if len(p) > 1 else "") + f"{fr * 100:.0f} %"


def noche_de(ahora, orto=None):
    """(fecha, m): la noche en curso se nombra por el dia en que anochecio; m son
    minutos desde las 00:00 de esa fecha (de madrugada, > 1440). orto: el mismo
    amanecer con el que el widget cambia de cara (AEMET), para que coincidan."""
    hoy = ahora.date()
    m = ahora.hour * 60 + ahora.minute
    if orto is None:
        orto = sol_hora(hoy, -0.833)[0]
    if m < orto:
        return hoy - datetime.timedelta(days=1), m + 1440
    return hoy, m


_NOCHES = {}


def noche_datos(fecha):
    """Datos de la noche que empieza el dia 'fecha' (cacheados):
    anochecer, amanecer (min, > 1440), alt(t), cruces [(t, sale?)] de -12 h a +12 h,
    y la curva de la noche [(t, alt)] cada 5 min."""
    if fecha in _NOCHES:
        return _NOCHES[fecha]
    anoch = sol_hora(fecha, -0.833)[1]
    aman = 1440 + sol_hora(fecha + datetime.timedelta(days=1), -0.833)[0]
    def alt(t):
        return luna_altura(fecha + datetime.timedelta(days=int(t // 1440)), t % 1440)
    cruces = []
    a = alt(anoch - 720) - LUNA_H0
    for t in range(int(anoch) - 720 + 4, int(aman) + 720, 4):
        b = alt(t) - LUNA_H0
        if (a < 0) != (b < 0):
            cruces.append((t - 4 + 4 * a / (a - b), b >= 0))
        a = b
    curva = [(t, alt(t)) for t in range(int(anoch), int(aman) + 1, 5)]
    if len(_NOCHES) > 4:
        _NOCHES.clear()
    _NOCHES[fecha] = d = (anoch, aman, alt, cruces, curva)
    return d


def luna_esta_noche(fecha):
    """(sale, se_pone) que importan esta noche: la ultima salida antes de que acabe la
    noche y la puesta siguiente (cualquiera puede caer fuera de la noche)."""
    anoch, aman, _, cruces, _ = noche_datos(fecha)
    sales = [t for t, s in cruces if s and t < aman]
    sale = sales[-1] if sales else None
    pone = next((t for t, s in cruces if not s and sale is not None and t > sale), None)
    if sale is None or (pone is not None and pone < anoch):
        sale = next((t for t, s in cruces if s and anoch <= t < aman), None)
        pone = next((t for t, s in cruces if not s and sale is not None and t > sale), None)
    return sale, pone


def titular_luna(fecha, m):
    """(numero, rotulo) como titular_sol: luna que queda (hasta que se pone o, si se
    pone ya de dia, hasta el alba), cuanto falta para que salga, o sin luna."""
    anoch, aman, alt, cruces, _ = noche_datos(fecha)
    dia = fecha + datetime.timedelta(days=m // 1440)
    frac, _ = luna_fase(dia, m % 1440)
    if frac >= LUNA_MIN_LUZ:
        if alt(m) > LUNA_H0:
            pone = next((t for t, s in cruces if not s and t > m), None)
            if pone is not None and pone > aman:
                return hmm(aman - m), "DE LUNA HASTA EL ALBA"
            if pone is not None:
                return hmm(pone - m), "DE LUNA RESTANTE"
        else:
            sale = next((t for t, s in cruces if s and m < t < aman), None)
            if sale is not None:
                return hmm(sale - m), "PARA QUE SALGA"
    return hmm(aman - m), "SIN LUNA · AL ALBA"


def luna_de_noche(fecha):
    """Minutos de luna VISIBLE esta noche (de noche, sobre el horizonte, con luz)."""
    anoch, aman, alt, cruces, curva = noche_datos(fecha)
    frac, _ = luna_fase(fecha + datetime.timedelta(days=1), 0)
    if frac < LUNA_MIN_LUZ:
        return 0
    return 5 * sum(1 for _, e in curva[1:] if e > LUNA_H0)


def _icono_luna_camino(c, cx, cy, size, idx):
    """Contorno fino (peso de Phosphor Regular) + parte iluminada rellena separada
    por un hueco. Luna nueva = contorno discontinuo. idx: 0-7 (fase) o
    (fraccion iluminada, creciente?) para dibujar la forma exacta de cualquier dia."""
    if isinstance(idx, tuple):
        frac, crec = idx
    else:
        frac, crec = (1 - math.cos(idx * math.pi / 4)) / 2, idx < 4
    R = size * 0.40
    lw = size * 0.064
    c.set_line_width(lw)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.new_path()
    nueva = frac < LUNA_MIN_LUZ
    if nueva:
        n = 16
        c.set_dash([2 * math.pi * R / n * 0.45, 2 * math.pi * R / n * 0.55])
    c.arc(cx, cy, R, -math.pi / 2, 1.5 * math.pi)
    c.stroke()
    c.set_dash([])
    if nueva:
        return
    r = R - lw / 2 - size * 0.085
    c.new_path()
    if frac > 0.97:
        c.arc(cx, cy, r, 0, 2 * math.pi)
    else:
        lado = 1 if crec else -1
        k = 1 - 2 * frac
        for i in range(41):
            t = -math.pi / 2 + math.pi * i / 40
            (c.move_to if i == 0 else c.line_to)(cx + lado * r * math.cos(t), cy + r * math.sin(t))
        for i in range(41):
            t = math.pi / 2 - math.pi * i / 40
            c.line_to(cx + lado * k * r * math.cos(t), cy + r * math.sin(t))
        c.close_path()
    c.fill()


def icono_luna(cr, idx, x, y, size, align="l"):
    """Icono de fase con el acabado de icono_dune (degradado crema -> arena y
    resplandor arenoso cacheado). (x, y) = esquina superior izquierda."""
    if align == "r":
        x -= size
    elif align == "c":
        x -= size / 2
    cx, cy = x + size / 2, y + size * 0.54
    if Image is not None:
        m = cr.get_matrix()
        sc = math.hypot(m.xx, m.yx)
        dx, dy = cr.user_to_device(x, y)
        idk = (round(idx[0], 3), idx[1]) if isinstance(idx, tuple) else idx
        clave = ("luna", idk, size, round(sc, 3), round(dx, 1), round(dy, 1))
        if clave not in _BRILLOS:
            pad = int(size * sc * 0.5) + 6
            ix, iy = math.floor(dx) - pad, math.floor(dy) - pad
            pw = (int(size * sc) + 2 * pad + 3) & ~3
            ph = int(size * sc) + 2 * pad
            sf = cairo.ImageSurface(cairo.FORMAT_A8, pw, ph)
            c = cairo.Context(sf)
            c.translate(dx - ix, dy - iy)
            c.scale(sc, sc)
            _icono_luna_camino(c, size / 2, size * 0.54, size, idx)
            sf.flush()
            mk = Image.frombuffer("L", (pw, ph), bytes(sf.get_data()), "raw", "L", sf.get_stride(), 1)
            r = size * sc * 0.75
            g = Image.blend(mk.filter(ImageFilter.GaussianBlur(max(1.5, r * 0.05))),
                            mk.filter(ImageFilter.GaussianBlur(max(3, r * 0.22))), 0.5).point(lambda v: min(255, v * 2))
            buf = bytearray(g.tobytes())
            if len(_BRILLOS) > 64:
                _BRILLOS.clear()
            _BRILLOS[clave] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, pw, ph, pw), ix, iy, buf)
        surf, ix, iy, _ = _BRILLOS[clave]
        cr.save()
        cr.identity_matrix()
        cr.set_source_rgba(*ARENA_GLOW, 0.55)
        cr.mask_surface(surf, ix, iy)
        cr.restore()
    gr = cairo.LinearGradient(0, y + size * 0.1, 0, y + size * 0.9)
    gr.add_color_stop_rgb(0, 0.996, 0.980, 0.941)
    gr.add_color_stop_rgb(0.45, *CREMA)
    gr.add_color_stop_rgb(1, 0.945, 0.816, 0.651)
    cr.save()
    cr.set_source(gr)
    _icono_luna_camino(cr, cx, cy, size, idx)
    cr.restore()
    return size


# ---- cielo por fases: sigue la altura del sol (dia -> hora dorada -> crepusculos -> noche) ----
# (altura, (arriba, centro, horizonte)) en rgba; paradas del degradado en 0, 0.75 y 1.
# La ultima es CIELO_NOCHE: en noche cerrada el velo es exactamente el de siempre.
CIELO_TARDE = [
    (8, ((0, 0, 0, 0), (0, 0, 0, 0), (1.0, 0.45, 0.10, 0.0))),                         # dia
    (2, ((0.10, 0.05, 0.03, 0.10), (0.30, 0.10, 0.02, 0.10), (1.0, 0.48, 0.12, 0.38))),  # hora dorada
    (-3, ((0.08, 0.05, 0.07, 0.40), (0.22, 0.08, 0.05, 0.30), (1.0, 0.42, 0.12, 0.42))), # civil
    (-7, ((0.06, 0.05, 0.06, 0.52), (0.10, 0.06, 0.05, 0.45), (0.70, 0.26, 0.08, 0.36))),
    (-12, ((0.06, 0.05, 0.04, 0.61), (0.05, 0.04, 0.03, 0.54), (0.30, 0.11, 0.04, 0.47))), # nautico
    (-18, CIELO_NOCHE),                                                                  # noche
]
# al alba la banda del horizonte es mas rosada y el cielo algo mas frio
CIELO_ALBA = [(a, ((t[0] * 0.9, t[1], t[2] * 1.2 + 0.01, t[3]), m,
                   (min(1, h[0]), h[1] * 0.78, h[2] * 1.9 + 0.05, h[3])) if a > -18 else (t, m, h))
              for a, (t, m, h) in CIELO_TARDE]


def suave_grados(a, b, x):
    """0 con el sol en a grados, 1 en b (a > b), con curva suave."""
    t = min(1.0, max(0.0, (a - x) / (a - b)))
    return t * t * (3 - 2 * t)


def cielo_colores(alt, manana):
    K = CIELO_ALBA if manana else CIELO_TARDE
    if alt >= K[0][0]:
        return K[0][1]
    if alt <= K[-1][0]:
        return K[-1][1]
    for (a0, c0), (a1, c1) in zip(K, K[1:]):
        if a1 <= alt <= a0:
            f = suave_grados(a0, a1, alt)
            return tuple(tuple(x + (y - x) * f for x, y in zip(p, q)) for p, q in zip(c0, c1))


def relevo_caras(alt):
    """(opacidad del sol, opacidad de la luna): primero se apaga el sol (-3.5 a -6)
    y despues entra la luna (-6 a -8.5); nunca se ven los dos textos a la vez."""
    return 1 - suave_grados(-3.5, -6, alt), suave_grados(-6, -8.5, alt)


def cielo_sol(cr, W, H, z, alt, manana=False, ymax=0.78, seed=11):
    """Velo del cielo segun la altura del sol + estrellas que salen por orden de brillo
    (las brillantes a -2 grados, las tenues a -14). alt muy bajo = noche cerrada."""
    import random
    colores = cielo_colores(alt, manana)
    if colores[0][3] <= 0 and colores[1][3] <= 0 and colores[2][3] <= 0:
        return
    cr.save()
    redondo(cr, 0, 0, W, H, menulib.RADIUS / z)
    cr.clip()
    g = cairo.LinearGradient(0, 0, 0, H)
    for pos, c in zip((0, 0.75, 1), colores):
        g.add_color_stop_rgba(pos, *c)
    cr.set_source(g)
    cr.paint()
    rnd = random.Random(seed)
    n = int(55 * W * H / (245 * 245))
    for _ in range(n):
        x, y = rnd.uniform(6, W - 6), rnd.uniform(6, H * ymax)
        k = rnd.random()
        umbral = -2 - 12 * (1 - k)
        v = suave_grados(umbral + 1.5, umbral - 1.5, alt)          # 0..1: cuanto ha salido
        if v <= 0:
            continue
        cr.set_source_rgba(0.85, 0.92, 1.0, (0.18 + 0.5 * k * k) * v)
        cr.arc(x, y, 0.35 + 0.75 * k ** 3, 0, 2 * math.pi)
        cr.fill()
        if k > 0.93:                                 # las mas brillantes: destellito en cruz
            for dx, dy in ((1, 0), (0, 1)):
                gl = cairo.LinearGradient(x - dx * 4, y - dy * 4, x + dx * 4, y + dy * 4)
                gl.add_color_stop_rgba(0, 0.85, 0.92, 1, 0)
                gl.add_color_stop_rgba(0.5, 0.85, 0.92, 1, 0.45 * v)
                gl.add_color_stop_rgba(1, 0.85, 0.92, 1, 0)
                cr.set_source(gl)
                cr.set_line_width(0.5)
                cr.move_to(x - dx * 4, y - dy * 4)
                cr.line_to(x + dx * 4, y + dy * 4)
                cr.stroke()
    cr.restore()


def cielo_noche(cr, W, H, z, ymax=0.78, seed=11):
    """Velo grafito calido sobre el cristal + estrellas fijas (noche cerrada)."""
    cielo_sol(cr, W, H, z, -90, False, ymax, seed)


def curva_noche(cr, fecha, m, x0, x1, yh, arriba, abajo, lw=1.8, rs=0.85):
    """Gemela de curva_sol, solo de anochecer a amanecer y en frio: arco cian con
    velo, punteado bajo el horizonte, puntos de salida/puesta y la luna ahora.
    Si la luna ya estaba arriba al anochecer (o sigue al amanecer) el borde se funde.
    Devuelve X(t)."""
    anoch, aman, alt, cruces, curva = noche_datos(fecha)
    dia = fecha + datetime.timedelta(days=m // 1440)
    frac, _ = luna_fase(dia, m % 1440)
    visible = frac >= LUNA_MIN_LUZ and max(e for _, e in curva) > LUNA_H0
    es = [e for _, e in curva]
    emax = max(8.0, max(es))
    emin = max(8.0, -min(es))
    X = lambda t: x0 + (x1 - x0) * (t - anoch) / (aman - anoch)
    Y = lambda e: yh - (e / emax * arriba if e >= 0 else e / emin * abajo)
    pts = [(X(t), Y(e)) for t, e in curva]

    def camino():
        cr.move_to(*pts[0])
        for q in pts[1:]:
            cr.line_to(*q)
    if visible:
        ya, sigue = es[0] > 0, es[-1] > 0
        cr.push_group()
        cr.save()
        cr.rectangle(x0, yh - arriba - 12, x1 - x0, arriba + 12)
        cr.clip()
        camino()
        cr.line_to(x1, yh)
        cr.line_to(x0, yh)
        cr.close_path()
        gr = cairo.LinearGradient(0, yh - arriba, 0, yh)
        gr.add_color_stop_rgba(0, *OJOS_CIAN, 0.20)
        gr.add_color_stop_rgba(1, *OJOS_CIAN, 0.0)
        cr.set_source(gr)
        cr.fill()
        camino()
        cr.set_source_rgba(0.80, 0.96, 0.95, 0.85)
        cr.set_line_width(lw)
        cr.stroke()
        cr.restore()
        grupo = cr.pop_group()
        f = 30 / (x1 - x0)
        mk = cairo.LinearGradient(x0, 0, x1, 0)
        mk.add_color_stop_rgba(0, 0, 0, 0, 0 if ya else 1)
        mk.add_color_stop_rgba(f, 0, 0, 0, 1)
        mk.add_color_stop_rgba(1 - f, 0, 0, 0, 1)
        mk.add_color_stop_rgba(1, 0, 0, 0, 0 if sigue else 1)
        cr.set_source(grupo)
        cr.mask(mk)
        cr.save()
        cr.rectangle(x0 - 2, yh + 1, x1 - x0 + 4, abajo + 6)
        cr.clip()
        camino()
        cr.set_source_rgba(*OJOS_CIAN, 0.30)
        cr.set_line_width(lw * 0.67)
        cr.set_dash([2, 5])
        cr.stroke()
        cr.restore()
    horizonte(cr, x0 - 10, x1 + 10, yh, 0.7)
    if visible:
        for t, _ in cruces:
            if anoch <= t <= aman:
                cr.set_source_rgba(0.85, 0.97, 0.96, 0.9)
                cr.arc(X(t), yh + 0.5, 2.4 * rs, 0, 2 * math.pi)
                cr.fill()
        e = alt(m)
        if e >= LUNA_H0:
            sx, sy = X(m), Y(max(e, 0))
            r = 18 * rs
            h = cairo.RadialGradient(sx, sy, 0, sx, sy, r)
            h.add_color_stop_rgba(0, 0.85, 0.97, 1, 0.55)
            h.add_color_stop_rgba(0.35, *OJOS_CIAN, 0.18)
            h.add_color_stop_rgba(1, *OJOS_CIAN, 0)
            cr.set_source(h)
            cr.arc(sx, sy, r, 0, 2 * math.pi)
            cr.fill()
            cr.set_source_rgba(0.95, 0.99, 1, 1)
            cr.arc(sx, sy, 3.4 * rs, 0, 2 * math.pi)
            cr.fill()
        else:                                        # bajo el horizonte: apagada
            cr.set_source_rgba(*CREMA, 0.75)
            cr.arc(X(m), Y(e), 2.6 * rs, 0, 2 * math.pi)
            cr.fill()
    else:
        texto(cr, "NO SALE ESTA NOCHE", (x0 + x1) / 2, yh - arriba / 2 - 6, 9 * rs / 0.85, 700,
              ARENA_SEC, "c", espacio=1.6)
        cr.set_source_rgba(*CREMA, 0.75)
        cr.arc(X(m), yh + 0.5, 2.4 * rs, 0, 2 * math.pi)
        cr.fill()
    return X


def flecha(cr, x, y, arriba, color, alpha=1.0):
    """Flechita fina de salida/puesta (8 px), del peso de los iconos."""
    cr.save()
    cr.set_source_rgba(*color, alpha)
    cr.set_line_width(1.1)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    y0, y1 = (y + 8, y + 1) if arriba else (y + 1, y + 8)
    cr.move_to(x + 3.5, y0)
    cr.line_to(x + 3.5, y1)
    cr.stroke()
    d = 3 if arriba else -3
    cr.move_to(x + 0.5, y1 + d)
    cr.line_to(x + 3.5, y1)
    cr.line_to(x + 6.5, y1 + d)
    cr.stroke()
    cr.restore()


def cuando_txt(dt, hoy):
    d = (dt.date() - hoy).days
    return ("hoy " + dt.strftime("%H:%M") if d == 0 else
            "mañana " + dt.strftime("%H:%M") if d == 1 else f"en {d} días")


def recuadros(cr, tiles, y0, W):
    """Fila(s) de recuadros como los del tiempo: (rotulo, valor, sub, color)."""
    th, gap = 54, 8
    tw = (W - 2 * PAD - 3 * gap) / 4
    for n, (lab, val, sub, col) in enumerate(tiles):
        x = PAD + (n % 4) * (tw + gap)
        y = y0 + (n // 4) * (th + gap)
        cr.set_source_rgba(1, 1, 1, 0.07)
        redondo(cr, x, y, tw, th, 12)
        cr.fill()
        texto(cr, lab, x + 10, y + 7, 9, 700, col, espacio=1.6, ancho=tw - 14)
        texto(cr, val, x + 10, y + 19, 15, 600, CREMA, ancho=tw - 16)
        if sub:
            texto(cr, sub, x + 10, y + 37, 10, 500, ARENA_SEC, ancho=tw - 16)


# ---------------- panel de noche: sistema solar 3D, reloj de la noche, semana lunar ----------------
NARANJA_SUAVE = (1.0, 0.60, 0.22)
DIAS_LARGOS = ["LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO"]
# elementos keplerianos aproximados (J2000, Standish): a, e, I, L, varpi, Omega, dL/siglo
PLANETAS_EL = {
    "MERCURIO": (0.38709927, 0.20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593, 149472.67411175),
    "VENUS":    (0.72333566, 0.00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255, 58517.81538729),
    "TIERRA":   (1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0, 35999.37244981),
    "MARTE":    (1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891, 19140.30268499),
    "JUPITER":  (5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909, 3034.74612775),
    "SATURNO":  (9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448, 1222.49362201),
    "URANO":    (19.18916464, 0.04725744, 0.77263783, 313.23810451, 170.95427630, 74.01692503, 428.48202785),
    "NEPTUNO":  (30.06992276, 0.00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574, 218.45945325),
    "PLUTON":   (39.48211675, 0.24882730, 17.14001206, 238.92903833, 224.06891629, 110.30393684, 145.20780515),
}
PLANETAS_DIB = [("MERCURIO", (0.70, 0.66, 0.62), 1.5), ("VENUS", (0.99, 0.93, 0.80), 2.2), ("TIERRA", (0.36, 0.965, 0.933), 2.4),
                ("MARTE", (0.90, 0.45, 0.30), 1.9), ("JUPITER", (0.93, 0.80, 0.62), 3.4), ("SATURNO", (0.96, 0.87, 0.62), 2.8),
                ("URANO", (0.62, 0.86, 0.88), 2.3), ("NEPTUNO", (0.45, 0.62, 0.95), 2.2), ("PLUTON", (0.80, 0.72, 0.64), 1.2)]
_ORDEN_PL = {n: i for i, (n, _, _) in enumerate(PLANETAS_DIB)}


def helio_planeta(n, T, L_fija=None):
    """Posicion heliocentrica ecliptica (x, y, z) en UA, T en siglos desde J2000.
    Con L_fija (grados) da un punto de su orbita (para dibujarla)."""
    a, e, I, L, w, O, dL = PLANETAS_EL[n]
    L = L_fija if L_fija is not None else L + dL * T
    M = math.radians((L - w) % 360)
    E = M
    for _ in range(8):
        E = E - (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
    xp, yp = a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
    om, O_, I_ = math.radians(w - O), math.radians(O), math.radians(I)
    co, so, cO, sO, cI, sI = math.cos(om), math.sin(om), math.cos(O_), math.sin(O_), math.cos(I_), math.sin(I_)
    x = (co * cO - so * sO * cI) * xp + (-so * cO - co * sO * cI) * yp
    y = (co * sO + so * cO * cI) * xp + (-so * sO + co * cO * cI) * yp
    z = (so * sI) * xp + (co * sI) * yp
    return x, y, z


def _punto_luz(cr, x, y, r, col, glow=True):
    if glow:
        for k, a in ((3.2, 0.10), (2.0, 0.22)):
            cr.arc(x, y, r * k, 0, 2 * math.pi)
            cr.set_source_rgba(*col, a)
            cr.fill()
    cr.arc(x, y, r, 0, 2 * math.pi)
    cr.set_source_rgb(*col)
    cr.fill()


def _raya(cr, x0, y0, x1, y1):
    cr.move_to(x0, y0)
    cr.line_to(x1, y1)
    cr.set_source_rgba(1, 1, 1, 0.08)
    cr.set_line_width(0.6)
    cr.stroke()


def sistema_solar_3d(cr, cx, cy, R, ahora_utc, elong_luna, elev=27, F=3.2, kp=1.8, ket=1.2, sol=1.8):
    """El sistema solar en perspectiva con las posiciones reales de hoy y las inclinaciones
    reales de cada orbita (distancias en esquema: orbitas igual de separadas).
    Orden de pintado: orbitas y planetas de detras, el sol, lo de delante."""
    T = (ahora_utc - datetime.datetime(2000, 1, 1, 12)).total_seconds() / 86400 / 36525
    se, ce = math.sin(math.radians(elev)), math.cos(math.radians(elev))
    def radio(n):
        return 0.20 + 0.80 * (_ORDEN_PL[n] / 8) ** 0.85
    def proy(n, p):
        x, y, z = p
        d = math.sqrt(x * x + y * y + z * z) or 1
        r = radio(n)
        x, y, z = x / d * r, y / d * r, z / d * r
        Yv, D = y * se + z * ce, y * ce - z * se            # D > 0: lejos
        k = F / (F + D)
        return cx + x * R * k, cy - Yv * R * k, D, k
    # disco de la ecliptica, brillo muy suave
    cr.save()
    cr.translate(cx, cy)
    cr.scale(1, se)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, R * 1.05)
    g.add_color_stop_rgba(0, *NARANJA_SUAVE, 0.10)
    g.add_color_stop_rgba(0.5, *NARANJA_SUAVE, 0.035)
    g.add_color_stop_rgba(1, *NARANJA_SUAVE, 0)
    cr.arc(0, 0, R * 1.05, 0, 2 * math.pi)
    cr.set_source(g)
    cr.fill()
    cr.restore()
    orbitas = [(n, [proy(n, helio_planeta(n, T, L)) for L in range(0, 361, 3)]) for n, _, _ in PLANETAS_DIB]
    def trazo(n, pts, detras):
        for i in range(len(pts) - 1):
            (x0, y0, d0, _), (x1, y1, d1, _) = pts[i], pts[i + 1]
            if (d0 > 0) != detras:
                continue
            luz = 0.45 + 0.55 * (1 - (d0 + 1.0) / 2.0)
            if n == "TIERRA":                                  # la de la tierra: naranja suave y brillante
                for w_, a_ in ((5, 0.06), (2.6, 0.14), (0.9, 0.75)):
                    cr.move_to(x0, y0)
                    cr.line_to(x1, y1)
                    cr.set_source_rgba(*NARANJA_SUAVE, a_ * luz)
                    cr.set_line_width(w_)
                    cr.stroke()
            else:
                if n == "PLUTON" and i % 2:
                    continue
                cr.move_to(x0, y0)
                cr.line_to(x1, y1)
                cr.set_source_rgba(*ARENA_SEC, 0.30 * luz)
                cr.set_line_width(0.6)
                cr.stroke()
    pls = []
    for n, col, sz in PLANETAS_DIB:
        x, y, D, k = proy(n, helio_planeta(n, T))
        pls.append((D, n, col, sz, x, y, k))
    etiquetas = []
    def esfera(n, col, sz, x, y, k):
        r = sz * k * 1.15 * kp
        dx, dy = cx - x, cy - y
        dd = math.hypot(dx, dy) or 1
        hx_, hy_ = x + dx / dd * r * 0.45, y + dy / dd * r * 0.45     # luz del sol
        for kk, a in ((3.0, 0.07), (1.9, 0.16)):
            cr.arc(x, y, r * kk, 0, 2 * math.pi)
            cr.set_source_rgba(*col, a * (0.6 + 0.4 * k))
            cr.fill()
        g = cairo.RadialGradient(hx_, hy_, r * 0.1, x, y, r * 1.05)
        g.add_color_stop_rgb(0, *(min(1, c * 1.15 + 0.1) for c in col))
        g.add_color_stop_rgb(0.6, *col)
        g.add_color_stop_rgb(1, *(c * 0.25 for c in col))
        if n == "SATURNO":
            cr.save(); cr.translate(x, y); cr.scale(1, 0.38); cr.arc(0, 0, r * 2.3, math.pi, 2 * math.pi); cr.restore()
            cr.set_source_rgba(*col, 0.55); cr.set_line_width(1.0); cr.stroke()
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_source(g)
        cr.fill()
        if n == "SATURNO":
            cr.save(); cr.translate(x, y); cr.scale(1, 0.38); cr.arc(0, 0, r * 2.3, 0, math.pi); cr.restore()
            cr.set_source_rgba(*col, 0.75); cr.set_line_width(1.0); cr.stroke()
        if n == "TIERRA":                                      # y su luna
            ex, ey, _ = helio_planeta("TIERRA", T)
            ml = math.atan2(ey, ex) + math.pi + elong_luna
            cr.arc(x + 6 * k * math.cos(ml), y - 6 * k * math.sin(ml) * se, 1.1 * k, 0, 2 * math.pi)
            cr.set_source_rgb(*CREMA)
            cr.fill()
        etiquetas.append((n, x, y, r, min(1, 0.55 + 0.45 * k / 1.3)))
    for n, pts in orbitas:
        trazo(n, pts, True)
    for D, n, col, sz, x, y, k in sorted(pls, reverse=True):
        if D > 0:
            esfera(n, col, sz, x, y, k)
    for kk, a in ((16, 0.05), (10, 0.12), (6.5, 0.28)):
        cr.arc(cx, cy, kk * sol, 0, 2 * math.pi)
        cr.set_source_rgba(*NARANJA_SUAVE, a)
        cr.fill()
    g = cairo.RadialGradient(cx - 1.5 * sol, cy - 1.5 * sol, 0.5, cx, cy, 5 * sol)
    g.add_color_stop_rgb(0, 1, 0.95, 0.80)
    g.add_color_stop_rgb(1, 1, 0.62, 0.25)
    cr.arc(cx, cy, 5 * sol, 0, 2 * math.pi)
    cr.set_source(g)
    cr.fill()
    for n, pts in orbitas:
        trazo(n, pts, False)
    for D, n, col, sz, x, y, k in sorted(pls, reverse=True):
        if D <= 0:
            esfera(n, col, sz, x, y, k)
    # nombres donde no pisen nada (abajo, arriba, a un lado)
    ocup = [(x - r, y - r, x + r, y + r) for _, x, y, r, _ in etiquetas]
    for n, x, y, r, alfa in etiquetas:
        t = "TU" if n == "TIERRA" else n
        w, h = len(t) * 4.6 * ket + 2, 7 * ket
        for lx, ly, al in ((x, y + r + 3, "c"), (x, y - r - 10, "c"), (x + r + 3, y - 3.5, "l"), (x - r - 3, y - 3.5, "r")):
            bx = lx - w / 2 if al == "c" else (lx if al == "l" else lx - w)
            caja = (bx, ly, bx + w, ly + h)
            if not any(caja[0] < o[2] and o[0] < caja[2] and caja[1] < o[3] and o[1] < caja[3] for o in ocup):
                ocup.append(caja)
                texto(cr, t, lx, ly, 5.8 * ket, 700, LUNA_CIAN if n == "TIERRA" else ARENA_SEC, al, espacio=0.8, alpha=alfa)
                break


def reloj_noche(cr, fecha, m, cx, cy, R, ancho, anoch, aman):
    """Las 24 h en una esfera (00:00 arriba): el anillo toma el color del cielo segun el
    sol, por fuera un arco crema cuando la luna esta arriba, la aguja cian es ahora."""
    def ang(t):
        return (t % 1440) / 1440 * 2 * math.pi - math.pi / 2
    for t in range(0, 1440, 5):
        h = sol_altura(fecha, t)
        if h > 6:      col, a = (0.98, 0.86, 0.62), 0.55
        elif h > -1:   col, a = (0.99, 0.62, 0.25), 0.70
        elif h > -6:   col, a = (0.85, 0.36, 0.18), 0.55
        elif h > -12:  col, a = (0.35, 0.22, 0.35), 0.55
        elif h > -18:  col, a = (0.16, 0.13, 0.25), 0.65
        else:          col, a = (0.03, 0.03, 0.07), 0.95
        a0, a1 = ang(t) - 0.002, ang(t + 5) + 0.002
        cr.new_path()
        cr.arc(cx, cy, R, a0, a1)
        cr.arc_negative(cx, cy, R - ancho, a1, a0)
        cr.close_path()
        cr.set_source_rgba(*col, a)
        cr.fill()
    for t in range(0, 1440, 5):
        if luna_altura(fecha, t) > LUNA_H0 and luna_fase(fecha, t)[0] >= LUNA_MIN_LUZ:
            cr.new_path()
            cr.arc(cx, cy, R + 5, ang(t), ang(t + 5))
            cr.set_source_rgba(*CREMA, 0.75)
            cr.set_line_width(2)
            cr.stroke()
    for hh in range(0, 24, 6):
        a = ang(hh * 60)
        texto(cr, f"{hh:02d}", cx + (R - ancho - 10) * math.cos(a), cy + (R - ancho - 10) * math.sin(a) - 4,
              6.5, 700, ARENA_SEC, "c", espacio=0.8)
    a = ang(m)
    cr.move_to(cx + (R - ancho - 2) * math.cos(a), cy + (R - ancho - 2) * math.sin(a))
    cr.line_to(cx + (R + 3) * math.cos(a), cy + (R + 3) * math.sin(a))
    cr.set_source_rgb(*LUNA_CIAN)
    cr.set_line_width(1.3)
    cr.stroke()
    _punto_luz(cr, cx + (R - ancho / 2) * math.cos(a), cy + (R - ancho / 2) * math.sin(a), 2.4, LUNA_CIAN)
    num = hmm(max(0, aman - m))
    hn = min(20, 20 * 2 * (R - ancho - 20) / dunedig.ancho(num, 20, 0.30))   # dentro del anillo, sin pisar 18/06
    numero_dune(cr, num, cx, cy - 4 - hn, hn, "c")
    texto(cr, "DE NOCHE", cx, cy + 8, 7.5, 700, CREMA, "c", espacio=1.6)
    for x, nom, t in ((cx - 36, "ANOCHECE", anoch), (cx + 36, "AMANECE", aman)):
        texto(cr, nom, x, cy + R + 8, 6.5, 700, ARENA_SEC, "c", espacio=1.1)
        numero_dune(cr, hm(t % 1440), x, cy + R + 19, 11, "c", esp=0.26)


def semana_luna(cr, hoy, x0, x1, y0, fila, d_llena):
    """Lunes a domingo: icono con la forma exacta, dia, barrita de luz y % que se ve.
    Hoy en dorado anaranjado."""
    texto(cr, "LUNA ESTA SEMANA", x0, y0, 7.5, 800, ARENA_SEC, espacio=1.8)
    n = round(d_llena)
    texto(cr, "LLENA HOY" if n == 0 else f"LLENA EN {n} D", x1, y0, 7.5, 700, ARENA_SEC, "r", espacio=1.1)
    lunes = hoy - datetime.timedelta(days=hoy.weekday())
    sz = fila - 3
    for i in range(7):
        d = lunes + datetime.timedelta(days=i)
        es_hoy = d == hoy
        yc = y0 + 16 + i * fila
        fr, cre = luna_fase(d, 1320)
        if es_hoy:
            g = cairo.LinearGradient(x0, 0, x1, 0)
            g.add_color_stop_rgba(0, 1.0, 0.6, 0.2, 0.0)
            g.add_color_stop_rgba(0.2, 1.0, 0.6, 0.2, 0.16)
            g.add_color_stop_rgba(1, 1.0, 0.6, 0.2, 0.0)
            cr.rectangle(x0, yc - 1, x1 - x0, fila - 1)
            cr.set_source(g)
            cr.fill()
            ccx, ccy = x0 + 10, yc + sz * 0.54
            g = cairo.RadialGradient(ccx, ccy, 1, ccx, ccy, sz * 1.1)
            g.add_color_stop_rgba(0, 1.0, 0.72, 0.30, 0.55)
            g.add_color_stop_rgba(1, 1.0, 0.45, 0.1, 0)
            cr.arc(ccx, ccy, sz * 1.1, 0, 2 * math.pi)
            cr.set_source(g)
            cr.fill()
            cr.save()
            cr.set_source_rgb(1.0, 0.80, 0.45)
            _icono_luna_camino(cr, x0 + 10, yc + sz * 0.54, sz, (fr, cre))
            cr.restore()
        else:
            icono_luna(cr, (fr, cre), x0 + 10, yc, sz, "c")
        col = NARANJA_SUAVE if es_hoy else ARENA_SEC
        texto(cr, DIAS_LARGOS[d.weekday()][:3], x0 + 28, yc + 3, 7.5, 800, col, espacio=1.2)
        texto(cr, str(d.day), x0 + 62, yc + 3, 7.5, 700, col, espacio=0.6)
        bx0, bx1 = x0 + 86, x1 - 34
        cr.rectangle(bx0, yc + 7, bx1 - bx0, 1.5)
        cr.set_source_rgba(1, 1, 1, 0.07)
        cr.fill()
        cr.rectangle(bx0, yc + 7, (bx1 - bx0) * fr, 1.5)
        cr.set_source_rgba(*(NARANJA_SUAVE if es_hoy else ARENA), 0.8 if es_hoy else 0.5)
        cr.fill()
        texto(cr, f"{round(fr * 100)} %", x1, yc + 3, 7.5, 700, NARANJA_SUAVE if es_hoy else CREMA, "r", espacio=0.8)



class SolDesplegable(Desplegable):
    """Desplegable del widget Sol: el dia solar (o, de noche, la noche lunar) en un cuadrado."""
    LADO = 490

    def __init__(self, w, lado_px):
        super().__init__(w, lado_px, lado_px, self.LADO, self.LADO, "Sol")

    def clave(self):
        ahora = datetime.datetime.now()
        tramo = ahora.second // 20 if self.wd.en_crepusculo() else 0
        return ahora.strftime("%Y-%m-%dT%H:%M") + f"{tramo}" + self.wd.mostrada + self.wd.vista()

    def contenido(self, cr):
        auto = self.wd.vista() == "auto"
        if auto:                                         # el cielo sigue al sol, como el widget
            alt, manana = self.wd.altura_sol()
            cielo_sol(cr, self.LADO, self.LADO, self.k, alt, manana, ymax=0.60, seed=21)
        if self.wd.mostrada == "luna":
            return self.contenido_noche(cr, cielo=not auto)
        return self.contenido_dia(cr)

    def contenido_dia(self, cr):
        """Todo el dia solar, estetica cartel de Dune. La luna no se dibuja en el cielo
        de dia: solo un avance de esta noche en la segunda fila de recuadros."""
        W = H = self.LADO
        wd = self.wd
        hoy = datetime.date.today()
        ahora = datetime.datetime.now()
        mnow = ahora.hour * 60 + ahora.minute
        orto, ocaso = wd.orto_ocaso(hoy)
        alba, anochece = sol_hora(hoy, -6) or (None, None)
        dorada = sol_hora(hoy, 6)
        mediodia = sol_mediodia(hoy)
        ayer = sol_hora(hoy - datetime.timedelta(days=1), wd.HORIZONTE)
        hoy_c = sol_hora(hoy, wd.HORIZONTE)
        alt = sol_altura(hoy, mnow)
        dia = orto <= mnow < ocaso
        # --- cabecera, mismo orden que el widget (el paso al abrir es continuo)
        texto(cr, "SOL", PAD, PAD - 1, 13, 700, ARENA, espacio=4)
        num, rot = titular_sol(wd, hoy, mnow, orto, ocaso)
        icono_dune(cr, 0xe472 if dia else 0xe330, W - PAD, PAD - 8, 50, "r")
        w1, _ = texto(cr, rot, W - PAD, PAD + 52, 12, 700, CREMA, "r", ancho=W * 0.55, espacio=1.8)
        donde = f"SOL A {abs(alt):.0f}°  " + ("SOBRE EL HORIZONTE" if alt >= 0 else "BAJO EL HORIZONTE")
        w2, _ = texto(cr, donde, W - PAD, PAD + 72, 11, 600, ARENA_SEC, "r", ancho=W * 0.6, espacio=1.4)
        texto(cr, CIUDAD[0].upper(), W - PAD, PAD + 92, 11, 600, ARENA_SEC, "r", espacio=2)
        libre = W - 2 * PAD - max(w1, w2) - 18
        hn = min(62, 62 * libre / dunedig.ancho(num, 62, 0.30))
        numero_dune(cr, num, PAD, PAD + 30 + 62 - hn, hn)
        # --- curva grande del dia (sin la linea de la luna: gana altura)
        x0, x1 = PAD + 6, W - PAD - 6
        yh, arriba, abajo = 296, 152, 26
        X, emax = curva_sol(cr, hoy, mnow, orto, ocaso, x0, x1, yh, arriba, abajo, paso=6, lw=2, rs=1.25)
        for m in (orto, ocaso):
            texto(cr, hm(m), X(m), yh + abajo + 6, 11, 700, ARENA_SEC, "c", espacio=1)
        for m, lab in ((0, "00"), (720, "12"), (1440, "24")):
            texto(cr, lab, X(m), yh + abajo + 6, 10, 700, DIM, "c" if 0 < m < 1440 else ("l" if m == 0 else "r"),
                  espacio=1)
        # --- recuadros: el dia y, en cian, un avance de esta noche
        dif = (hoy_c[1] - hoy_c[0]) - (ayer[1] - ayer[0]) if ayer else 0
        sale, pone = luna_esta_noche(hoy)
        fr, _ = luna_fase(hoy, 22 * 60)
        idx = fase_idx(hoy, 22 * 60)
        ev, dt = min(luna_proximas(ahora), key=lambda e: e[1])
        tiles = [
            ("AMANECER", hm(orto), f"alba {hm(alba)}" if alba is not None else None, ARENA_SEC),
            ("ATARDECER", hm(ocaso), f"anochece {hm(anochece)}" if anochece is not None else None, ARENA_SEC),
            ("LUZ", duracion(ocaso - orto), ("+" if dif >= 0 else "−") + f"{abs(dif):.0f} min vs ayer", ARENA_SEC),
            ("HORA DORADA", hm(dorada[1]) if dorada else "—", f"hasta {hm(ocaso)}" if dorada else None, ARENA),
            ("ESTA NOCHE", *fase_corta(idx, fr), OJOS_CIAN),
            ("SALE LA LUNA", hm(sale) if sale is not None else "—",
             ("se pone " + hm(pone) + (" +1" if pone >= 1440 else "")) if pone is not None else None, OJOS_CIAN),
            ("LUNA " + ev, f"{dt.day} {MESES_C[dt.month - 1]}", cuando_txt(dt, hoy), OJOS_CIAN),
            ("MEDIODÍA", hm(mediodia), f"altura {sol_altura(hoy, mediodia):.0f}°", ARENA_SEC),
        ]
        recuadros(cr, tiles, yh + abajo + 26, W)
        return False

    def contenido_noche(self, cr, cielo=True):
        """La noche: arriba el sistema solar de hoy en 3D; abajo el reloj de la noche
        y la luna de la semana (copia del antiguo en widgets.py.bak-panelnoche-*)."""
        W = H = self.LADO
        fecha, m = noche_de(datetime.datetime.now(), self.wd.orto_ocaso(datetime.date.today())[0])
        if self.wd.cara_auto() == "sol":                 # luna de dia (vistazo o girada): la noche que viene
            fecha, m = datetime.date.today(), int(sol_hora(datetime.date.today(), -0.833)[1])
        if cielo:
            cielo_noche(cr, W, H, self.k, ymax=0.30, seed=21)
        dia = fecha + datetime.timedelta(days=m // 1440)
        anoch, aman, *_ = noche_datos(fecha)
        e = luna_elongacion(dia, m % 1440)
        d_llena = ((math.pi - e) % (2 * math.pi)) / (2 * math.pi) * LUNA_SINODICO
        if d_llena > LUNA_SINODICO - 0.5:
            d_llena = 0
        texto(cr, "LA NOCHE", PAD, PAD - 1, 12, 700, ARENA, espacio=3.5)
        texto(cr, f"{DIAS_LARGOS[dia.weekday()][:3]} {dia.day} {MESES_CORTOS[dia.month - 1]}", W - PAD, PAD - 1, 12,
              700, ARENA_SEC, "r", espacio=3.5)
        utc = (datetime.datetime(dia.year, dia.month, dia.day) +
               datetime.timedelta(minutes=m % 1440 - _utc_offset_min(dia)))
        sistema_solar_3d(cr, W / 2, 166, 190, utc, e)
        _raya(cr, PAD, 312, W - PAD, 312)
        reloj_noche(cr, fecha, m, 92, 378, 58, 10, anoch, aman)
        _raya(cr, 178, 322, 178, H - PAD)
        semana_luna(cr, dia, 192, W - PAD, 322, 20, d_llena)
        return False


# ---------------- el sol del dia / la luna de noche ----------------
class Sol(Widget):
    """De dia, el sol; de anochecer a amanecer, la luna (cambio con fundido).
    La rueda del raton encima ensena la otra cara un momento (vuelve sola).
    Tres clics derechos dan la vuelta a la cara hasta el proximo alba/anochecer."""
    HORIZONTE = -0.833
    T_FUNDIDO = 0.6                  # s
    T_VISTAZO = 10                   # s que se queda la otra cara tras la rueda

    def __init__(self, x, y, ancho=SMALL, alto=SMALL, z=Z, aemet=None):
        super().__init__(ancho, alto, x, y, z)
        self.aemet = aemet               # -> datos de leer_aemet() (orto/ocaso oficiales)
        self.panel = None                # SolDesplegable (lo crea Escritorio)
        self.vistazo = False             # True: ensenando la otra cara por la rueda
        self.vistazo_id = None
        self.ultima_rueda = 0.0
        self.girada = None               # cara_auto() cuando se giro con 3 clics derechos
        self.clics_der = []              # instantes de los ultimos clics derechos
        self.mostrada = self.cara_auto()
        self.vista_actual = self.vista()  # "auto" (cielo por fases) o la cara forzada
        self.fundido = None              # (foto_vieja, foto_nueva, t0) mientras funde
        self.armar_minuto()                                  # el sol avanza (al empezar cada minuto)

    CREPUSCULO = -6                  # cambio de cara con el crepusculo CIVIL (cielo ya oscuro)

    def cara_auto(self):
        """'sol' del alba al anochecer civil (sol a -6°), 'luna' el resto: a la hora de
        la puesta el cielo aun esta claro; la luna aparece cuando ya es de noche."""
        hoy = datetime.date.today()
        ahora = datetime.datetime.now()
        m = ahora.hour * 60 + ahora.minute
        alba, anochece = sol_hora(hoy, self.CREPUSCULO) or self.orto_ocaso(hoy)
        return "sol" if alba <= m < anochece else "luna"

    def cara_objetivo(self):
        auto = self.cara_auto()
        if self.girada is not None and self.girada != auto:   # ya amanecio/anochecio: vuelve a lo normal
            self.girada = None
        if self.vistazo != (self.girada is not None):
            return "luna" if auto == "sol" else "sol"
        return auto

    def vista(self):
        """'auto': sigue al sol por fases. 'sol'/'luna': cara forzada (rueda o 3 clics)."""
        obj = self.cara_objetivo()
        return "auto" if obj == self.cara_auto() else obj

    def altura_sol(self):
        """(altura del sol en grados ahora mismo, es_por_la_manana)."""
        ahora = datetime.datetime.now()
        m = ahora.hour * 60 + ahora.minute + ahora.second / 60
        return sol_altura(ahora.date(), m), ahora.hour < 12

    def en_crepusculo(self):
        alt, _ = self.altura_sol()
        return -19 <= alt <= 9

    def cambiar(self):
        nueva = self.vista()
        etiqueta = self.cara_objetivo()          # la que manda en el desplegable
        cambio_cara = etiqueta != self.mostrada
        self.mostrada = etiqueta
        if nueva != self.vista_actual:           # rueda / 3 clics: fundido rapido
            vieja = self.foto_cara(self.vista_actual)
            self.vista_actual = nueva
            self.fundido = (vieja, self.foto_cara(nueva), time.monotonic())
            GLib.timeout_add(16, self.paso_fundido)
        if cambio_cara and self.panel is not None:
            self.panel.preparar(forzar=True)

    def paso_fundido(self):
        self.da.queue_draw()
        if self.fundido is None or time.monotonic() - self.fundido[2] >= self.T_FUNDIDO:
            self.fundido = None
            self.da.queue_draw()
            return False
        return True

    def armar_minuto(self):
        """Cada minuto en punto; en el crepusculo cada 20 s (el cielo cambia poco a poco)."""
        paso = 20 if self.en_crepusculo() else 60
        GLib.timeout_add(int((paso - time.time() % paso) * 1000) + 50, self.minuto)

    def minuto(self):
        self.cambiar()                                   # anochece / amanece
        self.da.queue_draw()
        if self.panel is not None:
            self.panel.preparar(forzar=True)
        self.armar_minuto()                              # re-alinear (no acumula retraso)
        return False

    def clic(self, x, y, b, e):
        if b == 1 and self.panel is not None:
            self.panel.alternar()
        elif b == 3 and e.type == Gdk.EventType.BUTTON_PRESS:
            ahora = time.monotonic()
            self.clics_der = [t for t in self.clics_der if ahora - t < 1.2] + [ahora]
            if len(self.clics_der) >= 3:                 # tres clics derechos seguidos: girar
                self.clics_der = []
                self.girada = None if self.girada is not None else self.cara_auto()
                self.cambiar()

    def rueda(self, e):
        ahora = time.monotonic()
        if ahora - self.ultima_rueda < 0.5:              # un gesto = un cambio
            self.ultima_rueda = ahora
            return
        self.ultima_rueda = ahora
        self.vistazo = not self.vistazo
        if self.vistazo_id is not None:
            GLib.source_remove(self.vistazo_id)
            self.vistazo_id = None
        if self.vistazo:
            self.vistazo_id = GLib.timeout_add_seconds(self.T_VISTAZO, self.fin_vistazo)
        self.cambiar()

    def fin_vistazo(self):
        self.vistazo_id = None
        self.vistazo = False
        self.cambiar()
        return False

    def orto_ocaso(self, fecha):
        try:
            o, c = (self.aemet() or {})["sol"][fecha.isoformat()]
            a = lambda t: int(t[:2]) * 60 + int(t[3:5])
            return a(o), a(c)
        except (KeyError, TypeError, ValueError):
            return sol_hora(fecha, self.HORIZONTE)

    def foto_cara(self, cara):
        """La cara dibujada una vez (a tamaño real): el fundido solo mezcla dos fotos."""
        n_w, n_h = int(self.W * self.z), int(self.H * self.z)
        sf = cairo.ImageSurface(cairo.FORMAT_ARGB32, n_w, n_h)
        c = cairo.Context(sf)
        c.scale(self.z, self.z)
        self.dibujar_cara(c, self.W, self.H, cara)
        return sf

    def dibujar(self, cr, W, H):
        if self.fundido is not None:
            vieja, nueva, t0 = self.fundido
            t = min(1.0, (time.monotonic() - t0) / self.T_FUNDIDO)
            t = t * t * (3 - 2 * t)
            cr.save()
            cr.scale(1 / self.z, 1 / self.z)
            for sf, a in ((vieja, 1 - t), (nueva, t)):
                cr.set_source_surface(sf, 0, 0)
                cr.paint_with_alpha(a)
            cr.restore()
            return
        self.dibujar_cara(cr, W, H, self.vista_actual)

    def dibujar_cara(self, cr, W, H, cara):
        if cara == "auto":
            return self.dibujar_fases(cr, W, H)
        if cara == "luna":
            return self.dibujar_luna(cr, W, H)
        return self.dibujar_sol(cr, W, H)

    def dibujar_fases(self, cr, W, H):
        """El cielo sigue al sol: hora dorada, crepusculos y noche; el sol se apaga
        y la luna se relevan con un fundido corto al cruzar el crepusculo civil (relevo)."""
        alt, manana = self.altura_sol()
        cielo_sol(cr, W, H, self.z, alt, manana)          # el cielo y las estrellas: por grados
        a_sol, a_luna = self.relevo(alt)                  # las caras: relevo rapido a -6 grados
        for a, pinta in ((a_sol, lambda: self.dibujar_sol(cr, W, H)),
                         (a_luna, lambda: self.dibujar_luna(cr, W, H, cielo=False))):
            if a >= 0.999:
                pinta()
            elif a > 0.001:
                cr.push_group()
                pinta()
                cr.pop_group_to_source()
                cr.paint_with_alpha(a)

    T_RELEVO = 1.2                   # s: se apaga el sol (1a mitad) y entra la luna (2a mitad)

    def relevo(self, alt):
        """(opacidad del sol, opacidad de la luna). Antes iba por grados (-3.5 a -8.5) y el
        widget pasaba ~30 min medio apagado cada crepusculo; ahora la cara cambia al cruzar
        el crepusculo civil con un fundido corto (nunca los dos textos a la vez)."""
        cara = "sol" if alt > self.CREPUSCULO else "luna"
        ahora = time.monotonic()
        if getattr(self, "cara_fases", None) is None:     # al arrancar: sin fundido
            self.cara_fases, self.relevo_t0 = cara, ahora - self.T_RELEVO
        elif cara != self.cara_fases:
            self.cara_fases, self.relevo_t0 = cara, ahora
            GLib.timeout_add(16, self.paso_relevo)
        t = min(1.0, (ahora - self.relevo_t0) / self.T_RELEVO)
        sale = 1 - suave_grados(0, .5, t)                 # la cara vieja se apaga
        entra = suave_grados(.5, 1, t)                    # y despues entra la nueva
        return (entra, sale) if cara == "sol" else (sale, entra)

    def paso_relevo(self):
        self.da.queue_draw()
        return time.monotonic() - self.relevo_t0 < self.T_RELEVO + .05

    def dibujar_sol(self, cr, W, H):
        hoy = datetime.date.today()
        ahora = datetime.datetime.now()
        mnow = ahora.hour * 60 + ahora.minute
        orto, ocaso = self.orto_ocaso(hoy)
        dia = orto <= mnow < ocaso
        texto(cr, "SOL", PAD, PAD - 1, 12, 700, ARENA, espacio=3.5)
        icono_dune(cr, 0xe472 if dia else 0xe330, W - PAD, PAD - 4, 24, "r")
        num, rot = titular_sol(self, hoy, mnow, orto, ocaso)
        hn = min(44, 44 * (W - 2 * PAD) / dunedig.ancho(num, 44, 0.30))   # "10:47" cabe sin salirse
        numero_dune(cr, num, PAD, PAD + 28 + 44 - hn, hn)
        texto(cr, rot, PAD, PAD + 86, 11, 700, CREMA, ancho=W - 2 * PAD, espacio=1.8)
        abajo = 12                                   # curva entre el rotulo (~PAD+100) y la fila de abajo
        yh = H - PAD - 32 - abajo
        curva_sol(cr, hoy, mnow, orto, ocaso, PAD + 4, W - PAD - 4, yh, yh - (PAD + 109), abajo, rs=0.85)
        # abajo: amanecer · luz del dia · atardecer (icono de leyenda en arena + hora Dune)
        yb = H - PAD - 15
        icono(cr, 0xe472, PAD, yb - 1, 11, ARENA_SEC)
        numero_dune(cr, hm(orto), PAD + 15, yb, 10, esp=0.26)
        luz = duracion(ocaso - orto).upper().replace(" H", "H").replace(" MIN", "M")
        texto(cr, luz, W / 2, yb, 9, 700, ARENA_SEC, "c", espacio=1.4)
        wo = numero_dune(cr, hm(ocaso), W - PAD, yb, 10, "r", esp=0.26)
        icono(cr, 0xe330, W - PAD - wo - 4, yb - 1, 11, ARENA_SEC, "r")

    def dibujar_luna(self, cr, W, H, cielo=True):
        fecha, m = noche_de(datetime.datetime.now(), self.orto_ocaso(datetime.date.today())[0])
        if self.cara_auto() == "sol":                    # luna de dia: la noche que viene, al anochecer
            fecha = datetime.date.today()
            m = int(sol_hora(fecha, -0.833)[1])
        if cielo:
            cielo_noche(cr, W, H, self.z)
        dia = fecha + datetime.timedelta(days=m // 1440)
        texto(cr, "LUNA", PAD, PAD - 1, 12, 700, ARENA, espacio=3.5)
        icono_luna(cr, tuple(luna_fase(dia, m % 1440)), W - PAD, PAD - 4, 24, "r")
        # arriba, en grande: la noche que queda hasta que amanezca
        anoch, aman, *_ = noche_datos(fecha)
        num = hmm(max(0, aman - m))
        hn = min(44, 44 * (W - 2 * PAD) / dunedig.ancho(num, 44, 0.30))
        numero_dune(cr, num, PAD, PAD + 28 + 44 - hn, hn)
        texto(cr, f"DE NOCHE · AMANECE {hm(aman % 1440)}", PAD, PAD + 90, 11, 700, CREMA,
              ancho=W - 2 * PAD, espacio=1.8)
        # debajo, mas pequeño: los dias que faltan para la luna llena
        e = luna_elongacion(dia, m % 1440)
        d_llena = ((math.pi - e) % (2 * math.pi)) / (2 * math.pi) * LUNA_SINODICO
        n = 0 if d_llena > LUNA_SINODICO - 0.5 else round(d_llena)
        y2 = PAD + 114
        numero_dune(cr, str(n), PAD, y2, 18)
        wn = dunedig.ancho(str(n), 18, 0.30)
        rot = "LUNA LLENA HOY" if n == 0 else ("DIA HASTA LA LUNA LLENA" if n == 1 else "DIAS HASTA LA LUNA LLENA")
        texto(cr, rot, PAD + wn + 8, y2 + 4, 9, 700, ARENA_SEC, espacio=1.6)
        # la orbita: sol a la izquierda, la tierra en el centro, la luna donde va
        orbita_luna(cr, W, e, tuple(luna_fase(dia, m % 1440)))
        # pie: fase y % · fecha de la llena
        yb = H - PAD - 9
        frac, _ = luna_fase(dia, m % 1440)
        texto(cr, f"{FASES_LUNA[fase_idx(dia, m % 1440)]} · {round(frac * 100)} %", PAD, yb + 1, 8, 700,
              ARENA_SEC, espacio=1.1)
        fl = datetime.date.fromordinal(dia.toordinal()) + datetime.timedelta(days=round(d_llena) if n else 0)
        texto(cr, f"LLENA {fl.day} {MESES_CORTOS[fl.month - 1]}", W - PAD, yb + 1, 8, 700, ARENA_SEC, "r",
              espacio=1.1)


LUNA_SINODICO = 29.530589
LUNA_CIAN = (0.36, 0.965, 0.933)          # #5cf6ee, el cian vivo de los ojos
MESES_CORTOS = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]


def orbita_luna(cr, W, elong, idx):
    """Orbita inclinada: el sol a la izquierda (luna nueva de su lado), la tierra en el
    centro, lo recorrido del ciclo en crema y la luna con su fase y un halo cian."""
    cx, cy, rx, ry = W / 2 + 10, 184, 86, 17
    cr.save()
    cr.translate(cx, cy)
    cr.scale(1, ry / rx)
    cr.arc(0, 0, rx, 0, 2 * math.pi)
    cr.restore()
    cr.set_source_rgba(*ARENA_SEC, 0.30)
    cr.set_line_width(0.8)
    cr.stroke()
    a0 = math.pi
    def P(t):
        return cx + rx * math.cos(t), cy - ry * math.sin(t)
    cr.new_path()
    for i in range(61):
        cr.line_to(*P(a0 + elong * i / 60))
    cr.set_source_rgba(*CREMA, 0.75)
    cr.set_line_width(1.4)
    cr.stroke()
    sx = PAD + 2
    for k in range(-2, 3):
        cr.move_to(sx, cy + k * 5)
        cr.line_to(sx + 9, cy + k * 5)
    cr.set_source_rgba(0.98, 0.62, 0.25, 0.55)
    cr.set_line_width(1)
    cr.stroke()
    texto(cr, "SOL", sx, cy - 22, 7, 700, ARENA_SEC, espacio=1.2)
    cr.arc(cx, cy, 3, 0, 2 * math.pi)
    cr.set_source_rgba(*ARENA, 0.8)
    cr.fill()
    lx, ly = P(0)
    texto(cr, "LLENA", lx, ly - 17, 7.5, 700, ARENA_SEC, "c", espacio=1.2)
    mx, my = P(a0 + elong)
    for k, al in ((12, 0.08), (8, 0.18)):
        cr.arc(mx, my, k, 0, 2 * math.pi)
        cr.set_source_rgba(*LUNA_CIAN, al)
        cr.fill()
    cr.arc(mx, my, 6.5, 0, 2 * math.pi)
    cr.set_source_rgb(0.05, 0.03, 0.03)
    cr.fill()
    icono_luna(cr, idx, mx, my - 7.5, 14, "c")


# ---------------- todos juntos ----------------
# Reloj del escritorio:
#   "poster"  -> la hora detras de la figura del fondo, estilo cartel de Dune (poster.py)
#   "tarjeta" -> el reloj de cristal con el desplegable del sol (copia completa en guardados/)
RELOJ = "poster"


class Escritorio:
    def __init__(self):
        g = GAP
        if RELOJ == "poster":
            self.cartel()
            return

        def P(lx, ly):                  # posicion logica -> pantalla
            return X0 + int(lx * Z), Y0 + int(ly * Z)

        y = GRANDE_H + g                # debajo del reloj
        # Calendario, Temporizador y Musica siguen en el archivo, desactivados:
        # para volver a ponerlos, añadirlos aqui (p. ej. Musica(*P(0, y)) ).
        self.ws = [
            Reloj(*P(0, 0)),
            Tiempo(*P(0, y), ancho=CUADRO, alto=CUADRO, z=ZC),
            Notas(X0, P(0, y)[1] + int(CUADRO * ZC + g * Z), ancho=CUADRO, alto=CUADRO, z=ZC),
        ]
        for w in self.ws:
            w.show_all()
            w.move(*w.xy)
        tiempo, notas = self.ws[1], self.ws[2]
        lado = notas.xy[1] + int(notas.H * notas.z) - tiempo.xy[1]   # hasta donde acaban las notas
        tiempo.panel = TiempoPanel(tiempo, lado)
        reloj = self.ws[0]
        reloj.panel = SolPanel(reloj, tiempo.xy[1] + int(tiempo.H * tiempo.z) - reloj.xy[1],
                               aemet=lambda: tiempo.d)  # hasta el final del tiempo
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, lambda: Gtk.main_quit() or False)

    def cartel(self):
        """Hora de cartel en el centro; a la izquierda una columna de tres cuadrados
        (Sol, Tiempo, Notas) centrada en vertical. La separacion se calcula para que
        la linea de la hora pase justo por el hueco entre Sol y Tiempo."""
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import poster
        self.poster = poster.RelojPoster()
        import cita                                       # doble clic en el ojo -> letania
        self.cita = cita.Cita()
        self.poster.al_doble_clic = self.cita.alternar
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, lambda: self.cita.alternar() or True)   # kill -USR1 = igual (True: seguir escuchando)
        lado = int(CUADRO * ZC)
        d_ = Gdk.Display.get_default()
        alto = (d_.get_primary_monitor() or d_.get_monitor(0)).get_geometry().height
        BARRA = 28                                       # polybar arriba
        g = 57                                           # hueco entre cuadrados (67 -15 %)
        # columna centrada en vertical en el espacio libre (de la barra al borde inferior)
        top = int(BARRA + (alto - BARRA - (3 * lado + 2 * g)) / 2)
        ys = [top + i * int(lado + g) for i in range(3)]
        tiempo = Tiempo(X0, ys[1], ancho=CUADRO, alto=CUADRO, z=ZC)
        sol = Sol(X0, ys[0], ancho=CUADRO, alto=CUADRO, z=ZC, aemet=lambda: tiempo.d)
        notas = Notas(X0, ys[2], ancho=CUADRO, alto=CUADRO, z=ZC)
        self.ws = [sol, tiempo, notas]
        for w in self.ws:
            w.show_all()
            w.move(*w.xy)
        # el desplegable del tiempo: cuadrado hasta donde acaba el widget de debajo (Notas)
        tiempo.panel = TiempoPanel(tiempo, notas.xy[1] + int(notas.H * notas.z) - tiempo.xy[1])
        # el del sol: cuadrado hasta donde acaba el de debajo (Tiempo)
        sol.panel = SolDesplegable(sol, tiempo.xy[1] + int(tiempo.H * tiempo.z) - sol.xy[1])
        # el bloc de notas: cuadrado que crece hacia ARRIBA hasta el borde superior del tiempo
        notas.panel = NotasPanel(notas, notas.xy[1] + int(notas.H * notas.z) - tiempo.xy[1])

        def nota_rapida():
            """kill -USR2 (menu radial 'NOTA'): abrir el bloc y empezar una nota nueva."""
            pan = notas.panel
            if pan.estado == "cerrado":
                pan.abrir_tras_otros()
            def cuando_abierto(intentos=[0]):
                intentos[0] += 1
                if pan.estado == "abierto" and pan.modo == "lista":
                    pan.editar(pan.bloc.nueva()["id"])
                    return False
                if pan.estado == "abierto" and pan.modo == "editar":
                    return False                         # ya estaba escribiendo
                return intentos[0] < 100                 # ~3 s como mucho
            GLib.timeout_add(30, cuando_abierto)
            return True
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR2, nota_rapida)
        # la letania es una ventana ancha que tapa la columna: al salir, los widgets (y los ojos)
        # se suben por encima para que sigan recibiendo clics
        Desplegable.CITA = self.cita
        def encima(*_):
            for v in self.ws + [self.poster]:
                gw = v.get_window()
                if gw is not None:
                    gw.raise_()
            return False
        self.cita.connect("map-event", lambda *_: GLib.timeout_add(60, encima) and False)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, lambda: Gtk.main_quit() or False)

def main():
    try:
        pid = int(open(PIDF).read())
        if pid != os.getpid() and "widgets.py" in open(f"/proc/{pid}/cmdline").read():
            print("ya en marcha:", pid)
            return
    except (OSError, ValueError):
        pass
    with open(PIDF, "w") as f:
        f.write(str(os.getpid()))
    Escritorio()
    Gtk.main()


if __name__ == "__main__":
    main()
