#!/usr/bin/env python3
"""Alt+Tab "cartas flotantes" (maqueta alttab-2): sin capsula de fondo; cada ventana es una
carta de cristal esmerilado (como el selector de escritorios) con su icono, el nombre de la app
en rotulo y la miniatura. La elegida se eleva (crece y sube, halo oro, reflejo diagonal, borde
de luz); las demas se apagan. Debajo, el titulo de la elegida en una pastilla de cristal.
picom no difumina ni sombrea esta ventana (class 'switcher'): el cristal lo pinta ella con una
foto de la pantalla tomada al abrir."""
import os, signal, sys, math

PID = "/tmp/switcher.pid"
arg = sys.argv[1] if len(sys.argv) > 1 else "next"

def running():
    try:
        pid = int(open(PID).read().strip())
        if "switcher.py" in open(f"/proc/{pid}/cmdline").read():
            return pid
    except (OSError, ValueError):
        pass
    return None

# Si ya hay un selector residente, solo se le avisa y se sale
pid = running()
if pid and pid != os.getpid():
    if arg != "--daemon":
        os.kill(pid, signal.SIGUSR2 if arg == "prev" else signal.SIGUSR1)
    sys.exit(0)
open(PID, "w").write(str(os.getpid()))

import subprocess, time
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf, GdkX11, Wnck, Gio
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import rounded_rect
import dunemenu as DM

# ---------- Ajustes ----------
TOP_GAP = 32        # distancia a la barra
ZOOM = 1.2          # tamaño de toda la interfaz (1.0 = original)
def z(v): return int(round(v * ZOOM))
PER_ROW = 5         # cartas por fila
THUMB_W = z(230)    # miniatura (caja maxima)
THUMB_H = z(144)
ICON_S = z(22)      # icono de la cabecera de la carta
ICON_L = z(64)      # icono grande (si no hay miniatura)
PAD = z(12)         # margen interior de la carta
CAB = z(36)         # alto de la cabecera (icono + rotulo)
CARD_W = THUMB_W + 2 * PAD
CARD_H = CAB + THUMB_H + PAD
GAP = z(22)         # entre cartas
RADIO = z(14)
MARGEN = z(40)      # alrededor: sombra, halo y la carta elevada caben dentro de la ventana
PILL_H = z(34)      # pastilla del titulo
PILL_GAP = z(22)
ELEVA_ESCALA = 0.08
ELEVA_SUBE = z(10)
ANIM_TAU = 0.05     # suavizado de la elevacion (s)
APARECE = 0.12      # subida + fundido al abrir (s)
ORO = (0.980, 0.675, 0.286)
ORO_V = (1.0, 0.80, 0.45)
HOLD = bool(os.environ.get("SWITCHER_HOLD"))   # solo para pruebas
DEBUG = bool(os.environ.get("SWITCHER_DEBUG"))  # tiempos en /tmp/switcher-tiempos.log

def dbg(msg):
    if DEBUG:
        with open("/tmp/switcher-tiempos.log", "a") as f:
            f.write(f"{time.monotonic():.3f} {msg}\n")
SKIP = ("polybar", "switcher", "volmix", "rofi", "xfdesktop", "xfce4-panel")

# ---------- Iconos y miniaturas (con caché) ----------
_PB = {}
THUMBS = {}

def icon_pixbuf(w, size):
    key = (w.get_class_group_name(), w.get_class_instance_name(), size)
    if key in _PB:
        return _PB[key]
    theme = Gtk.IconTheme.get_default()
    pb = None
    for n in key[:2]:
        if not n:
            continue
        for c in (n, n.lower(), n.lower().replace(" ", "-")):
            if theme.has_icon(c):
                try:
                    pb = theme.load_icon(c, size, Gtk.IconLookupFlags.FORCE_SIZE)
                except GLib.Error:
                    pb = None
                if pb:
                    break
        if pb:
            break
    if pb is None:
        pb = w.get_icon()
        if pb is not None:
            pb = pb.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
    if pb is None:
        try:
            pb = theme.load_icon("application-x-executable", size, Gtk.IconLookupFlags.FORCE_SIZE)
        except GLib.Error:
            pb = None
    _PB[key] = pb
    return pb


