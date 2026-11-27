"""Piezas del estilo "B · CARTEL" de los desplegables de la barra: la misma estetica que
los widgets del escritorio (crema/arena, rotulos en mayusculas espaciadas, numeros
Dune con resplandor, separadores horizonte, naranja solo para lo activo).
Todo se dibuja con cairo en unidades logicas (se escala por menulib.SCALE)."""
import math, sys
import cairo
sys.path.insert(0, "@HOME@/.config/escritorio")
import dunedig
from menulib import Gtk, Gdk, GLib, Pango, PangoCairo, SCALE, S
try:
    from PIL import Image, ImageFilter
except ImportError:
    Image = None

CREMA = (0.988, 0.949, 0.851)
ARENA = (0.976, 0.886, 0.741)
ARENA_SEC = (0.80, 0.72, 0.61)
ARENA_GLOW = (0.953, 0.812, 0.635)
NAR = (0.980, 0.675, 0.286)      # oro Dune #faac49 (antes naranja #ff6a00)
NAR2 = (1.0, 0.78, 0.42)          # oro claro #ffc76b (antes #ff9938)
ROJO = (1.0, 0.27, 0.23)
FONT = "Overpass"
ICONOS = "Phosphor-Fill"
PAD = 8                      # margen interior de las filas (el cuerpo ya tiene 14)

IC = dict(wifi=0xe4ea, wifix=0xe4f2, bt=0xe0da, spk=0xe44a, spkx=0xe45a, moon=0xe330,
          power=0xe3da, out=0xe42a, rest=0xe036, lock=0xe308, plus=0xe3d4, music=0xe33e,
          sol=0xe472)

FOPT = cairo.FontOptions()
FOPT.set_antialias(cairo.ANTIALIAS_GRAY)
FOPT.set_hint_style(cairo.HINT_STYLE_SLIGHT)


# ---------------- texto ----------------
def _layout(cr, s, size, weight, fam, espacio, ancho=None):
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
    if ancho:
        lay.set_width(int(ancho * Pango.SCALE))
        lay.set_ellipsize(Pango.EllipsizeMode.END)
    return lay


def texto(cr, s, x, cy, size, weight=400, color=CREMA, align="l", espacio=0, alpha=1.0, fam=FONT, ancho=None):
    """Texto centrado en vertical en cy por la tinta. Devuelve el ancho."""
    lay = _layout(cr, s, size, weight, fam, espacio, ancho)
    ink, logi = lay.get_pixel_extents()
    w = logi.width - espacio
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    cr.move_to(x, cy - ink.y - ink.height / 2)
    cr.set_source_rgba(*color[:3], alpha)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()
    return w


def rotulo(cr, s, x, cy, size=10.5, color=ARENA_SEC, align="l", alpha=1.0, espacio=1.6):
    return texto(cr, s, x, cy, size, 700, color, align, espacio, alpha)


def icono(cr, cp, x, cy, size, color=ARENA, align="c", alpha=1.0):
    return texto(cr, chr(cp), x, cy, size, 400, color, align, 0, alpha, ICONOS)


# ---------------- numero Dune ----------------
_BRILLOS = {}


def _brillo(cr, txt, x, y, H, esp, t):
    m = cr.get_matrix()
    sc = math.hypot(m.xx, m.yx)
    dx, dy = cr.user_to_device(x, y)
    clave = (txt, H, esp, t, round(sc, 3), round(dx, 1), round(dy, 1))
    if clave not in _BRILLOS:
        pad = int(H * sc * 0.9) + 8          # que el difuminado llegue a 0 antes del borde (si no, se ve un recuadro)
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
        if len(_BRILLOS) > 48:
            _BRILLOS.clear()
        _BRILLOS[clave] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, pw, ph, pw), ix, iy, buf)
    return _BRILLOS[clave][:3]


def ancho_num(txt, H, esp=0.30):
    return dunedig.ancho(txt, H, esp)


