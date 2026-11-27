#!/usr/bin/env python3
"""Selector de escritorios: mantener 3 dedos quietos en el touchpad lo abre.

Sin fondo: una carta de cristal (rectangulo redondeado 3:2) por escritorio, flotando
centrada en el puntero, sin numero, con los iconos de las apps abiertas en rejilla 2x2.
Efectos: borde de luz, reflejo, elevacion animada, halo (solo si eliges otro escritorio),
luz naranja bajo el actual, aparicion escalonada; el actual
lleva borde dorado y resplandor naranja, el elegido borde crema.
Elegir: deslizar 3 dedos (al soltar se va al elegido), clic en una tarjeta,
flechas / 1-9 + Intro. Esc o clic fuera: cerrar.

Lee los gestos con `libinput debug-events` (regla udev 70-touchpad-gestos.rules
da acceso de lectura al touchpad al usuario de la sesion; no lo captura, solo lee).
"""
import os, re, signal, subprocess, sys, math, time
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Wnck", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GdkX11, GLib, GdkPixbuf, Wnck, Pango, PangoCairo

sys.path.insert(0, os.path.expanduser("~/.config/polybar"))
from menulib import rounded_rect, BORDE_ORO

PID = "/tmp/selector-escritorios.pid"
DEDOS = 3
ESPERA_MS = 40                  # mantener quietos para abrir (un toque de 3 dedos dura <200 ms)
PASO_SWIPE = 140                 # unidades de libinput por tarjeta al deslizar
# "capsula de cartas" (maqueta mezcla 20 tarot + 22 HUD): mini cartas con arco, sin numero,
# con los iconos de las apps abiertas en columna; encima, los nombres de las apps del elegido
ESCALA = 1.5625                  # tamaño de todo el menu (1.25 x 1.25 sobre la maqueta)
def E(v):
    return v * ESCALA
CARD_W, CARD_H = round(E(100)), round(E(68))   # rectangulos redondeados (proporcion 3:2, como la pantalla)
RADIO_CARTA = round(E(12))
GAP, PAD = round(E(14)), round(E(16))
ROTULO = PAD                     # sin rotulo arriba: solo el margen
ICONO = round(E(24))
CENTRO = 1                       # carta que queda centrada sobre el puntero al abrir (1 = escritorio 2)
MAX_ICONOS = 4                   # rejilla 2x2 por carta; si hay mas: 3 iconos + "+N"
MARGEN = round(E(30))            # aire alrededor de las cartas: halo, elevacion y sombra caben dentro
MARGEN_ABAJO = round(E(38))      # abajo, ademas, la luz naranja sobre la "arena"
ELEVA_ESCALA, ELEVA_SUBE = 0.08, E(6)   # la elegida crece 8 % y sube
ORO_V = (1.0, 0.80, 0.45)        # halo de la elegida
ANIM_APARECE, ANIM_ESCALON = 0.15, 0.04  # s: cada carta aparece en 150 ms, una tras otra
ANIM_TAU = 0.06                  # s: suavizado de la elevacion al cambiar de carta

ORO = (0.980, 0.675, 0.286)      # #faac49 (el dorado de rofi, menus y agenda)
NAR = (1.0, 0.60, 0.20)
CREMA = (0.988, 0.949, 0.851)
ARENA_SEC = (0.80, 0.72, 0.61)
DUNE = "Dune Rise"
FONT = "Overpass"

RE_EV = re.compile(r"^\s*\S+\s+(GESTURE_\w+)\s+\+[\d.]+s\s+(\d+)(.*)$")


def touchpad():
    """/dev/input/eventN del touchpad (por nombre en /proc/bus/input/devices)."""
    try:
        bloques = open("/proc/bus/input/devices").read().split("\n\n")
    except OSError:
        return None
    for b in bloques:
        if "touchpad" in b.lower():
            m = re.search(r"Handlers=.*?(event\d+)", b)
            if m:
                return "/dev/input/" + m.group(1)
    return None