_NOMBRES = {}

def nombre_app(w):
    """Nombre de la aplicacion como en el lanzador (org.gnome.Nautilus -> Archivos)."""
    cls = w.get_class_group_name() or ""
    if cls in _NOMBRES:
        return _NOMBRES[cls]
    nom = None
    for c in (cls, cls.lower(), (w.get_class_instance_name() or "").lower()):
        if not c:
            continue
        try:
            info = Gio.DesktopAppInfo.new(c + ".desktop")
        except TypeError:
            info = None
        if info is not None:
            nom = info.get_name()
            break
    corto = cls.split(".")[-1] if cls else ""
    if not nom:
        nom = corto or (w.get_name() or "?")
    elif corto and corto.lower() in nom.lower() and len(nom) > len(corto):
        nom = corto[:1].upper() + corto[1:]         # "Navegador web Firefox" -> "Firefox"
    _NOMBRES[cls] = nom
    return nom


def capture(w):
    """Captura la ventana ya reducida (el escalado lo hace el servidor X con
    XRender: ~3x mas rapido que copiar la ventana entera y escalarla aqui)."""
    try:
        if w.is_minimized():
            return None
        gw = GdkX11.X11Window.foreign_new_for_display(Gdk.Display.get_default(), w.get_xid())
        if gw is None:
            return None
        W, H = gw.get_width(), gw.get_height()
        if W < 2 or H < 2:
            return None
        k = min(THUMB_W / W, THUMB_H / H, 1.0)
        tw, th = max(1, int(W * k)), max(1, int(H * k))
        surf = gw.create_similar_surface(cairo.CONTENT_COLOR, tw, th)
        cr = cairo.Context(surf)
        cr.scale(k, k)
        Gdk.cairo_set_source_window(cr, gw, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint()
        pb = Gdk.pixbuf_get_from_surface(surf, 0, 0, tw, th)
        if pb is None:
            return None
        THUMBS[w.get_xid()] = pb
        return pb
    except Exception:
        return None


def esmerilar(x, y, w, h, mitades=4):
    """Foto de la pantalla en (x,y,w,h) reducida por mitades: el cristal de las cartas
    (picom no difumina esta ventana). Devuelve (superficie, k)."""
    raiz = Gdk.get_default_root_window()
    s = raiz.create_similar_surface(cairo.CONTENT_COLOR, w, h)
    c = cairo.Context(s)
    Gdk.cairo_set_source_window(c, raiz, -x, -y)
    c.paint()
    k = 1.0
    for _ in range(mitades):
        nw, nh = max(1, (s.get_width() + 1) // 2), max(1, (s.get_height() + 1) // 2)
        t = s.create_similar(cairo.CONTENT_COLOR, nw, nh)
        c = cairo.Context(t)
        c.scale(nw / s.get_width(), nh / s.get_height())
        c.set_source_surface(s, 0, 0)
        c.get_source().set_filter(cairo.FILTER_GOOD)
        c.paint()
        s, k = t, k * nw / s.get_width()
    return s, k


class Switcher(Gtk.Window):
    def __init__(self):
        # POPUP (override-redirect): el gestor no la coloca, no la enfoca y picom no la anima.
        # Como TOPLEVEL, xfwm4 a veces la recolocaba a la izquierda y tardaba en salir.
        super().__init__(type=Gtk.WindowType.POPUP)
        self.state = "hidden"
        self.cache = {}                   # superficies ya pintadas (en el servidor X)
        self.base = None                  # sombras y halo pre-dibujados (una vez)
        self.wins, self.sel, self.token, self.tries = [], 0, 0, 0
        self.show_id = self.poll_id = None
        self.lev = {}                     # elevacion animada por carta (0..1)
        self.fondo = None
        self.pos = (0, 0)
        self.t_abre = 0.0
        self.anim_id = None
        self.t_anim = 0.0
        self.t_senal = 0.0
        self.screen = Wnck.Screen.get_default()
        self.screen.force_update()

        self.set_wmclass("switcher", "switcher")
        self.set_title("switcher")
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self.connect("draw", self.on_draw)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("button-press-event", self.on_click)
        self.connect("motion-notify-event", self.on_motion)

        self.connect("key-press-event", self.on_key)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, self.on_sig, 1)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, self.on_sig, -1)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, self.on_term)

        # Refresco de miniaturas de la ventana activa
        self.screen.connect("active-window-changed", self.on_active)
        self.screen.connect("window-opened", lambda sc, w: GLib.timeout_add(600, self.abierta, w.get_xid()))
        GLib.timeout_add_seconds(2, self.tick)
        GLib.idle_add(self.warm)
        self.prev = None
        # mapeada desde el principio, aparcada fuera
        self.set_default_size(100, 100)
        self.show_all()
        self.aparcar()

    def aparcar(self):
        """Siempre mapeada; en reposo, fuera de la pantalla (sin gestor que la recoloque)."""
        self.move(-5000, -5000)

    # ---------- superficies en cache ----------
    def similar(self, cr, key, w, h, pintar):
        """Superficie del servidor X (como la ventana) pintada una sola vez."""
        s = self.cache.get(key)
        if s is None:
            s = cr.get_target().create_similar(cairo.CONTENT_COLOR_ALPHA, max(1, int(w)), max(1, int(h)))
            pintar(cairo.Context(s))
            self.cache[key] = s
        return s

    def preparar_base(self, cr):
        """Sombra en reposo, sombra elevada y halo oro: antes eran ~30 rellenos por carta y fotograma."""
        if self.base is not None:
            return
        M = MARGEN
        W, H = CARD_W + 2 * M, CARD_H + 2 * M

        def sombra(lev):
            def p(c):
                n = 8 + int(4 * lev)
                a = 0.035 + 0.025 * lev
                dy = z(5) + z(5) * lev
                for k in range(1, n + 1):
                    rounded_rect(c, M - k, M - k + dy, CARD_W + 2 * k, CARD_H + 2 * k, RADIO + k)
                    c.set_source_rgba(0, 0, 0, a)
                    c.fill()
            return p

        def halo(c):
            r = z(22)
            k = r
            while k > 0:
                rounded_rect(c, M - k, M - k, CARD_W + 2 * k, CARD_H + 2 * k, RADIO + k)
                c.set_source_rgba(*ORO_V, 0.5 * (1 - k / r) ** 2 * 0.14)
                c.fill()
                k -= 2
            # la carta tapa el centro: vaciarlo para que el cristal no quede tenido
            c.set_operator(cairo.OPERATOR_CLEAR)
            rounded_rect(c, M, M, CARD_W, CARD_H, RADIO)
            c.fill()

        self.base = (self.similar(cr, "sombra0", W, H, sombra(0.0)),
                     self.similar(cr, "sombra1", W, H, sombra(1.0)),
                     self.similar(cr, "halo", W, H, halo))

    def sup_miniatura(self, cr, xid, pb):
        """Miniatura convertida una vez (Gdk.cairo_set_source_pixbuf en cada fotograma era caro)."""
        k = ("mini", xid)
        hecho = self.cache.get(k)
        if hecho is not None and hecho[0] is pb:
            return hecho[1]
        tw, th = pb.get_width(), pb.get_height()
        r = z(7)

        def p(c):
            rounded_rect(c, 0, 0, tw, th, r)
            c.clip()
            Gdk.cairo_set_source_pixbuf(c, pb, 0, 0)
            c.paint()
            c.reset_clip()
            rounded_rect(c, 0.5, 0.5, tw - 1, th - 1, r)
            c.set_source_rgba(1, 1, 1, 0.10)
            c.set_line_width(1)
            c.stroke()
        s = cr.get_target().create_similar(cairo.CONTENT_COLOR_ALPHA, tw, th)
        p(cairo.Context(s))
        self.cache[k] = (pb, s)
        return s

    def sup_cabecera(self, cr, w):
        """Icono + rotulo de la app, en crema (la opacidad la pone el fotograma)."""
        nombre = nombre_app(w).upper()
        ip = icon_pixbuf(w, ICON_S)
        k = ("cab", nombre, id(ip))

        def p(c):
            if ip is not None:
                Gdk.cairo_set_source_pixbuf(c, ip, 0, (CAB - ICON_S) / 2 + z(2))
                c.paint()
            DM.rotulo(c, nombre, ICON_S + z(9), CAB / 2 + z(2), z(10.5), DM.CREMA,
                      espacio=z(2.2))
        return self.similar(cr, k, THUMB_W, CAB, p)

    # ---------- geometria ----------
    def filas(self):
        n = len(self.wins)
        return [list(range(i, min(n, i + PER_ROW))) for i in range(0, n, PER_ROW)]

    def tamano(self):
        f = self.filas()
        cols = max(len(r) for r in f)
        w = cols * CARD_W + (cols - 1) * GAP + 2 * MARGEN
        h = len(f) * CARD_H + (len(f) - 1) * GAP + PILL_GAP + PILL_H + 2 * MARGEN
        return w, h

    def carta_xy(self, i):
        W, _ = self.tamano()
        for r, fila in enumerate(self.filas()):
            if i in fila:
                ancho = len(fila) * CARD_W + (len(fila) - 1) * GAP
                x0 = (W - ancho) / 2
                return x0 + fila.index(i) * (CARD_W + GAP), MARGEN + r * (CARD_H + GAP)
        return 0, 0

    def carta_en(self, x, y):
        for i in range(len(self.wins)):
            cx, cy = self.carta_xy(i)
            if cx <= x < cx + CARD_W and cy <= y < cy + CARD_H:
                return i
        return None

    # ---------- dibujo ----------
    def anima(self):
        """Elevacion suavizada de cada carta hacia su objetivo (1 la elegida, 0 el resto)."""
        ahora = time.monotonic()
        dt = min(0.05, ahora - self.t_anim) if self.t_anim else 0.016
        self.t_anim = ahora
        k = 1 - math.exp(-dt / ANIM_TAU)
        sigue = ahora - self.t_abre < APARECE
        for i in range(len(self.wins)):
            obj = 1.0 if i == self.sel else 0.0
            v = self.lev.get(i, 0.0)
            v += (obj - v) * k
            if abs(obj - v) < 0.004:
                v = obj
            else:
                sigue = True
            self.lev[i] = v
        return sigue

    def tick_anim(self):
        if self.state != "visible":
            self.anim_id = None
            return False
        self.queue_draw()
        return True

    def arrancar_anim(self):
        if self.anim_id is None:
            self.t_anim = 0.0
            self.anim_id = GLib.timeout_add(16, self.tick_anim)

    def sombra_halo(self, cr, x, y, f):
        s0, s1, ha = self.base
        M = MARGEN
        if f > 0.005:
            cr.set_source_surface(ha, x - M, y - M)
            cr.paint_with_alpha(f)
        if f < 0.995:
            cr.set_source_surface(s0, x - M, y - M)
            cr.paint_with_alpha(1 - f)
        if f > 0.005:
            cr.set_source_surface(s1, x - M, y - M)
            cr.paint_with_alpha(f)

    def borde_luz(self, cr, x, y, f):
        """Canto de cristal oro: brilla arriba y se apaga hacia abajo."""
        top, bot = 0.45 + 0.50 * f, 0.10 + 0.20 * f
        rounded_rect(cr, x + 0.75, y + 0.75, CARD_W - 1.5, CARD_H - 1.5, RADIO - 0.75)
        g = cairo.LinearGradient(0, y, 0, y + CARD_H)
        g.add_color_stop_rgba(0, *(ORO_V if f > 0.5 else ORO), top)
        g.add_color_stop_rgba(0.45, *ORO, (top + bot) / 2)
        g.add_color_stop_rgba(1, *ORO, bot)
        cr.set_source(g)
        cr.set_line_width(1 + 0.5 * f)
        cr.stroke()

    def miniatura(self, cr, w, x, y, alfa):
        pb = THUMBS.get(w.get_xid())
        bx, by = x + PAD, y + CAB
        if pb is None:                              # sin miniatura: icono grande
            ip = icon_pixbuf(w, ICON_L)
            if ip is not None:
                s = self.similar(cr, ("grande", id(ip)), ICON_L, ICON_L,
                                 lambda c: (Gdk.cairo_set_source_pixbuf(c, ip, 0, 0), c.paint()))
                cr.set_source_surface(s, bx + (THUMB_W - ICON_L) / 2, by + (THUMB_H - ICON_L) / 2)
                cr.paint_with_alpha(alfa)
            return
        s = self.sup_miniatura(cr, w.get_xid(), pb)
        cr.set_source_surface(s, bx + (THUMB_W - s.get_width()) / 2, by + (THUMB_H - s.get_height()) / 2)
        cr.paint_with_alpha(alfa)

    def carta(self, cr, i, m0):
        w = self.wins[i]
        x, y = self.carta_xy(i)
        f = self.lev.get(i, 0.0)
        cr.save()
        cx, cy = x + CARD_W / 2, y + CARD_H / 2
        esc = 1 + ELEVA_ESCALA * f
        cr.translate(cx, cy - ELEVA_SUBE * f)
        cr.scale(esc, esc)
        cr.translate(-cx, -cy)
        self.sombra_halo(cr, x, y, f)
        # cristal + linea de luz + aclarado + reflejo, todo con el mismo recorte
        rounded_rect(cr, x, y, CARD_W, CARD_H, RADIO)
        cr.save()
        cr.clip()
        cr.save()
        cr.set_matrix(m0)                          # la foto no se escala con la carta
        if self.fondo:
            sup, k = self.fondo
            cr.scale(1 / k, 1 / k)
            cr.set_source_surface(sup, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BILINEAR)
            cr.paint()
        cr.restore()
        cr.set_source_rgba(0, 0, 0, 0.45 + 0.30 * (1 - f) * 0.6)   # las no elegidas, mas oscuras
        cr.paint()
        if f > 0.01:
            cr.set_source_rgba(1, 1, 1, 0.08 * f)
            cr.paint()
        g = cairo.LinearGradient(x + RADIO, 0, x + CARD_W - RADIO, 0)
        g.add_color_stop_rgba(0, 1, 1, 1, 0)
        g.add_color_stop_rgba(0.5, 1, 1, 1, 0.16)
        g.add_color_stop_rgba(1, 1, 1, 1, 0)
        cr.set_source(g)
        cr.rectangle(x + RADIO, y + 1, CARD_W - 2 * RADIO, 1)
        cr.fill()
        a = 0.55 + 0.45 * f                         # contenido: apagado salvo la elegida
        cr.set_source_surface(self.sup_cabecera(cr, w), x + PAD, y)
        cr.paint_with_alpha(a)
        self.miniatura(cr, w, x, y, a)
        if f > 0.01:                                # reflejo diagonal
            g = cairo.LinearGradient(x, y, x + CARD_W * 0.7, y + CARD_H)
            g.add_color_stop_rgba(0, 1, 1, 1, 0.22 * f)
            g.add_color_stop_rgba(0.35, 1, 1, 1, 0.05 * f)
            g.add_color_stop_rgba(0.36, 1, 1, 1, 0)
            cr.set_source(g)
            cr.paint()
        cr.restore()
        self.borde_luz(cr, x, y, f)
        cr.restore()

    def pastilla(self, cr, m0):
        if not self.wins:
            return
        W, H = self.tamano()
        t = (self.wins[self.sel].get_name() or "")[:120]
        ancho_max = min(W - 2 * MARGEN, z(620))
        k = ("titulo", t, ancho_max)
        txt = self.cache.get(k)
        if txt is None:                              # texto pintado una vez por titulo
            medida = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
            lw = DM.texto(medida, t, 0, 0, z(12.5), 500, DM.CREMA, ancho=ancho_max - z(40))
            tw, th = int(lw) + 4, PILL_H
            txt = cr.get_target().create_similar(cairo.CONTENT_COLOR_ALPHA, tw, th)
            DM.texto(cairo.Context(txt), t, 2, th / 2, z(12.5), 500, DM.CREMA, ancho=ancho_max - z(40))
            self.cache[k] = txt
        pw = min(ancho_max, txt.get_width() + z(40))
        px, py = (W - pw) / 2, H - MARGEN - PILL_H
        r = PILL_H / 2
        rounded_rect(cr, px - 2, py + z(3), pw + 4, PILL_H + 2, r + 2)   # sombra corta
        cr.set_source_rgba(0, 0, 0, 0.18)
        cr.fill()
        rounded_rect(cr, px, py, pw, PILL_H, r)
        cr.save()
        cr.clip()
        if self.fondo:
            cr.save()
            cr.set_matrix(m0)
            sup, kk = self.fondo
            cr.scale(1 / kk, 1 / kk)
            cr.set_source_surface(sup, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_BILINEAR)
            cr.paint()
            cr.restore()
        cr.set_source_rgba(0, 0, 0, 0.45)
        cr.paint()
        cr.restore()
        rounded_rect(cr, px + 0.5, py + 0.5, pw - 1, PILL_H - 1, r - 0.5)
        cr.set_source_rgba(*ORO, 0.30)
        cr.set_line_width(1)
        cr.stroke()
        cr.set_source_surface(txt, W / 2 - txt.get_width() / 2, py)
        cr.paint()

    def on_draw(self, widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.state != "visible" or not self.wins:
            return True
        t0 = time.perf_counter()
        self.preparar_base(cr)
        sigue = self.anima()
        ap = min(1.0, (time.monotonic() - self.t_abre) / APARECE)
        ap = 1 - (1 - ap) ** 3
        grupo = ap < 0.999                          # solo mientras aparece
        if grupo:
            cr.push_group()
            cr.translate(0, z(8) * (1 - ap))        # sube un poco al aparecer
        m0 = cr.get_matrix()
        for i in sorted(range(len(self.wins)), key=lambda i: self.lev.get(i, 0.0)):
            self.carta(cr, i, m0)
        self.pastilla(cr, m0)
        if grupo:
            cr.pop_group_to_source()
            cr.paint_with_alpha(ap)
        if not sigue and self.anim_id is not None:
            GLib.source_remove(self.anim_id)
            self.anim_id = None
        if DEBUG:
            cr.get_target().flush()
            dbg(f"frame {(time.perf_counter() - t0) * 1000:.1f} ms  desde senal {(time.monotonic() - self.t_senal) * 1000:.0f} ms")
        return True

    def place(self):
        d = Gdk.Display.get_default()
        mon = d.get_primary_monitor() or d.get_monitor(0)
        g = mon.get_geometry()
        w, h = self.tamano()
        x, y = g.x + (g.width - w) // 2, g.y + TOP_GAP - MARGEN + z(14)
        return x, y, w, h

    # ---------- ventanas ----------
    def ok(self, w):
        if w.is_skip_tasklist():
            return False
        if w.get_window_type() not in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG):
            return False
        cls = f"{w.get_class_group_name() or ''} {w.get_class_instance_name() or ''}".lower()
        return not any(s in cls for s in SKIP)

    def collect(self):
        ws = self.screen.get_active_workspace()
        out = []
        for w in reversed(self.screen.get_windows_stacked()):
            if not self.ok(w):
                continue
            if ws and not (w.is_pinned() or w.is_on_workspace(ws)):
                continue
            out.append(w)
        return out

    def ctx_x(self):
        """Contexto sobre una superficie del servidor X (como la ventana) para pre-pintar."""
        win = self.get_window()
        if win is None:
            return None
        return cairo.Context(win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, 1, 1))

    def precalentar(self, w):
        """Deja listo lo de la carta de w (cabecera, miniatura) antes de que haga falta."""
        cr = self.ctx_x()
        if cr is None:
            return
        self.preparar_base(cr)
        self.sup_cabecera(cr, w)
        pb = THUMBS.get(w.get_xid())
        if pb is not None:
            self.sup_miniatura(cr, w.get_xid(), pb)

    def snap_active(self):
        if self.state == "hidden":
            w = self.screen.get_active_window()
            if w is not None and self.ok(w):
                capture(w)
                self.precalentar(w)
        return False

    def abierta(self, xid):
        for w in self.screen.get_windows():
            if w.get_xid() == xid and self.ok(w) and self.state == "hidden":
                self.precalentar(w)
        return False

    def on_active(self, *a):
        GLib.timeout_add(250, self.snap_active)

    def tick(self):
        self.snap_active()
        return True

    def warm(self):
        for w in self.collect():
            icon_pixbuf(w, ICON_S)
            icon_pixbuf(w, ICON_L)
            if w.get_xid() not in THUMBS:
                capture(w)
            self.precalentar(w)
        return False

    # ---------- flujo ----------
    def on_sig(self, d):
        self.trigger(d)
        return True

    def on_term(self):
        try:
            os.remove(PID)
        except OSError:
            pass
        Gtk.main_quit()
        return False

    def trigger(self, d):
        self.t_senal = time.monotonic()
        if self.state == "hidden":
            wins = self.collect()
            if not wins:
                return
            # Nada de capturas aqui: se muestra con las miniaturas en cache y se
            # actualizan justo despues (refresh_thumbs)
            alive = {w.get_xid() for w in wins}
            for k in list(THUMBS):
                if k not in alive:
                    del THUMBS[k]
            for k in [k for k in self.cache if k[0] == "mini" and k[1] not in alive]:
                del self.cache[k]
            for k in [k for k in self.cache if k[0] == "titulo"][:-40]:
                del self.cache[k]                    # titulos: no acumular sin fin
            self.wins = wins
            self.prev = self.screen.get_active_window()
            self.sel = (1 if len(wins) > 1 else 0) if d > 0 else len(wins) - 1
            self.state = "pending"
            self.show_id = GLib.timeout_add(0, self.show_ui)
            self.poll_id = GLib.timeout_add(8, self.poll)
        else:
            self.step(d)

    def step(self, d):
        if not self.wins:
            return
        self.sel = (self.sel + d) % len(self.wins)
        if self.state == "visible":
            self.arrancar_anim()

    def show_ui(self):
        self.show_id = None
        if self.state != "pending":
            return False
        self.state = "visible"
        self.token += 1
        tok = self.token
        x, y, w, h = self.place()
        self.fondo = esmerilar(x, y, w, h)          # antes de colocarse encima
        self.lev = {self.sel: 1.0}                  # la elegida ya sale elevada
        self.t_abre = time.monotonic()
        self.set_size_request(w, h)
        self.resize(w, h)
        win = self.get_window()
        if win is not None:
            win.move_resize(x, y, w, h)             # de una vez: sin gestor, sin esperas
        self.move(x, y)
        self.tries = 0
        self.arrancar_anim()
        self.queue_draw()
        if self.grab(tok):                          # teclado ya; si falla, reintentar
            GLib.timeout_add(10, self.grab, tok)
        GLib.timeout_add(60, self.refresh_thumbs, tok, list(self.wins))
        return False

    def refresh_thumbs(self, tok, wins):
        """Una ventana por vuelta del bucle para no bloquear las teclas."""
        if tok != self.token or self.state != "visible" or not wins:
            return False
        act = self.screen.get_active_window()
        w = wins.pop(0)
        if w == act or w.get_xid() not in THUMBS:
            if capture(w) is not None:
                self.queue_draw()
        return bool(wins)

    def grab(self, tok):
        if tok != self.token or self.state != "visible":
            return False
        win = self.get_window()
        if win is not None and win.is_visible():
            seat = Gdk.Display.get_default().get_default_seat()
            st = seat.grab(win, Gdk.SeatCapabilities.KEYBOARD, True, None, None, None, None)
            if st == Gdk.GrabStatus.SUCCESS:
                return False
        self.tries += 1
        return self.tries < 20

    def alt_held(self):
        root = Gdk.Screen.get_default().get_root_window()
        ptr = Gdk.Display.get_default().get_default_seat().get_pointer()
        return bool(root.get_device_position(ptr)[3] & Gdk.ModifierType.MOD1_MASK)

    def poll(self):
        if self.state == "hidden":
            self.poll_id = None
            return False
        if not HOLD and not self.alt_held():
            self.poll_id = None
            self.finish(True)
            return False
        return True

    def finish(self, go):
        if self.state == "hidden":
            return
        was_visible = self.state == "visible"
        self.state = "hidden"
        if self.show_id:
            GLib.source_remove(self.show_id)
            self.show_id = None
        if self.poll_id:
            GLib.source_remove(self.poll_id)
            self.poll_id = None
        if self.anim_id:
            GLib.source_remove(self.anim_id)
            self.anim_id = None
        if was_visible:
            self.token += 1
            Gdk.Display.get_default().get_default_seat().ungrab()
            self.queue_draw()
            self.aparcar()
        self.fondo = None
        # primero quitarse de en medio, luego activar la elegida
        w = self.wins[self.sel] if go else self.prev
        if w is not None:
            win = self.get_window()
            ts = GdkX11.x11_get_server_time(win) if win is not None else int(time.monotonic() * 1000)
            try:
                w.activate(ts)
            except Exception:
                subprocess.Popen(["wmctrl", "-i", "-a", hex(w.get_xid())])

    # ---------- entrada ----------
    def on_key(self, w, e):
        k = e.keyval
        if k == Gdk.KEY_Tab:
            self.step(-1 if e.state & Gdk.ModifierType.SHIFT_MASK else 1)
        elif k == Gdk.KEY_ISO_Left_Tab:
            self.step(-1)
        elif k == Gdk.KEY_Right:
            self.step(1)
        elif k == Gdk.KEY_Left:
            self.step(-1)
        elif k == Gdk.KEY_Down:
            self.step(PER_ROW if len(self.wins) > PER_ROW else 1)
        elif k == Gdk.KEY_Up:
            self.step(-PER_ROW if len(self.wins) > PER_ROW else -1)
        elif k == Gdk.KEY_Escape:
            self.finish(False)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.finish(True)
        return True

    def on_motion(self, w, e):
        if self.state != "visible":
            return False
        i = self.carta_en(e.x, e.y)
        if i is not None and i != self.sel:
            self.sel = i
            self.arrancar_anim()
        return False

    def on_click(self, w, e):
        if self.state != "visible":
            return False
        i = self.carta_en(e.x, e.y)
        if i is None:
            self.finish(False)                       # clic fuera de las cartas: cerrar
        else:
            self.sel = i
            self.finish(True)
        return True


sw = Switcher()
if arg in ("next", "prev"):
    GLib.idle_add(lambda: sw.trigger(1 if arg == "next" else -1) or False)
Gtk.main()