def numero(cr, txt, x, y, H, align="l", esp=0.30, brillo=True, alpha=1.0, color=None):
    """Numero con la tipografia del reloj cartel (y = parte de arriba). Devuelve el ancho."""
    t = max(1.15, dunedig.P["T"] * H)
    w = dunedig.ancho(txt, H, esp)
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    if brillo and Image is not None:
        surf, ix, iy = _brillo(cr, txt, x, y, H, esp, t)
        cr.save()
        cr.identity_matrix()
        cr.set_source_rgba(*ARENA_GLOW, 0.55 * alpha)
        cr.mask_surface(surf, ix, iy)
        cr.restore()
    if color is not None:
        cr.set_source_rgba(*color[:3], alpha)
    else:
        gr = cairo.LinearGradient(0, y, 0, y + H)
        gr.add_color_stop_rgba(0, 0.996, 0.980, 0.941, alpha)
        gr.add_color_stop_rgba(0.45, *CREMA, alpha)
        gr.add_color_stop_rgba(1, 0.945, 0.816, 0.651, alpha)
        cr.set_source(gr)
    dunedig.dibujar(cr, txt, x, y, H, esp, t)
    return w


# ---------------- formas ----------------
def redondo(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def horizonte(cr, x0, x1, y, alpha=0.55):
    lg = cairo.LinearGradient(x0, 0, x1, 0)
    lg.add_color_stop_rgba(0, *ARENA, 0)
    lg.add_color_stop_rgba(0.5, *ARENA, alpha)
    lg.add_color_stop_rgba(1, *ARENA, 0)
    cr.set_source(lg)
    cr.rectangle(x0, y, x1 - x0, 1)
    cr.fill()


def halo(cr, x, y, r, col=NAR, a=0.35, n=7):
    for i in range(n):
        cr.arc(x, y, r + i * 2.2, 0, 2 * math.pi)
        cr.set_source_rgba(*col, a / n * (1 - i / n) * 2.2)
        cr.fill()


def seleccion(cr, w, h, a=1.0, p=0.0):
    """Fila bajo el raton / teclado: arena tenue + rayita naranja a la izquierda.
    a = nivel de resaltado 0-1 (animado), p = nivel de pulsacion 0-1 (mas lleno y la raya entera)."""
    if a <= 0.01 and p <= 0.01:
        return
    redondo(cr, 0, 0, w, h, 10)
    cr.set_source_rgba(*ARENA, 0.07 * a + 0.07 * p)
    cr.fill()
    bh = max(2, (h - 16) * (0.35 + 0.65 * a) + 12 * p)
    cr.rectangle(0, (h - bh) / 2, 2 + p, bh)
    cr.set_source_rgba(*NAR, 0.9 * max(a, p))
    cr.fill()


def mezcla(c1, c2, t):
    """Color entre c1 y c2 (t 0-1)."""
    return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(3))


def suave(t):
    return t * t * (3 - 2 * t)


class Animado:
    """Niveles 0-1 que persiguen un objetivo con el reloj de fotogramas de GTK (60 fps,
    sin timeouts). widget.nivel_hacia(nombre, objetivo, ms) y widget.nivel(nombre)."""
    def _anim_init(self):
        self._niv, self._obj, self._vel, self._tick = {}, {}, {}, None

    def nivel(self, k):
        return suave(self._niv.get(k, 0.0))

    def nivel_hacia(self, k, obj, ms_sube=110, ms_baja=170):
        if k not in self._niv:
            self._niv[k] = obj if obj == 0 else 0.0
        self._obj[k] = obj
        self._vel[k] = (ms_sube, ms_baja)
        if self._niv[k] != obj and self._tick is None:
            self._t_prev = None
            self._tick = self.add_tick_callback(self._paso)

    def _paso(self, w, reloj):
        t = reloj.get_frame_time() / 1e6
        dt = 0.016 if self._t_prev is None else min(0.05, t - self._t_prev)
        self._t_prev = t
        vivo = False
        for k, obj in self._obj.items():
            v = self._niv.get(k, 0.0)
            if v == obj:
                continue
            ms = self._vel[k][0] if obj > v else self._vel[k][1]
            d = dt * 1000 / ms
            v = min(obj, v + d) if obj > v else max(obj, v - d)
            self._niv[k] = v
            vivo = vivo or v != obj
        self.queue_draw()
        if not vivo:
            self._tick = None
            return False
        return True


MANO = None


def cursor_mano(widget):
    """Puntero de mano sobre lo que se puede pulsar."""
    global MANO

    def real(w):
        global MANO
        if MANO is None:
            MANO = Gdk.Cursor.new_from_name(w.get_display(), "pointer")
        win = w.get_window()
        if win:
            win.set_cursor(MANO)
    widget.connect("realize", real)