def texto(cr, s, x, y, size, color, fam=FONT, weight=700, alpha=1.0, centro=False, espacio=0):
    lay = PangoCairo.create_layout(cr)
    fd = Pango.FontDescription(f"{fam} {size}")
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    if espacio:
        at = Pango.AttrList()
        at.insert(Pango.attr_letter_spacing_new(int(espacio * Pango.SCALE)))
        lay.set_attributes(at)
    lay.set_text(s, -1)
    w, h = lay.get_pixel_size()
    cr.move_to(x - (w / 2 if centro else 0), y)
    cr.set_source_rgba(*color, alpha)
    PangoCairo.show_layout(cr, lay)
    return w, h


_PB = {}


def icono(w, size):
    key = (w.get_class_group_name(), w.get_class_instance_name(), size)
    if key in _PB:
        return _PB[key]
    theme = Gtk.IconTheme.get_default()
    pb = None
    for n in key[:2]:
        for c in ((n, n.lower(), n.lower().replace(" ", "-")) if n else ()):
            if theme.has_icon(c):
                try:
                    pb = theme.load_icon(c, size, Gtk.IconLookupFlags.FORCE_SIZE)
                except GLib.Error:
                    pb = None
                if pb:
                    break
        if pb:
            break
    if pb is None and w.get_icon() is not None:
        pb = w.get_icon().scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
    _PB[key] = pb
    return pb


def esmerilar(x, y, w, h, mitades=4):
    """Foto de la pantalla en (x,y,w,h) reducida por mitades (como radial.py): cristal propio
    de cada carta, ya que picom no difumina esta ventana. Devuelve (superficie, k)."""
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