def barras(cr, x, cy, sig, h=11):
    n = 0 if sig <= 0 else 1 + (sig >= 25) + (sig >= 50) + (sig >= 75)
    y = cy - h / 2
    for i in range(4):
        bh = h * (0.35 + 0.65 * i / 3)
        redondo(cr, x + i * 5, y + h - bh, 2.4, bh, 1.2)
        cr.set_source_rgba(*CREMA, .9 if i < n else .18)
        cr.fill()


def barra_bateria(cr, x0, x1, cy, frac, baja=False):
    redondo(cr, x0, cy - 2, x1 - x0, 4, 2)
    cr.set_source_rgba(*ARENA, .16)
    cr.fill()
    g = cairo.LinearGradient(x0, 0, x1, 0)
    if baja:
        g.add_color_stop_rgb(0, *ROJO); g.add_color_stop_rgb(1, *ROJO)
    else:
        g.add_color_stop_rgb(0, *ARENA); g.add_color_stop_rgb(1, *NAR)
    redondo(cr, x0, cy - 2, max(4, (x1 - x0) * frac), 4, 2)
    cr.set_source(g)
    cr.fill()


# ---------------- widgets GTK ----------------
class Dibujo(Animado, Gtk.DrawingArea):
    """Zona pintada a mano de alto logico fijo. fn(cr, ancho_logico, alto_logico, widget).
    Dentro de fn: d.sel() (bool), d.a() = resaltado animado 0-1, d.p() = pulsacion animada 0-1."""
    def __init__(self, alto, fn, ancho=-1, escala=1.0):
        super().__init__()
        self._anim_init()
        self.alto, self.fn = alto, fn
        self.escala = escala                    # zoom propio de este dibujo (sobre SCALE)
        self.set_size_request(S(ancho * escala) if ancho > 0 else -1, S(alto * escala))
        self.connect("draw", self._draw)
        self.connect("size-allocate", self._clip)

    def _clip(self, w, a):
        """Deja pintar 30 px fuera del rectangulo: el resplandor de los numeros no se corta
        (GTK recorta cada widget a su sitio y se veia un recuadro)."""
        r = Gdk.Rectangle()
        r.x, r.y, r.width, r.height = a.x - S(30), a.y - S(30), a.width + 2 * S(30), a.height + 2 * S(30)
        self.set_clip(r)

    def sel(self):
        return self.get_style_context().has_class("sel")

    def a(self):
        return self.nivel("sel")

    def p(self):
        return self.nivel("pul")

    def armar(self, ms):
        """Doble clic pendiente: 'arm' salta a 1 y se vacia en ms (cuenta atras visible)."""
        self._niv["arm"] = 1.0
        self.nivel_hacia("arm", 0.0, 1, ms)

    def desarmar(self):
        self.nivel_hacia("arm", 0.0, 1, 90)

    def arm(self):
        return self._niv.get("arm", 0.0)

    def _draw(self, w, cr):
        ctx = self.get_style_context()
        self.nivel_hacia("sel", 1.0 if ctx.has_class("sel") else 0.0)
        self.nivel_hacia("pul", 1.0 if ctx.has_class("pulsado") else 0.0, 45, 220)
        dx = getattr(self, "dx", 0.0)           # arrastre lateral (borrar deslizando)
        if dx:
            cr.push_group()
            cr.translate(dx, 0)
        k = SCALE * self.escala
        cr.scale(k, k)
        self.fn(cr, self.get_allocated_width() / k, self.get_allocated_height() / k, self)
        if dx:
            cr.pop_group_to_source()
            cr.paint_with_alpha(max(0.0, 1 - abs(dx) / (self.get_allocated_width() * .8)))
        return False


def cabecera(titulo, interruptor=None):
    """Titulo en mayusculas espaciadas + interruptor opcional a la derecha."""
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    t = Dibujo(30, lambda cr, w, h, d: rotulo(cr, titulo, 2, h / 2, 13, ARENA, espacio=3))
    box.pack_start(t, True, True, 0)
    if interruptor is not None:
        box.pack_end(interruptor, False, False, 0)
    return box


def separador():
    return Dibujo(9, lambda cr, w, h, d: horizonte(cr, 0, w, 4))


class Interruptor(Animado, Gtk.DrawingArea):
    """Interruptor: naranja con brillo encendido, contorno arena apagado.
    Tacto: al pulsar la bola se estira (como al apretar), cambia al soltar; el raton encima
    aviva el contorno; todo animado con el reloj de fotogramas."""
    W, H, M = 38, 20, 7

    def __init__(self, on, cb):
        super().__init__()
        self._anim_init()
        self.on, self.cb = bool(on), cb
        self._niv["on"] = 1.0 if self.on else 0.0
        self._obj["on"], self._vel["on"] = self._niv["on"], (200, 200)
        self.dentro = False
        self.set_size_request(S(self.W + 2 * self.M), S(self.H + 2 * self.M))
        self.set_valign(Gtk.Align.CENTER)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("enter-notify-event", lambda *a: self._hov(True))
        self.connect("leave-notify-event", lambda *a: self._hov(False))
        cursor_mano(self)

    def _hov(self, v):
        self.dentro = v
        self.nivel_hacia("hov", 1.0 if v else 0.0)
        if not v:
            self.nivel_hacia("pul", 0.0, 60, 160)
        return False

    def on_press(self, w, e):
        if e.button == 1 and e.type == Gdk.EventType.BUTTON_PRESS:
            self.nivel_hacia("pul", 1.0, 60, 160)
        return True

    def on_release(self, w, e):
        if e.button != 1:
            return True
        self.nivel_hacia("pul", 0.0, 60, 160)
        if self.dentro:
            self.on = not self.on
            self.nivel_hacia("on", 1.0 if self.on else 0.0, 200, 200)
            self.cb(self.on)
        return True

    def on_draw(self, w, cr):
        cr.scale(SCALE, SCALE)
        W, H = self.W, self.H
        t, hv, pu = self.nivel("on"), self.nivel("hov"), self.nivel("pul")
        x, y, r = self.M, self.M, self.H / 2
        estira = 7 * pu                                  # la bola se alarga al apretar
        kr = (r - 3) * t + (r - 4) * (1 - t)
        kx0 = x + r + t * (W - H - estira)              # extremo izquierdo de la bola
        kx = kx0 + estira / 2
        if t > 0:
            halo(cr, kx, y + r, r, NAR, (.25 + .12 * hv) * t, 5)
            g = cairo.LinearGradient(x, 0, x + W, 0)
            g.add_color_stop_rgba(0, *NAR2, t); g.add_color_stop_rgba(1, *NAR, t)
            redondo(cr, x, y, W, H, r); cr.set_source(g); cr.fill()
        redondo(cr, x + .5, y + .5, W - 1, H - 1, r - .5)
        cr.set_source_rgba(*ARENA, (.30 + .25 * hv) * (1 - t)); cr.set_line_width(1); cr.stroke()
        c = mezcla(ARENA_SEC, CREMA, max(t, .5 * hv))
        redondo(cr, kx0 - kr, y + r - kr, 2 * kr + estira, 2 * kr, kr)
        cr.set_source_rgb(*c); cr.fill()
        return False