class Selector(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.sc = Wnck.Screen.get_default()
        self.sc.force_update()
        self.abierto = False
        self.fondo = None
        self.sel = 0
        self.dx = 0.0
        self.movido = False
        self.hover = None
        self.espera = None
        self.proc = None
        self.set_wmclass("selector-escritorios", "Selector-escritorios")
        self.set_title("selector-escritorios")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.stick()
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_click)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("key-press-event", self.on_key)
        self.connect("grab-broken-event", lambda *_: self.cerrar() or False)   # otro (rofi, un widget...) coge el raton/teclado
        self.connect("focus-out-event", self.sin_foco)
        self.sc.connect("window-opened", self.otra_ventana)
        self.sc.connect("active-window-changed", self.otra_activa)
        self.t_abierto = 0.0
        self.lev, self.t_dibujo, self.tic = {}, None, False
        self.zonas = []          # iconos dibujados: (carta, x0, y0, x1, y1, clase, xids, pixbuf)
        self.arrastre = None     # icono que se esta arrastrando a otra carta
        self.destello = None     # (carta, hora): destello dorado al recibir ventanas
        self.t_mover = 0.0       # hora del ultimo traslado (el cambio de ventana activa que provoca no cierra)
        self.connect("delete-event", lambda *_: True)
        self.sc.connect("active-workspace-changed", lambda *_: self.abierto and self.queue_draw())
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, lambda: self.abrir() or True)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, self.salir)
        self.escuchar()

    # ---------- touchpad ----------
    def escuchar(self):
        dev = touchpad()
        if dev is None:
            print("selector: no encuentro el touchpad", file=sys.stderr, flush=True)
            GLib.timeout_add_seconds(10, lambda: self.escuchar() and False)
            return
        try:
            self.proc = subprocess.Popen(["stdbuf", "-oL", "libinput", "debug-events", "--device", dev],
                                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            print("selector:", e, file=sys.stderr, flush=True)
            return
        GLib.io_add_watch(self.proc.stdout, GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP, self.linea)

    def linea(self, f, cond):
        ln = f.readline()
        if not ln:                                   # libinput se ha ido: volver a empezar
            self.proc = None
            GLib.timeout_add_seconds(3, lambda: self.escuchar() and False)
            return False
        if b"GESTURE" not in ln:
            return True
        m = RE_EV.match(ln.decode(errors="replace"))
        if not m:
            return True
        ev, n, resto = m.group(1), int(m.group(2)), m.group(3)
        if ev == "GESTURE_HOLD_BEGIN":
            self.parar_espera()
            if n == DEDOS and not self.abierto:
                self.espera = GLib.timeout_add(ESPERA_MS, self.fin_espera)
        elif ev == "GESTURE_HOLD_END":
            self.parar_espera()
        elif ev == "GESTURE_SWIPE_BEGIN":
            self.parar_espera()
            self.dx, self.movido = 0.0, False
        elif ev == "GESTURE_SWIPE_UPDATE" and self.abierto and n == DEDOS:
            mm = re.match(r"\s*([-+]?[\d.]+)/\s*([-+]?[\d.]+)", resto)
            if mm:
                self.dx += float(mm.group(1))
                while abs(self.dx) >= PASO_SWIPE:
                    d = 1 if self.dx > 0 else -1
                    self.dx -= d * PASO_SWIPE
                    self.mover(d)
                    self.movido = True
        elif ev == "GESTURE_SWIPE_END" and self.abierto and n == DEDOS:
            if self.movido and "cancelled" not in resto:
                self.ir(self.sel)                     # deslizar y soltar: ir al elegido
        return True

    def parar_espera(self):
        if self.espera is not None:
            GLib.source_remove(self.espera)
            self.espera = None

    def fin_espera(self):
        self.espera = None
        self.abrir()
        return False

    # ---------- abrir / cerrar ----------
    def espacios(self):
        return self.sc.get_workspaces()

    def actual(self):
        ws = self.sc.get_active_workspace()
        return ws.get_number() if ws else 0

    def ventanas(self, ws):
        r = []
        for w in self.sc.get_windows_stacked()[::-1]:        # las de arriba primero
            try:
                if w.is_skip_tasklist() or w.is_pinned() or w.get_window_type() not in (
                        Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG):
                    continue
                if w.get_workspace() is not None and w.get_workspace().get_number() == ws:
                    r.append(w)
            except Exception:
                pass
        return r

    def tam(self):
        n = max(1, len(self.espacios()))
        return 2 * MARGEN + n * CARD_W + (n - 1) * GAP, MARGEN + CARD_H + MARGEN_ABAJO

    def carta_xy(self, i):
        return MARGEN + i * (CARD_W + GAP), MARGEN

    def abrir(self):
        if self.abierto:
            return
        self.sc.force_update()
        n_ws = len(self.espacios())
        self.sel = min(CENTRO, n_ws - 1) if n_ws else 0      # elegida al abrir = la carta bajo el raton (central)
        self.hover, self.dx, self.movido = None, 0.0, False
        w, h = self.tam()
        d = Gdk.Display.get_default()
        _, px, py = d.get_default_seat().get_pointer().get_position()[0:3]
        mon = d.get_monitor_at_point(px, py) or d.get_primary_monitor() or d.get_monitor(0)
        g = mon.get_geometry()
        self.set_size_request(w, h)
        self.resize(w, h)
        m, barra = 10, 32                                  # margen y barra de arriba
        c = min(CENTRO, len(self.espacios()) - 1)        # carta del escritorio 2 centrada en el puntero
        ccx, ccy = self.carta_xy(c)
        ccx, ccy = int(ccx + CARD_W / 2), int(ccy + CARD_H / 2)
        x = max(g.x + m, min(px - ccx, g.x + g.width - w - m))       # sin salirse del monitor
        y = max(g.y + barra + m, min(py - ccy, g.y + g.height - h - m))
        try:
            self.fondo = esmerilar(x, y, w, h)              # antes de mostrarse: foto de lo de detras
        except Exception:
            self.fondo = None
        self.move(x, y)
        self.abierto = True
        self.t_abierto = time.monotonic()
        self.lev = {i: (1.0 if i == self.sel else 0.0) for i in range(len(self.espacios()))}
        self.t_dibujo = None
        self.show_all()
        self.present()
        GLib.timeout_add(40, self.agarrar)

    def agarrar(self, intento=0):
        """Raton y teclado para el selector (asi un clic fuera llega aqui y lo cierra).
        Reintenta: justo al abrir otra cosa puede tener aun el teclado."""
        win = self.get_window()
        if not self.abierto or win is None:
            return False
        r = Gdk.Display.get_default().get_default_seat().grab(
            win, Gdk.SeatCapabilities.ALL, True, None, None, None, None)
        if r != Gdk.GrabStatus.SUCCESS and intento < 20:
            GLib.timeout_add(30, self.agarrar, intento + 1)
        return False

    # --- cerrarse si pasa otra cosa (buscador, widgets, otra ventana, clic en otro sitio)
    def reciente(self):
        return time.monotonic() - self.t_abierto < 0.35

    def ajena(self, w):
        try:
            return w is not None and w.get_pid() != os.getpid()
        except Exception:
            return False

    def otra_ventana(self, _sc, w):
        if self.abierto and self.ajena(w):
            self.cerrar()

    def otra_activa(self, sc, _prev):
        if time.monotonic() - self.t_mover < 1.0:          # lo provoco un traslado nuestro
            return
        if self.abierto and not self.reciente() and self.ajena(sc.get_active_window()):
            self.cerrar()

    def sin_foco(self, *_):
        if self.abierto and not self.reciente() and time.monotonic() - self.t_mover > 1.0:
            GLib.timeout_add(60, lambda: self.abierto and not self.has_toplevel_focus() and self.cerrar() and False)
        return False

    def cerrar(self):
        if not self.abierto:
            return
        self.abierto = False
        self.fondo = None
        self.arrastre = None
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.hide()

    def ir(self, i):
        ws = self.espacios()
        self.cerrar()
        if 0 <= i < len(ws) and i != self.actual():
            t = GdkX11.x11_get_server_time(self.get_window()) if self.get_window() else 0
            ws[i].activate(t)

    def mover(self, d):
        n = len(self.espacios())
        self.sel = max(0, min(n - 1, self.sel + d))
        self.queue_draw()

    # ---------- eventos ----------
    def tarjeta_en(self, x, y):
        for i in range(len(self.espacios())):
            cx, cy = self.carta_xy(i)
            if cx - GAP / 2 <= x < cx + CARD_W + GAP / 2 and cy - E(6) <= y < cy + CARD_H + E(6):
                return i
        return None

    def zona_en(self, x, y):
        for z in reversed(self.zonas):
            if z[1] <= x < z[3] and z[2] <= y < z[4]:
                return z
        return None

    def cursor(self, nombre):
        win = self.get_window()
        if win:
            win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), nombre) if nombre else None)

    def on_click(self, w, e):
        W, H = self.tam()
        if not (0 <= e.x < W and 0 <= e.y < H):
            self.cerrar()                                  # clic fuera
            return True
        if e.button != 1 or e.type != Gdk.EventType.BUTTON_PRESS:
            return True
        z = self.zona_en(e.x, e.y)
        if z is not None:                                  # puede ser el inicio de un arrastre
            self.arrastre = dict(i=z[0], clase=z[5], ventanas=z[6], pb=z[7],
                                 x0=e.x, y0=e.y, x=e.x, y=e.y, activo=False)
        self._pulsado = True
        return True

    def on_release(self, w, e):
        if e.button == 10:                                 # boton de DPI del raton (lo abre botones_raton.py)
            if time.monotonic() - self.t_abierto < 0.25:   # toque corto: se queda abierto para elegir
                return True
            i = self.tarjeta_en(e.x, e.y)                  # mantenido: soltar = ir a la carta de debajo
            if i is None:
                self.cerrar()
            else:
                self.ir(i)
            return True
        if e.button != 1 or not getattr(self, "_pulsado", False):
            return True
        self._pulsado = False
        a, self.arrastre = self.arrastre, None
        if a and a["activo"]:
            self.cursor(None)
            j = self.tarjeta_en(e.x, e.y)
            if j is not None and j != a["i"]:
                self.trasladar(a["ventanas"], j)
            self.queue_draw()
            return True
        i = self.tarjeta_en(e.x, e.y)
        if i is None:
            self.cerrar()                                  # clic en el margen invisible = clic fuera
        else:
            self.ir(i)
        return True

    def trasladar(self, ventanas, j):
        """Lleva las ventanas (las de una app en un escritorio) al escritorio j; el selector sigue abierto."""
        ws = self.espacios()
        if not (0 <= j < len(ws)):
            return
        self.t_mover = time.monotonic()
        for xid in ventanas:
            v = Wnck.Window.get(xid)                       # None si ya no existe
            if v is None:
                continue
            try:
                v.move_to_workspace(ws[j])
            except Exception:
                pass
        self.destello = (j, time.monotonic())
        GLib.timeout_add(60, lambda: self.abierto and self.queue_draw() and False)
        GLib.timeout_add(250, lambda: self.abierto and self.queue_draw() and False)

    def on_motion(self, w, e):
        a = self.arrastre
        if a is not None:
            a["x"], a["y"] = e.x, e.y
            if not a["activo"] and math.hypot(e.x - a["x0"], e.y - a["y0"]) > 6:
                a["activo"] = True
                self.cursor("grabbing")
            if a["activo"]:
                self.queue_draw()
        i = self.tarjeta_en(e.x, e.y)
        if i is not None and i != self.sel:
            self.sel = i
            self.queue_draw()
        return True

    def on_key(self, w, e):
        k = e.keyval
        if k in (Gdk.KEY_Super_L, Gdk.KEY_Super_R):          # Super: el selector tiene el teclado (el atajo
            self.cerrar()                                   # no llegaria): cerrar y abrir el buscador
            GLib.timeout_add(60, lambda: subprocess.Popen(["rofi", "-show", "combi"], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) and False)
        elif k == Gdk.KEY_Escape:
            self.cerrar()
        elif k in (Gdk.KEY_Left, Gdk.KEY_Up):
            self.mover(-1)
        elif k in (Gdk.KEY_Right, Gdk.KEY_Down, Gdk.KEY_Tab):
            self.mover(1)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space):
            self.ir(self.sel)
        else:
            c = Gdk.keyval_to_unicode(k)
            if c and chr(c).isdigit() and chr(c) != "0":
                self.ir(int(chr(c)) - 1)
        return True

    # ---------- dibujo ----------
    @staticmethod
    def arco(cr, x, y, w, h, m=0.0):
        """Silueta de la carta: rectangulo redondeado."""
        rounded_rect(cr, x + m, y + m, w - 2 * m, h - 2 * m, max(2, RADIO_CARTA - m))

    @staticmethod
    def apps(vs):
        """Una entrada por app (la ventana de mas arriba de cada una)."""
        vistas, r = set(), []
        for v in vs:
            k = v.get_class_group_name()
            if k not in vistas:
                vistas.add(k)
                r.append(v)
        return r

    @staticmethod
    def nombre(v):
        n = (v.get_class_group_name() or v.get_name() or "").split(".")[-1]
        return n.replace("-", " ").upper()

    # --- animacion: niveles de elevacion (suaves) y aparicion escalonada
    def animar(self, ahora):
        dt = 0.016 if self.t_dibujo is None else max(0.0, min(0.1, ahora - self.t_dibujo))
        self.t_dibujo = ahora
        f = 1 - math.exp(-dt / ANIM_TAU)
        quieto = True
        for i in range(len(self.espacios())):
            obj = 1.0 if i == self.sel else 0.0
            v = self.lev.get(i, obj)
            v += (obj - v) * f
            if abs(obj - v) < 0.005:
                v = obj
            else:
                quieto = False
            self.lev[i] = v
        n = len(self.espacios())
        if ahora - self.t_abierto < ANIM_APARECE + ANIM_ESCALON * n:
            quieto = False
        if self.destello and ahora - self.destello[1] < 0.5:
            quieto = False
        if not quieto and not self.tic:
            self.tic = True
            GLib.timeout_add(16, self._tic)

    def _tic(self):
        self.tic = False
        if self.abierto:
            self.queue_draw()
        return False

    def aparicion(self, i, ahora):
        t = (ahora - self.t_abierto - i * ANIM_ESCALON) / ANIM_APARECE
        t = max(0.0, min(1.0, t))
        return 1 - (1 - t) ** 3                          # ease-out

    # --- piezas
    def sombra(self, cr, x, y, lev):
        n = 8 + int(4 * lev)
        a = 0.035 + 0.025 * lev
        dy = E(5) + E(4) * lev
        for k in range(1, n + 1):
            rounded_rect(cr, x - k, y - k + dy, CARD_W + 2 * k, CARD_H + 2 * k, RADIO_CARTA + k)
            cr.set_source_rgba(0, 0, 0, a)
            cr.fill()

    def halo(self, cr, x, y, fuerza):
        r = E(26)
        k = int(r)
        while k > 0:
            rounded_rect(cr, x - k, y - k, CARD_W + 2 * k, CARD_H + 2 * k, RADIO_CARTA + k)
            cr.set_source_rgba(*ORO_V, 0.5 * (1 - k / r) ** 2 * 0.12 * fuerza)
            cr.fill()
            k -= 2

    def luz_arena(self, cr, x, y, alfa):
        cx, cy = x + CARD_W / 2, y + CARD_H + E(10)
        cr.save()
        cr.translate(cx, cy)
        cr.scale(1, 0.28)
        g = cairo.RadialGradient(0, 0, 0, 0, 0, CARD_W * 0.75)
        g.add_color_stop_rgba(0, *NAR, 0.65 * alfa)
        g.add_color_stop_rgba(0.5, *NAR, 0.2 * alfa)
        g.add_color_stop_rgba(1, *NAR, 0)
        cr.set_source(g)
        cr.arc(0, 0, CARD_W * 0.75, 0, 2 * math.pi)
        cr.fill()
        cr.restore()

    def cristal(self, cr, x, y, m0):
        """Cristal esmerilado dentro de la silueta (ya transformada). La foto de detras se pinta
        con la matriz original m0: no se escala con la carta, queda alineada con lo de detras."""
        self.arco(cr, x, y, CARD_W, CARD_H)
        cr.save()
        cr.clip()
        cr.save()
        cr.set_matrix(m0)
        if self.fondo:
            sup, k = self.fondo
            cr.scale(1 / k, 1 / k)
            cr.set_source_surface(sup, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
        cr.restore()
        cr.set_source_rgba(0, 0, 0, 0.45)
        cr.paint()
        cr.restore()

    def reflejo(self, cr, x, y, fuerza):
        cr.save()
        self.arco(cr, x, y, CARD_W, CARD_H)
        cr.clip()
        g = cairo.LinearGradient(x, y, x + CARD_W * 0.7, y + CARD_H)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.30 * fuerza)
        g.add_color_stop_rgba(0.35, 1, 1, 1, 0.07 * fuerza)
        g.add_color_stop_rgba(0.36, 1, 1, 1, 0)
        cr.set_source(g)
        cr.paint()
        cr.restore()

    def borde_luz(self, cr, x, y, col, top, bot, lw):
        """Canto de cristal: el borde brilla arriba y se apaga hacia abajo."""
        self.arco(cr, x, y, CARD_W, CARD_H, 0.75)
        g = cairo.LinearGradient(0, y, 0, y + CARD_H)
        g.add_color_stop_rgba(0, *col, top)
        g.add_color_stop_rgba(0.5, *col, (top + bot) / 2 * 0.8)
        g.add_color_stop_rgba(1, *col, bot)
        cr.set_source(g)
        cr.set_line_width(lw)
        cr.stroke()

    def iconos(self, cr, x, y, i, alfa):
        vs = self.ventanas(i)
        apps = self.apps(vs)
        cx, cy = x + CARD_W / 2, y + CARD_H / 2
        if not apps:
            cr.new_path()
            cr.arc(cx, cy, E(3), 0, 2 * math.pi)
            cr.set_source_rgba(*ARENA_SEC, 0.55 * alfa)
            cr.set_line_width(1)
            cr.stroke()
            return
        extra = len(apps) - MAX_ICONOS
        mostrar = apps[:MAX_ICONOS - 1] if extra > 0 else apps
        n = len(mostrar) + (1 if extra > 0 else 0)
        paso = ICONO + E(8)
        pos = {1: [(0, 0)], 2: [(-.5, 0), (.5, 0)], 3: [(-.5, -.5), (.5, -.5), (0, .5)],
               4: [(-.5, -.5), (.5, -.5), (-.5, .5), (.5, .5)]}[n]
        a = self.arrastre
        for (dx, dy), v in zip(pos, mostrar):
            pb = icono(v, ICONO)
            clase = v.get_class_group_name()
            ix, iy = cx + dx * paso - ICONO / 2, cy + dy * paso - ICONO / 2
            arrastrado = a is not None and a["activo"] and a["i"] == i and a["clase"] == clase
            if pb is not None:
                Gdk.cairo_set_source_pixbuf(cr, pb, ix, iy)
                cr.paint_with_alpha(alfa * (0.25 if arrastrado else 1.0))
            m = E(4)                                       # zona de agarre (en coordenadas de la ventana)
            x0, y0 = cr.user_to_device(ix - m, iy - m)
            x1, y1 = cr.user_to_device(ix + ICONO + m, iy + ICONO + m)
            grupo = [w.get_xid() for w in vs if w.get_class_group_name() == clase]   # xids: no guardar
            # objetos Wnck.Window (si la ventana se cierra, soltar la referencia luego rompe GLib)
            self.zonas.append((i, x0, y0, x1, y1, clase, grupo, pb))
        if extra > 0:
            dx, dy = pos[-1]
            texto(cr, f"+{extra + 1}", cx + dx * paso, cy + dy * paso - E(8), E(12), ARENA_SEC,
                  centro=True, weight=800, alpha=alfa)

    def carta(self, cr, i, act, m0, ahora):
        x, y = self.carta_xy(i)
        sel, es_act = i == self.sel, i == act
        lev = self.lev.get(i, 0.0)
        ap = self.aparicion(i, ahora)
        if ap <= 0:
            return
        cr.push_group()
        cr.save()
        cx, cy = x + CARD_W / 2, y + CARD_H / 2
        esc = 1 + ELEVA_ESCALA * lev
        cr.translate(cx, cy - ELEVA_SUBE * lev + E(10) * (1 - ap))   # sube al aparecer
        cr.scale(esc, esc)
        cr.translate(-cx, -cy)

        if es_act:
            self.luz_arena(cr, x, y, 1.0)
        if not es_act:                                   # halo solo si eliges otro escritorio
            self.halo(cr, x, y, lev)
        self.sombra(cr, x, y, lev)
        self.cristal(cr, x, y, m0)
        cr.save()
        self.arco(cr, x, y, CARD_W, CARD_H)
        cr.clip()
        hl = cairo.LinearGradient(x + RADIO_CARTA, 0, x + CARD_W - RADIO_CARTA, 0)   # linea de luz
        hl.add_color_stop_rgba(0, 1, 1, 1, 0)
        hl.add_color_stop_rgba(0.5, 1, 1, 1, 0.16)
        hl.add_color_stop_rgba(1, 1, 1, 1, 0)
        cr.set_source(hl)
        cr.rectangle(x + RADIO_CARTA, y + 1, CARD_W - 2 * RADIO_CARTA, 1)
        cr.fill()
        cr.set_source_rgba(1, 1, 1, 0.12 * lev)          # aclarado de la elegida
        cr.paint()
        if es_act:                                       # resplandor naranja del actual
            g = cairo.RadialGradient(cx, y + CARD_H * 0.4, 0, cx, y + CARD_H * 0.4, CARD_H * 0.6)
            g.add_color_stop_rgba(0, *NAR, 0.30)
            g.add_color_stop_rgba(1, *NAR, 0)
            cr.set_source(g)
            cr.paint()
        cr.restore()
        self.reflejo(cr, x, y, lev)

        if es_act:
            self.borde_luz(cr, x, y, ORO, 0.95, 0.30, 2)
        elif lev > 0.01:
            self.borde_luz(cr, x, y, CREMA, 0.45 + 0.5 * lev, 0.08 + 0.17 * lev, 1 + 0.5 * lev)
        else:
            self.borde_luz(cr, x, y, ORO, 0.45, 0.08, 1)
        self.arco(cr, x, y, CARD_W, CARD_H, E(5))       # filete interior grabado
        cr.set_source_rgba(*ORO, 0.22)
        cr.set_line_width(0.8)
        cr.stroke()
        if self.destello and self.destello[0] == i:      # acaba de recibir ventanas
            t = (ahora - self.destello[1]) / 0.5
            if t < 1:
                self.arco(cr, x, y, CARD_W, CARD_H)
                cr.set_source_rgba(*ORO_V, 0.35 * (1 - t))
                cr.fill()
                self.arco(cr, x, y, CARD_W, CARD_H, 0.75)
                cr.set_source_rgba(*ORO_V, 0.95 * (1 - t))
                cr.set_line_width(2.5)
                cr.stroke()

        self.iconos(cr, x, y, i, 0.72 + 0.28 * max(lev, 1.0 if es_act else 0.0))
        apagar = 0.30 * (1 - lev) * (0 if es_act else 1)
        if apagar > 0.005:                               # las no elegidas se apagan
            self.arco(cr, x, y, CARD_W, CARD_H)
            cr.set_source_rgba(0, 0, 0, apagar)
            cr.fill()
        cr.restore()
        cr.pop_group_to_source()
        cr.paint_with_alpha(ap)

    def on_draw(self, widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.set_antialias(cairo.ANTIALIAS_BEST)
        ahora = time.monotonic()
        self.animar(ahora)
        m0 = cr.get_matrix()
        act = self.actual()
        n = len(self.espacios())
        orden = sorted(range(n), key=lambda i: self.lev.get(i, 0.0))   # la mas elevada, encima
        self.zonas = []
        for i in orden:
            self.carta(cr, i, act, m0, ahora)
        a = self.arrastre
        if a and a["activo"] and a["pb"] is not None:    # el icono va pegado al puntero
            s = ICONO * 1.25
            g = cairo.RadialGradient(a["x"], a["y"] + E(6), 0, a["x"], a["y"] + E(6), s * 0.9)
            g.add_color_stop_rgba(0, 0, 0, 0, 0.45)
            g.add_color_stop_rgba(1, 0, 0, 0, 0)
            cr.set_source(g)
            cr.arc(a["x"], a["y"] + E(6), s * 0.9, 0, 2 * math.pi)
            cr.fill()
            cr.save()
            cr.translate(a["x"] - s / 2, a["y"] - s / 2)
            cr.scale(s / a["pb"].get_width(), s / a["pb"].get_height())
            Gdk.cairo_set_source_pixbuf(cr, a["pb"], 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.restore()
        return False

    def salir(self):
        if self.proc is not None:
            self.proc.terminate()
        Gtk.main_quit()
        return False


def main():
    try:
        pid = int(open(PID).read())
        if "selector_escritorios" in open(f"/proc/{pid}/cmdline").read():
            if "--abrir" in sys.argv:
                os.kill(pid, signal.SIGUSR1)
            sys.exit(0)
    except (OSError, ValueError):
        pass
    open(PID, "w").write(str(os.getpid()))
    Selector()
    Gtk.main()


if __name__ == "__main__":
    main()