class Deslizador(Animado, Gtk.DrawingArea):
    """Volumen: 'regla' (marcas cada 10 %) o 'fino' (pastilla). cb(valor 0-100) al moverlo.
    Tacto: la bola crece con el raton encima y mas al arrastrar; un clic lejos desliza
    la bola hasta alli (el valor se aplica al momento); la rueda va de 5 en 5."""
    def __init__(self, valor, cb, estilo="fino", alto=22, margen=8, icono=None, nombre=None, on_icono=None):
        """estilo 'pildora' (iOS): barra gruesa de cristal que se llena de oro, con el icono
        (codigo Phosphor, GdkPixbuf o funcion que devuelve uno), el nombre y el numero dentro;
        lo que queda sobre el oro se pinta oscuro. on_icono: clic en el icono (silenciar)."""
        super().__init__()
        self.icono, self.nombre, self.on_icono = icono, nombre, on_icono
        if estilo == "pildora":
            margen = 0
        self._anim_init()
        self.valor, self.cb, self.estilo, self.m = valor, cb, estilo, margen
        self._niv["v"] = valor / 100
        self._obj["v"], self._vel["v"] = valor / 100, (170, 170)
        self.apagado = False
        self.arrastrando = False
        self.set_size_request(-1, S(alto))
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK
                        | Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("scroll-event", self.on_scroll)
        self.connect("enter-notify-event", lambda *a: self.nivel_hacia("hov", 1.0) or False)
        self.connect("leave-notify-event", lambda *a: self.nivel_hacia("hov", 0.0) or False)
        cursor_mano(self)

    def set_value(self, v):
        """Desde fuera (sondeo): desliza hasta el valor nuevo."""
        self.valor = max(0, min(100, int(v)))
        self.nivel_hacia("v", self.valor / 100, 170, 170)

    def _desde_x(self, x, animar):
        w = self.get_allocated_width() / SCALE
        f = (x / SCALE - self.m) / max(1, w - 2 * self.m)
        v = int(round(max(0, min(1, f)) * 100))
        if animar:
            self.nivel_hacia("v", v / 100, 170, 170)
        else:                                            # arrastrando: pegado al dedo
            self._niv["v"] = self._obj["v"] = v / 100
            self.queue_draw()
        if v != self.valor:
            self.valor = v
            self.cb(v)

    def on_press(self, w, e):
        if e.button == 1 and self.estilo == "pildora" and self.on_icono \
                and e.x / SCALE < self.get_allocated_height() / SCALE:
            self.on_icono()
            return True
        if e.button == 1:
            self.arrastrando = True
            self.nivel_hacia("drag", 1.0, 70, 200)
            self._desde_x(e.x, True)
        return True

    def on_release(self, w, e):
        self.arrastrando = False
        self.nivel_hacia("drag", 0.0, 70, 200)
        return True

    def on_motion(self, w, e):
        if self.arrastrando:
            self._desde_x(e.x, False)
        return True

    def on_scroll(self, w, e):
        d = {Gdk.ScrollDirection.UP: 5, Gdk.ScrollDirection.RIGHT: 5,
             Gdk.ScrollDirection.DOWN: -5, Gdk.ScrollDirection.LEFT: -5}.get(e.direction, 0)
        if e.direction == Gdk.ScrollDirection.SMOOTH:
            d = -5 if e.delta_y > 0 else 5
        if d:
            self.valor = max(0, min(100, self.valor + d))
            self.nivel_hacia("v", self.valor / 100, 110, 110)
            self.cb(self.valor)
        return True

    def on_draw(self, w, cr):
        cr.scale(SCALE, SCALE)
        W, H = self.get_allocated_width() / SCALE, self.get_allocated_height() / SCALE
        x0, x1, y = self.m, W - self.m, H / 2
        frac = self._niv.get("v", 0)
        xk = x0 + (x1 - x0) * frac
        hv, dr = self.nivel("hov"), self.nivel("drag")
        gris = (0.55, 0.52, 0.48)
        act = gris if self.apagado else NAR
        act2 = gris if self.apagado else NAR2
        if self.estilo == "pildora":
            self._pildora(cr, W, H, frac, hv, dr)
            return False
        if self.estilo == "regla":
            for i in range(11):
                x = x0 + (x1 - x0) * i / 10
                hh = (8 if i % 5 == 0 else 5) + 2 * hv
                dentro = x <= xk + .5
                cr.rectangle(x - .5, y - hh / 2, 1, hh)
                cr.set_source_rgba(*(act2 if dentro else ARENA), .9 if dentro else .25 + .1 * hv)
                cr.fill()
            cr.rectangle(x0, y - .6 - .3 * hv, xk - x0, 1.2 + .6 * hv)
            cr.set_source_rgba(*act, .9)
            cr.fill()
        else:
            g2 = 2 + .6 * hv + .6 * dr
            redondo(cr, x0, y - g2, x1 - x0, 2 * g2, g2)
            cr.set_source_rgba(*ARENA, .16 + .06 * hv)
            cr.fill()
            g = cairo.LinearGradient(x0, 0, max(x0 + 1, xk), 0)
            g.add_color_stop_rgb(0, *act2); g.add_color_stop_rgb(1, *act)
            redondo(cr, x0, y - g2, max(2 * g2, xk - x0), 2 * g2, g2)
            cr.set_source(g)
            cr.fill()
        kr = 6.5 + 1.5 * hv + 1.5 * dr
        if not self.apagado:
            halo(cr, xk, y, kr - .5, NAR, .3 + .2 * dr, 5)
        cr.arc(xk, y, kr, 0, 2 * math.pi)
        cr.set_source_rgb(*(CREMA if not self.apagado else ARENA_SEC))
        cr.fill()
        return False


    def _pildora(self, cr, W, H, frac, hv, dr):
        r = H / 2
        xk = W * frac
        redondo(cr, 0, 0, W, H, r)
        cr.set_source_rgba(1, 1, 1, .08 + .03 * hv)
        cr.fill()
        redondo(cr, .5, .5, W - 1, H - 1, r - .5)
        cr.set_source_rgba(*ARENA, .14 + .08 * hv)
        cr.set_line_width(1)
        cr.stroke()
        if self.apagado:
            c0, c1 = (0.62, 0.59, 0.55), (0.50, 0.47, 0.43)
        else:                                   # oro Dune; al arrastrar se aclara
            c0 = mezcla(PIL_ORO_V, CREMA, .35 * dr)
            c1 = mezcla(PIL_ORO, PIL_ORO_V, .45 * dr)
        cr.save()
        redondo(cr, 0, 0, W, H, r)
        cr.clip()
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, *c0); g.add_color_stop_rgb(1, *c1)
        cr.rectangle(0, 0, xk, H)
        cr.set_source(g)
        cr.fill()
        cr.restore()
        ic = self.icono() if callable(self.icono) else self.icono
        nom = self.nombre() if callable(self.nombre) else self.nombre
        fs = max(11.0, H * .40)                 # tamaño del nombre y del numero
        for dentro in (True, False):            # dos pasadas: oscuro sobre el oro, claro sobre el cristal
            cr.save()
            redondo(cr, 0, 0, W, H, r)
            cr.clip()
            if dentro:
                cr.rectangle(0, 0, xk, H)
            else:
                cr.rectangle(xk, 0, W - xk, H)
            cr.clip()
            col = (0.11, 0.06, 0.02) if dentro else CREMA
            x = H * .58
            if isinstance(ic, int):
                icono(cr, ic, x, H / 2, H * .50, col if dentro else (ARENA if self.apagado else PIL_ORO))
            elif ic is not None and dentro:     # icono de la aplicacion (una sola vez)
                pass
            if nom:
                texto(cr, nom, H * 1.05, H / 2, fs, 600, col, alpha=.95 if dentro else .9,
                      ancho=W - H * 1.05 - 52)
            numero(cr, str(self.valor), W - H * .45, H / 2 - fs * .55, fs * 1.1, align="r", brillo=False, color=col)
            cr.restore()
        if ic is not None and not isinstance(ic, int):  # GdkPixbuf
            cr.save()
            sz = H * .58
            cr.translate(H * .58 - sz / 2, H / 2 - sz / 2)
            cr.scale(sz / ic.get_width(), sz / ic.get_height())
            Gdk.cairo_set_source_pixbuf(cr, ic, 0, 0)
            cr.paint_with_alpha(.45 if self.apagado else 1)
            cr.restore()


PIL_ORO = (0.980, 0.675, 0.286)       # oro Dune #faac49 (= barra)
PIL_ORO_V = (1.0, 0.80, 0.45)

# ---------------- numeros del sistema (Overpass) con acabado de cartel ----------------
_CIFRAS = {}
ORO = (1.0, 0.80, 0.45)          # numero de hoy (el del widget de la luna)
ORO2 = (0.980, 0.675, 0.286)     # caja de hoy: oro Dune (antes #ff9933)


def cifra(cr, s, x, y, size, weight=300, align="l", color=None, brillo=True, alpha=1.0):
    """Numero en Overpass con cifras tabulares; y = parte de arriba de la TINTA.
    color=None: degradado crema -> arena como los numeros de los widgets.
    brillo: resplandor difuminado (cacheado por texto/posicion). Devuelve el ancho de tinta."""
    lay = PangoCairo.create_layout(cr)
    PangoCairo.context_set_font_options(lay.get_context(), FOPT)
    fd = Pango.FontDescription(FONT)
    fd.set_absolute_size(size * Pango.SCALE)
    fd.set_weight(weight)
    lay.set_font_description(fd)
    lay.set_text(s, -1)
    at = Pango.AttrList()
    at.insert(Pango.attr_font_features_new("tnum=1"))
    lay.set_attributes(at)
    ink, _ = lay.get_pixel_extents()
    w = ink.width
    if align == "c":
        x -= w / 2
    elif align == "r":
        x -= w
    ox, oy = x - ink.x, y - ink.y
    if brillo and Image is not None:
        m = cr.get_matrix()
        sc = math.hypot(m.xx, m.yx)
        dx, dy = cr.user_to_device(ox, oy)
        clave = (s, size, weight, round(sc, 3), round(dx, 1), round(dy, 1))
        if clave not in _CIFRAS:
            pad = int(size * sc * 0.8) + 8
            ix, iy = math.floor(dx + ink.x * sc) - pad, math.floor(dy + ink.y * sc) - pad
            pw = (int(ink.width * sc) + 2 * pad + 3) & ~3
            ph = int(ink.height * sc) + 2 * pad
            sf = cairo.ImageSurface(cairo.FORMAT_A8, pw, ph)
            c = cairo.Context(sf)
            c.translate(dx - ix, dy - iy)
            c.scale(sc, sc)
            l2 = PangoCairo.create_layout(c)
            PangoCairo.context_set_font_options(l2.get_context(), FOPT)
            l2.set_font_description(fd)
            l2.set_text(s, -1)
            l2.set_attributes(at)
            PangoCairo.show_layout(c, l2)
            sf.flush()
            mk = Image.frombuffer("L", (pw, ph), bytes(sf.get_data()), "raw", "L", sf.get_stride(), 1)
            r = size * sc * 0.75
            g = Image.blend(mk.filter(ImageFilter.GaussianBlur(max(1.5, r * 0.05))),
                            mk.filter(ImageFilter.GaussianBlur(max(3, r * 0.22))), 0.5).point(lambda v: min(255, v * 2))
            buf = bytearray(g.tobytes())
            if len(_CIFRAS) > 96:
                _CIFRAS.clear()
            _CIFRAS[clave] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, pw, ph, pw), ix, iy, buf)
        sf, ix, iy, _ = _CIFRAS[clave]
        cr.save()
        cr.identity_matrix()
        cr.set_source_rgba(*(color or ARENA_GLOW), 0.5 * alpha)
        cr.mask_surface(sf, ix, iy)
        cr.restore()
    if color:
        cr.set_source_rgba(*color, alpha)
    else:
        gr = cairo.LinearGradient(0, y, 0, y + max(1, ink.height))
        gr.add_color_stop_rgba(0, 0.996, 0.980, 0.941, alpha)
        gr.add_color_stop_rgba(0.45, *CREMA, alpha)
        gr.add_color_stop_rgba(1, 0.945, 0.816, 0.651, alpha)
        cr.set_source(gr)
    cr.move_to(ox, oy)
    PangoCairo.layout_path(cr, lay)
    cr.fill()
    return w


def caja_dorada(cr, x, y, w, h, ncx, ncy):
    """Hoy (como el dia de hoy del widget de la luna): relleno dorado que se apaga a la
    derecha, filo dorado arriba a la izquierda y resplandor detras del numero."""
    redondo(cr, x, y, w, h, 12)
    cr.save()
    cr.clip()
    g = cairo.LinearGradient(x, 0, x + w, 0)
    g.add_color_stop_rgba(0, *ORO2, 0.30); g.add_color_stop_rgba(0.45, *ORO2, 0.14); g.add_color_stop_rgba(1, *ORO2, 0.03)
    cr.rectangle(x, y, w, h); cr.set_source(g); cr.fill()
    g = cairo.LinearGradient(0, y, 0, y + h)
    g.add_color_stop_rgba(0, 1, .85, .55, .10); g.add_color_stop_rgba(.5, 1, .85, .55, 0)
    cr.rectangle(x, y, w, h); cr.set_source(g); cr.fill()
    g = cairo.RadialGradient(ncx, ncy, 1, ncx, ncy, 46)
    g.add_color_stop_rgba(0, 1.0, 0.72, 0.30, 0.50); g.add_color_stop_rgba(1, 1.0, 0.45, 0.1, 0)
    cr.arc(ncx, ncy, 46, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.restore()
    redondo(cr, x + .5, y + .5, w - 1, h - 1, 11.5)
    g = cairo.LinearGradient(x, y, x + w, y + h)
    g.add_color_stop_rgba(0, *ORO, .75); g.add_color_stop_rgba(.55, *ORO, .18); g.add_color_stop_rgba(1, *ORO, .05)
    cr.set_source(g); cr.set_line_width(1); cr.stroke()


def vertical(cr, x, y0, y1, alpha=.4):
    lg = cairo.LinearGradient(0, y0, 0, y1)
    lg.add_color_stop_rgba(0, *ARENA, 0)
    lg.add_color_stop_rgba(0.5, *ARENA, alpha)
    lg.add_color_stop_rgba(1, *ARENA, 0)
    cr.set_source(lg)
    cr.rectangle(x, y0, 1, y1 - y0)
    cr.fill()
