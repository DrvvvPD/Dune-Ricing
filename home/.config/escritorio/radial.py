#!/usr/bin/env python3
"""Menu radial 'Astrolabio' del escritorio (clic derecho sobre el fondo).

- Un hijo (--vigia, Xlib puro por ctypes) captura el boton 3 sobre el MARCO de xfwm4 que
  envuelve la ventana de xfdesktop (sobre la propia ventana da BadAccess: xfwm4 ya lo
  tiene). xfdesktop deja de ver el clic derecho (adios a su menu). Al pulsar, el hijo suelta
  la captura y avisa al menu, que agarra raton y teclado.
- Elegir: la DIRECCION desde el centro decide (zona central = cancelar). Clic, o gesto:
  mantener el derecho, ir hacia la opcion y soltar. Teclas: flechas, Enter, 1-8, Escape.
  La tecla Windows cierra y abre el buscador.
- Ventana override-redirect siempre mapeada y aparcada fuera (sin animacion de picom);
  el esmerilado lo pinta ella (foto reducida de lo de debajo al abrir).
Reinicio: kill $(cat /tmp/radial.pid); setsid -f python3 radial.py
Prueba sin clic: kill -USR1 $(cat /tmp/radial.pid)   (abre/cierra en el puntero)
"""
import os, sys, math, time, signal, random

PIDF = "/tmp/radial.pid"


def vigia():
    import ctypes, select
    libc = ctypes.CDLL("libc.so.6")
    libc.prctl(1, signal.SIGTERM)                       # morir con el padre
    X = ctypes.cdll.LoadLibrary("libX11.so.6")
    vp, ul = ctypes.c_void_p, ctypes.c_ulong
    X.XOpenDisplay.restype = vp
    X.XDefaultRootWindow.restype = ul
    X.XDefaultRootWindow.argtypes = [vp]
    X.XInternAtom.restype = ul
    X.XInternAtom.argtypes = [vp, ctypes.c_char_p, ctypes.c_int]
    X.XGetWindowProperty.argtypes = [vp, ul, ul, ctypes.c_long, ctypes.c_long, ctypes.c_int, ul,
                                     ctypes.POINTER(ul), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ul),
                                     ctypes.POINTER(ul), ctypes.POINTER(vp)]
    X.XFree.argtypes = [vp]
    X.XGrabButton.argtypes = [vp, ctypes.c_uint, ctypes.c_uint, ul, ctypes.c_int, ctypes.c_uint,
                              ctypes.c_int, ctypes.c_int, ul, ul]
    X.XUngrabButton.argtypes = [vp, ctypes.c_uint, ctypes.c_uint, ul]
    X.XSync.argtypes = [vp, ctypes.c_int]
    X.XPending.argtypes = [vp]
    X.XNextEvent.argtypes = [vp, vp]
    X.XConnectionNumber.argtypes = [vp]
    X.XUngrabPointer.argtypes = [vp, ul]
    X.XFlush.argtypes = [vp]
    X.XSetErrorHandler.argtypes = [vp]
    X.XQueryTree.argtypes = [vp, ul, ctypes.POINTER(ul), ctypes.POINTER(ul),
                             ctypes.POINTER(ctypes.POINTER(ul)), ctypes.POINTER(ctypes.c_uint)]
    def _err(d, e):
        b = ctypes.string_at(e, 40)
        errores.append((b[32], b[33]))
        return 0
    errores = []
    ERR = ctypes.CFUNCTYPE(ctypes.c_int, vp, vp)(_err)
    X.XSetErrorHandler(ctypes.cast(ERR, vp))

    class Boton(ctypes.Structure):
        _fields_ = [("type", ctypes.c_int), ("serial", ul), ("send_event", ctypes.c_int),
                    ("display", vp), ("window", ul), ("root", ul), ("subwindow", ul), ("time", ul),
                    ("x", ctypes.c_int), ("y", ctypes.c_int), ("x_root", ctypes.c_int),
                    ("y_root", ctypes.c_int), ("state", ctypes.c_uint), ("button", ctypes.c_uint),
                    ("same_screen", ctypes.c_int)]

    class Evento(ctypes.Union):
        _fields_ = [("type", ctypes.c_int), ("b", Boton), ("pad", ctypes.c_long * 24)]

    d = X.XOpenDisplay(None)
    if not d:
        return
    raiz = X.XDefaultRootWindow(d)
    A = {n: X.XInternAtom(d, n.encode(), 0) for n in
         ("_NET_CLIENT_LIST_STACKING", "_NET_WM_WINDOW_TYPE", "_NET_WM_WINDOW_TYPE_DESKTOP", "WINDOW", "ATOM")}

    def prop(w, p, t):
        tipo, fmt, n, resto, datos = ul(), ctypes.c_int(), ul(), ul(), vp()
        if X.XGetWindowProperty(d, w, A[p], 0, 1024, 0, A[t], ctypes.byref(tipo), ctypes.byref(fmt),
                                ctypes.byref(n), ctypes.byref(resto), ctypes.byref(datos)) != 0 or not datos.value:
            return []
        v = list((ul * n.value).from_address(datos.value)) if fmt.value == 32 else []
        X.XFree(datos)
        return v

    def padre(w):
        r, p, h, n = ul(), ul(), ctypes.POINTER(ul)(), ctypes.c_uint()
        if not X.XQueryTree(d, w, ctypes.byref(r), ctypes.byref(p), ctypes.byref(h), ctypes.byref(n)):
            return None
        if h:
            X.XFree(ctypes.cast(h, vp))
        return p.value if p.value not in (0, r.value) else None

    def agarrar(w):
        """xfwm4 ya tiene el boton 3 sobre la ventana de xfdesktop (BadAccess): se pone en su
        MARCO, que esta por encima y gana. Con AnyModifier si se puede; si no, las 4
        combinaciones de BloqMayus/BloqNum."""
        for objetivo in (padre(w), w):
            if not objetivo:
                continue
            errores.clear()
            X.XGrabButton(d, 3, ANY_MOD, objetivo, 0, MASK, 1, 1, 0, 0)
            X.XSync(d, 0)
            if not errores:
                return objetivo, [ANY_MOD]
            mods = []
            for m in (0, 2, 16, 18):                      # nada, Lock, Mod2 (NumLock), ambos
                errores.clear()
                X.XGrabButton(d, 3, m, objetivo, 0, MASK, 1, 1, 0, 0)
                X.XSync(d, 0)
                if not errores:
                    mods.append(m)
            if 0 in mods:
                return objetivo, mods
            for m in mods:
                X.XUngrabButton(d, 3, m, objetivo)
        return None, []

    def escritorio():
        for w in prop(raiz, "_NET_CLIENT_LIST_STACKING", "WINDOW"):
            if A["_NET_WM_WINDOW_TYPE_DESKTOP"] in prop(w, "_NET_WM_WINDOW_TYPE", "ATOM"):
                return w
        return None

    ANY_MOD = 1 << 15
    MASK = (1 << 2) | (1 << 3)                          # ButtonPress | ButtonRelease
    actual, ultimo, objetivo, mods = None, 0.0, None, []
    ev = Evento()
    fd = X.XConnectionNumber(d)
    while True:
        if time.monotonic() - ultimo > 2:                # xfdesktop pudo reiniciarse
            ultimo = time.monotonic()
            w = escritorio()
            clave = (w, padre(w) if w else None)       # xfwm4 reiniciado = marco nuevo
            if clave != actual:
                if objetivo:
                    for m in mods:
                        X.XUngrabButton(d, 3, m, objetivo)
                objetivo, mods = agarrar(w) if w else (None, [])
                X.XSync(d, 0)
                actual = clave
                sys.stderr.write(f"vigia: escritorio {hex(w) if w else None} -> clic en "
                                 f"{hex(objetivo) if objetivo else 'NADA'} mods {mods}\n"); sys.stderr.flush()
        while X.XPending(d):
            X.XNextEvent(d, ctypes.byref(ev))
            if ev.type == 4 and ev.b.button == 3:       # ButtonPress
                # soltar ya la captura del boton: asi el menu puede agarrar el raton
                # mientras sigue pulsado (gesto: mantener, mover y soltar)
                X.XUngrabPointer(d, ev.b.time)
                X.XFlush(d)
                sys.stdout.write(f"{ev.b.x_root} {ev.b.y_root} {ev.b.time}\n")
                sys.stdout.flush()
        select.select([fd], [], [], 1.0)




if len(sys.argv) > 1 and sys.argv[1] == "--vigia":
    try:
        vigia()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    sys.exit(0)


# ======================================================================
# Menu (GTK)
# ======================================================================
import subprocess
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("Wnck", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf, GdkX11, Pango, PangoCairo, Wnck

CREMA = (0.988, 0.949, 0.851)
ARENA = (0.976, 0.886, 0.741)
ARENA_SEC = (0.80, 0.72, 0.61)
DORADO = (0xf5 / 255, 0xbb / 255, 0x4a / 255)

H = os.path.expanduser("~")
ACCIONES = [   # nombre (Dune Rise: sin tildes), detalle, icono Phosphor, orden o metodo propio
    ("NOTA", "nota rápida", 0xe34c, "nota_rapida"),
    ("DESCARGAS", "carpeta", 0xe20c, ["xdg-open", f"{H}/Descargas"]),     # gestor predeterminado (nautilus)
    ("PD", "carpeta", 0xea86, ["xdg-open", f"{H}/PD"]),
    ("CAPTURA", "zona de pantalla", 0xe10e, [f"{H}/.config/polybar/screenshot.sh"]),
    ("ORDENAR", "ventanas en mosaico", 0xe6d6, "ordenar"),
    ("PORTAPAPELES", "últimos copiados", 0xe198, "portapapeles"),
    ("DRIVE", "google drive", 0xe8f6, ["firefox", "https://drive.google.com/"]),
]
N = len(ACCIONES)

# geometria (px reales)
R_IN = 128          # anillo interior
R_IC = 200          # iconos
R_OUT = 262         # anillo graduado
R_TXT = 309         # nombres curvados (dentro del anillo de texto)
R_FONDO = 340       # disco esmerilado
MUERTO = 62         # zona central: sin seleccion (cancelar)
ESCALA = 0.85       # tamano de todo el menu (1.0 = original; el usuario pidio -15 %)
# sello (2026-11-13): disco negro grabado en oro, inspirado en el circulo de un poster de Dune
R_CENTRO = 92       # circulo central (nombre de la opcion)
R_HEX = 228         # hexagrama
R_DUNAS = 286       # base de las crestas de duna (por dentro del anillo de texto)
R_BANDA_IN = 290    # anillo de texto: borde interior...
R_BANDA_OUT = 327   # ...y exterior
ORO_GRABADO = (0.961, 0.753, 0.376)   # #f5c060: ARENA_GLOW (el "hoy" del horario) a 3/4 de camino de #f5bb4a
# disco del poster (maqueta 2): circulo central recortado, sin la U ni la N, con la letania.
# Si falta, se usa el sello dibujado de arriba.
POSTER = os.path.expanduser("~/.config/escritorio/recursos/arena_poster.png")   # en dorado arena (ARENA_GLOW)
P_OPACIDAD = 0.72   # el usuario pidio un 20 % de transparencia y luego un pelin mas (28 %)
LINEAS = os.path.expanduser("~/.config/escritorio/recursos/arena_lineas.png")   # solo las lineas (fondo transparente)
GRAFITO = (0.06, 0.045, 0.035)        # el grafito calido de los velos de los widgets (CIELO_NOCHE)
ARENA_SEC_R = (0.80, 0.72, 0.61)
ARENA_GLOW_R = (0.953, 0.812, 0.635)
# ideas para integrarlo con el resto del escritorio (cada una se puede encender por separado)
INTEGRA = {"grafito": True, "borde": True, "crema": False, "punto": False, "letania": False}   # elegida: 1
P_RP = 536          # radio del recorte en el poster original (px): K = radio en pantalla / P_RP
ORO_VIVO = (1.0, 0.86, 0.52)          # el mismo, encendido
LADO = int(2 * (R_FONDO * ESCALA + 20))
T_ABRIR = 0.26
T_CERRAR = 0.12
FUERA = (-20000, -20000)


def esmerilar(x, y, w, h, mitades=4):
    """Foto de la pantalla en (x,y,w,h) reducida a 1/2^mitades por pasos de mitad (cada paso
    promedia 2x2 de verdad; reducir de golpe solo muestrea y deja pasar el texto).
    Devuelve (superficie, k) con k = factor de escala. Todo en el servidor X."""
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
        s, k = t, k * nw / (s.get_width())
    return s, k


def ease_out(t):
    return 1 - (1 - t) ** 3


def ang(i):
    return -math.pi / 2 + i * 2 * math.pi / N



def monitor_en(x, y):
    """Monitor que contiene (x, y). Sustituye a Gdk.Display.get_monitor_at_point, que dio un
    segfault (18:22 del 17-11) al abrir el selector de 'ordenar' desde la barra."""
    d = Gdk.Display.get_default()
    try:
        x, y = int(x), int(y)
        for i in range(d.get_n_monitors()):
            m = d.get_monitor(i)
            g = m.get_geometry()
            if g.x <= x < g.x + g.width and g.y <= y < g.y + g.height:
                return m
    except Exception:
        pass
    return d.get_primary_monitor() or d.get_monitor(0)

class Radial(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_default_size(LADO, LADO)
        self.set_size_request(LADO, LADO)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.dibujar)
        self.connect("motion-notify-event", self.mover)
        self.connect("button-press-event", self.pulsar)
        self.connect("button-release-event", self.soltar)
        self.connect("key-press-event", self.tecla)
        self.connect("grab-broken-event", lambda *_: self.cerrar() or False)
        self.estado = "cerrado"
        self.p = 0.0                     # 0..1 apertura
        self.sel = -1
        self.a_sel = None                # angulo dibujado del arco (se desliza)
        self.fondo = None
        self.tick = None
        self.capas = {}
        self.lista = Portapapeles()        # historial del portapapeles (empieza a escuchar ya)
        self.selector = Selector()         # ORDENAR: que ventana va a la derecha
        self.mosaicos = {}                 # n escritorio -> Mosaico (ventanas ordenadas)
        sc_ = Wnck.Screen.get_default()
        sc_.connect("window-closed", self.ventana_cerrada)
        self.move(*FUERA)                # siempre mapeada, aparcada: sin animacion de picom
        self.show_all()
        GLib.idle_add(self.precalcular)

        self.hijo = subprocess.Popen([sys.executable, os.path.realpath(__file__), "--vigia"],
                                     stdout=subprocess.PIPE, bufsize=0)
        ch = GLib.IOChannel.unix_new(self.hijo.stdout.fileno())
        GLib.io_add_watch(ch, GLib.PRIORITY_HIGH, GLib.IOCondition.IN | GLib.IOCondition.HUP, self.aviso)
        self._resto = b""

    # ------------------------------------------------------------ texto
    def layout(self, cr, s, fuente, tam, esp=0):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"{fuente} {tam}"))
        if esp:
            at = Pango.AttrList()
            at.insert(Pango.attr_letter_spacing_new(int(esp * Pango.SCALE)))
            lay.set_attributes(at)
        lay.set_text(s, -1)
        return lay

    def texto(self, cr, s, x, y, tam, color, alfa=1, fuente="Dune Rise", esp=0, brillo=0):
        lay = self.layout(cr, s, fuente, tam, esp)
        ink, log = lay.get_pixel_extents()
        px, py = x - (ink.x + ink.width / 2), y - (ink.y + ink.height / 2)
        if brillo:
            cr.save()
            for k in range(5, 0, -1):
                cr.new_path(); cr.move_to(px, py); PangoCairo.layout_path(cr, lay)
                cr.set_source_rgba(*color, brillo * alfa * 0.07); cr.set_line_width(k * 2.4)
                cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke()
            cr.restore()
        cr.move_to(px, py)
        cr.set_source_rgba(*color, alfa)
        PangoCairo.show_layout(cr, lay)

    def curvo(self, cr, s, r, a_c, tam, color, alfa, esp=4):
        abajo = math.sin(a_c) > 0.15
        anchos = [self.layout(cr, ch, "Dune Rise", tam).get_pixel_extents()[1].width + esp for ch in s]
        da = (sum(anchos) - esp) / r
        a = a_c + (da / 2 if abajo else -da / 2)
        for ch, w in zip(s, anchos):
            am = a + ((-w / 2) / r if abajo else (w / 2) / r)
            cr.save()
            cr.translate(r * math.cos(am), r * math.sin(am))
            cr.rotate(am - math.pi / 2 if abajo else am + math.pi / 2)
            lay = self.layout(cr, ch, "Dune Rise", tam)
            log = lay.get_pixel_extents()[1]
            cr.move_to(-log.width / 2, -log.height / 2)
            cr.set_source_rgba(*color, alfa)
            PangoCairo.show_layout(cr, lay)
            cr.restore()
            a += (-w / r) if abajo else (w / r)

    # ------------------------------------------------------------ grabado (estilo lamina dorada)
    @staticmethod
    def lamina(k=1.0):
        """Oro de lamina: degradado diagonal con un brillo en el centro."""
        g = cairo.LinearGradient(-R_FONDO, -R_FONDO, R_FONDO, R_FONDO)
        for o, col in ((0.0, (0.56, 0.43, 0.15)), (0.28, (0.86, 0.72, 0.38)), (0.46, (0.98, 0.90, 0.62)),
                       (0.6, (0.88, 0.74, 0.40)), (0.8, (0.70, 0.55, 0.22)), (1.0, (0.50, 0.38, 0.12))):
            g.add_color_stop_rgb(o, *(min(1, c * k) for c in col))
        return g

    _PICOS = None

    @classmethod
    def duna(cls, th):
        """(altura, cara_abrupta) de las dunas del anillo en el angulo th. Cada duna sube
        despacio (barlovento) y cae de golpe (cara de avalancha); van en grupos de alturas
        distintas, con algun tramo casi llano."""
        if cls._PICOS is None:
            rnd, picos, t = random.Random(11), [], 0.0
            while t < 2 * math.pi:
                w = rnd.uniform(0.30, 0.62)
                h = rnd.uniform(12, 36) if rnd.random() > 0.18 else rnd.uniform(3, 7)
                picos.append((t, w, h, rnd.uniform(0.62, 0.8)))
                t += w * rnd.uniform(0.55, 0.9)
            cls._PICOS = picos
        mejor, abrupta = 2.0, False
        for t0, w, h, pk in cls._PICOS:
            u = ((th - t0) % (2 * math.pi)) / w
            if u >= 1:
                continue
            v = h * (u / pk) ** 1.6 if u < pk else h * ((1 - u) / (1 - pk)) ** 0.75
            if v > mejor:
                mejor, abrupta = v, u >= pk
        return mejor, abrupta

    def grabar(self, cr, on):
        """Dibuja en BLANCO (solo alfa) el grabado: rayos, dunas, hexagrama, polvo de estrellas.
        on=True: solo rayos y dunas, mas intensos (la cuña encendida de la seleccion)."""
        rnd = random.Random(7)
        k = 1.0 if on else 0.62
        cr.set_line_cap(cairo.LINE_CAP_BUTT)
        # --- anillo de texto (doble linea dentro y fuera)
        if not on:
            for rr, lw, al in ((R_BANDA_IN, 0.8, 0.7), (R_BANDA_IN + 6, 1.3, 0.95),
                               (R_BANDA_OUT, 1.3, 0.95), (R_BANDA_OUT + 5, 0.7, 0.6)):
                cr.new_path(); cr.arc(0, 0, rr, 0, 2 * math.pi)
                cr.set_source_rgba(1, 1, 1, al); cr.set_line_width(lw); cr.stroke()
            for i in range(N):                                    # separadores entre nombres
                a = ang(i) + math.pi / N
                x, y = R_TXT * math.cos(a), R_TXT * math.sin(a)
                cr.save(); cr.translate(x, y); cr.rotate(a)
                cr.move_to(0, -4); cr.line_to(3, 0); cr.line_to(0, 4); cr.line_to(-3, 0); cr.close_path()
                cr.set_source_rgba(1, 1, 1, 0.9); cr.fill()
                for s in (-1, 1):
                    cr.arc(0, s * 9, 1.1, 0, 2 * math.pi); cr.fill()
                cr.restore()
        # --- todo lo de dentro, sin pisar los iconos (hueco redondo alrededor de cada uno)
        cr.save()
        cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        cr.rectangle(-R_FONDO, -R_FONDO, 2 * R_FONDO, 2 * R_FONDO)
        for i in range(N):
            cr.new_sub_path(); cr.arc(R_IC * math.cos(ang(i)), R_IC * math.sin(ang(i)), 27, 0, 2 * math.pi)
        cr.clip()
        cr.set_fill_rule(cairo.FILL_RULE_WINDING)
        # rayos que convergen al centro: punteados cerca del circulo, lisos hacia fuera
        NR = 150
        for j in range(NR):
            a = j * 2 * math.pi / NR + 0.011
            tipo = j % 5
            r0 = R_CENTRO + 6
            rm = r0 + (34 if tipo == 0 else 52)
            r1 = (R_DUNAS - 48) if tipo == 0 else (R_DUNAS - 70 - 34 * ((j * 7) % 3) / 2)
            ca, sa = math.cos(a), math.sin(a)
            cr.set_dash([1.4, 3.2] if tipo else [2.2, 2.6])
            cr.move_to(r0 * ca, r0 * sa); cr.line_to(rm * ca, rm * sa)
            cr.set_source_rgba(1, 1, 1, (0.85 if tipo == 0 else 0.6) * k)
            cr.set_line_width(0.9 if tipo == 0 else 0.6); cr.stroke()
            cr.set_dash([])
            cr.move_to(rm * ca, rm * sa); cr.line_to(r1 * ca, r1 * sa)
            cr.set_source_rgba(1, 1, 1, (0.9 if tipo == 0 else 0.5) * k)
            cr.set_line_width(0.9 if tipo == 0 else 0.55); cr.stroke()
        if not on:
            # hexagrama fino: dos triangulos con las puntas un poco pasadas
            for giro in (-math.pi / 2, math.pi / 2):
                pts = [(R_HEX * math.cos(giro + q * 2 * math.pi / 3), R_HEX * math.sin(giro + q * 2 * math.pi / 3))
                       for q in range(3)]
                for q in range(3):
                    (x0, y0), (x1, y1) = pts[q], pts[(q + 1) % 3]
                    dx, dy = x1 - x0, y1 - y0
                    L = math.hypot(dx, dy)
                    ex, ey = dx / L * 14, dy / L * 14
                    cr.move_to(x0 - ex, y0 - ey); cr.line_to(x1 + ex, y1 + ey)
                cr.set_source_rgba(1, 1, 1, 0.55); cr.set_line_width(0.8); cr.stroke()
            # polvo de estrellas
            for _q in range(260):
                r = rnd.uniform(R_CENTRO + 10, R_DUNAS - 30)
                a = rnd.uniform(0, 2 * math.pi)
                cr.arc(r * math.cos(a), r * math.sin(a), rnd.choice((0.5, 0.6, 0.8, 1.0, 1.3)), 0, 2 * math.pi)
                cr.set_source_rgba(1, 1, 1, rnd.uniform(0.35, 0.9)); cr.fill()
            # destellos de cuatro puntas y planetas pequenos
            for i in range(N):
                a = ang(i) + math.pi / N
                for r, t in ((R_IC + 34, 6), (R_CENTRO + 46, 4)):
                    x, y = r * math.cos(a + 0.12), r * math.sin(a + 0.12)
                    cr.move_to(x, y - t); cr.line_to(x + t * 0.22, y - t * 0.22); cr.line_to(x + t, y)
                    cr.line_to(x + t * 0.22, y + t * 0.22); cr.line_to(x, y + t); cr.line_to(x - t * 0.22, y + t * 0.22)
                    cr.line_to(x - t, y); cr.line_to(x - t * 0.22, y - t * 0.22); cr.close_path()
                    cr.set_source_rgba(1, 1, 1, 0.9); cr.fill()
            for a, r, rp in ((-2.2, 236, 5.5), (0.55, 228, 4.2), (2.45, 150, 3.4)):
                x, y = r * math.cos(a), r * math.sin(a)
                cr.arc(x, y, rp, 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, 0.95); cr.fill()
                cr.arc(x, y, rp + 3, 0, 2 * math.pi); cr.set_line_width(0.6)
                cr.set_source_rgba(1, 1, 1, 0.5); cr.stroke()
        cr.restore()
        # --- dunas grabadas por dentro del anillo de texto: rayado radial + linea de cresta
        NP = 1100
        paso = 2 * math.pi / NP
        perfil = [self.duna(j * paso) for j in range(NP + 1)]
        for j in range(NP):
            th = j * paso
            h, abrupta = perfil[j]
            ca, sa = math.cos(th), math.sin(th)
            # sombreado: la cara de avalancha, rayado denso y entero; el barlovento, a medias
            if abrupta:
                f, al = 1.0, (0.75 if j % 2 else 0.5)
            else:
                f, al = 0.35 + 0.25 * (0.5 + 0.5 * math.sin(th * 53)), (0.42 if j % 3 == 0 else 0.16)
            cr.move_to(R_DUNAS * ca, R_DUNAS * sa)
            cr.line_to((R_DUNAS - h * f) * ca, (R_DUNAS - h * f) * sa)
            cr.set_source_rgba(1, 1, 1, al * k); cr.set_line_width(0.65); cr.stroke()
        for f, lw, al in ((1.0, 1.1, 0.95), (0.55, 0.5, 0.45)):    # cresta y una curva de nivel
            cr.new_path()
            for j in range(NP + 1):
                th = j * paso
                r = R_DUNAS - perfil[j][0] * f
                (cr.move_to if j == 0 else cr.line_to)(r * math.cos(th), r * math.sin(th))
            cr.set_source_rgba(1, 1, 1, al * (1 if on else 0.9)); cr.set_line_width(lw); cr.stroke()
        # --- circulo central
        if not on:
            cr.new_path(); cr.arc(0, 0, R_CENTRO, 0, 2 * math.pi)
            cr.set_source_rgba(1, 1, 1, 0.9); cr.set_line_width(1.1); cr.stroke()

    def precalcular(self):
        """Capas fijas pre-dibujadas en el servidor X (cada fotograma solo las pega)."""
        win = self.get_window()
        if win is None:
            return True
        try:                                                  # disco del poster (+ solo lineas)
            for clave, ruta in (("poster", POSTER), ("lineas", LINEAS)):
                img = cairo.ImageSurface.create_from_png(ruta)
                s = win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, img.get_width(), img.get_height())
                c = cairo.Context(s); c.set_source_surface(img, 0, 0); c.paint()
                self.capas[clave] = s
        except Exception as e:
            self.capas.pop("poster", None)
            print("radial: sin disco del poster, uso el sello dibujado:", e, flush=True)
        for clave, on, brillo in (("grab", False, 1.0), ("grab_on", True, 1.18)):
            m = win.create_similar_surface(cairo.CONTENT_ALPHA, LADO, LADO)
            c = cairo.Context(m); c.translate(LADO / 2, LADO / 2); c.scale(ESCALA, ESCALA)
            self.grabar(c, on)
            s = win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, LADO, LADO)
            c = cairo.Context(s)
            c.translate(LADO / 2, LADO / 2); c.scale(ESCALA, ESCALA)
            c.set_source(self.lamina(brillo))                 # el oro, recortado por el grabado
            c.identity_matrix()
            c.mask_surface(m, 0, 0)
            self.capas[clave] = s
        # nombres curvados en el anillo: normal y encendido
        for clave, color, alfa in (("nom", (0.84, 0.70, 0.38), 0.85), ("nom_on", (1.0, 0.90, 0.60), 1.0)):
            lista = []
            for i, (nom, *_r) in enumerate(ACCIONES):
                s = win.create_similar_surface(cairo.CONTENT_COLOR_ALPHA, LADO, LADO)
                c = cairo.Context(s); c.translate(LADO / 2, LADO / 2); c.scale(ESCALA, ESCALA)
                self.curvo(c, nom, R_TXT, ang(i), 11, color, alfa, esp=5)
                lista.append(s)
            self.capas[clave] = lista
        return False

    # ------------------------------------------------------------ abrir / cerrar
    def aviso(self, fuente, cond):
        if cond & GLib.IOCondition.HUP:
            return False
        try:
            self._resto += os.read(self.hijo.stdout.fileno(), 4096)
        except OSError:
            return True
        *lineas, self._resto = self._resto.split(b"\n")
        if lineas:
            x, y, t = (int(v) for v in lineas[-1].split()[:3])
            if self.estado in ("abriendo", "abierto"):
                self.cerrar()
            else:
                self.abrir(x, y, t)
        return True

    def abrir(self, x, y, t):
        d = Gdk.Display.get_default()
        mon = monitor_en(x, y).get_geometry()
        m = R_FONDO * ESCALA + 4
        cx = min(max(x, mon.x + m), mon.x + mon.width - m)    # cabe entero en pantalla
        cy = min(max(y, mon.y + 28 + m - 40), mon.y + mon.height - m)
        self.cx, self.cy = cx, cy
        self.ox, self.oy = cx - LADO // 2, cy - LADO // 2
        self.fondo = self.foto_fondo()
        self.sel, self.a_sel = -1, None
        self.t0 = time.monotonic()
        self.t_ev = t
        self.px0, self.py0 = x, y
        self.movido = False
        self.estado = "abriendo"
        self.p = 0.0
        self.move(self.ox, self.oy)
        self.get_window().raise_()
        self.intentos = 0
        GLib.timeout_add(10, self.agarrar)
        self.animar()

    def foto_fondo(self):
        """Lo que hay debajo, muy reducido (al ampliarlo queda esmerilado)."""
        try:
            sup, k = esmerilar(self.ox, self.oy, LADO, LADO)
            return sup, sup.get_width()
        except Exception:
            return None

    def agarrar(self):
        if self.estado not in ("abriendo", "abierto"):
            return False
        gw = self.get_window()
        st = Gdk.Display.get_default().get_default_seat().grab(
            gw, Gdk.SeatCapabilities.ALL, False, None, None, None, None)
        if st == Gdk.GrabStatus.SUCCESS:
            return False
        self.intentos += 1
        if self.intentos > 40:
            self.cerrar()
            return False
        return True

    def cerrar(self, accion=None):
        if self.estado in ("cerrado", "cerrando"):
            return
        self.estado = "cerrando"
        self.t0 = time.monotonic()
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.animar()
        # la accion se lanza cuando el menu YA esta fuera de la pantalla (ver paso): el panel
        # de Notas y la lista del portapapeles fotografian lo que tienen detras al abrirse,
        # y si el menu seguia desvaneciendose se quedaba congelado dentro de esa foto
        self.pendiente = accion

    def lanzar(self, i):
        orden = ACCIONES[i][3]
        try:
            if isinstance(orden, str):
                getattr(self, orden)()
            else:
                subprocess.Popen(orden, start_new_session=True, cwd=H,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception as e:
            print("radial:", e, flush=True)
        return False

    # ------------------------------------------------------------ acciones propias
    def nota_rapida(self):
        """widgets.py abre el bloc de Notas con una nota nueva al recibir SIGUSR2."""
        try:
            pid = int(open("/tmp/deskwidgets.pid").read())
            if "widgets.py" in open(f"/proc/{pid}/cmdline").read():
                os.kill(pid, signal.SIGUSR2)
        except (OSError, ValueError):
            pass

    def portapapeles(self):
        self.lista.abrir(self.cx, self.cy)

    @staticmethod
    def margenes(xid):
        """_GTK_FRAME_EXTENTS (izq, der, arriba, abajo): sombra invisible de las apps GTK con
        barra propia (Nautilus...). La ventana X es mas grande que lo que se ve."""
        try:
            out = subprocess.run(["xprop", "-id", str(xid), "_GTK_FRAME_EXTENTS"],
                                 capture_output=True, text=True, timeout=1).stdout
            if "=" in out:
                v = [int(t) for t in out.split("=")[1].replace(",", " ").split()]
                if len(v) == 4:
                    return v
        except Exception:
            pass
        return [0, 0, 0, 0]

    def colocar(self, sitios):
        mask = (Wnck.WindowMoveResizeMask.X | Wnck.WindowMoveResizeMask.Y
                | Wnck.WindowMoveResizeMask.WIDTH | Wnck.WindowMoveResizeMask.HEIGHT)
        for w, r in sitios:
            if r is None:
                continue
            l, rr, t, b = self.margenes(w.get_xid())
            x, y, ww, hh = r
            try:
                w.set_geometry(Wnck.WindowGravity.NORTHWEST, mask, x - l, y - t, ww + l + rr, hh + t + b)
            except Exception:
                pass
        return False

    @staticmethod
    def redimensionable(xid):
        """False si la ventana tiene tamano fijo (minimo == maximo): no se puede encajar."""
        try:
            out = subprocess.run(["xprop", "-id", str(xid), "WM_NORMAL_HINTS"],
                                 capture_output=True, text=True, timeout=1).stdout
            mn = mx = None
            for l in out.splitlines():
                if "minimum size" in l:
                    mn = l.split(":")[-1].strip()
                elif "maximum size" in l:
                    mx = l.split(":")[-1].strip()
            return not (mn and mx and mn == mx)
        except Exception:
            return True

    def n_escritorio(self):
        ws = Wnck.Screen.get_default().get_active_workspace()
        return ws.get_number() if ws else 0

    # --- mosaicos (lineas negras entre ventanas ordenadas), uno por escritorio
    def quitar_mosaico(self, n_ws):
        m = self.mosaicos.pop(n_ws, None)
        if m:
            m.destruir()

    def ventana_cerrada(self, _sc, w):
        for m in list(self.mosaicos.values()):
            if any(cw is w for cw, _r in m.celdas):
                m.reordenar(w)

    def ventanas_a_ordenar(self):
        """Todas las ventanas 'de verdad' del escritorio actual, INCLUIDAS las minimizadas,
        a pantalla completa o enrolladas. Fuera: dialogos hijos de otra ventana, ventanas de
        tamano fijo, las fijadas en todos los escritorios y las de utilidades (widgets, barra...)."""
        sc = Wnck.Screen.get_default()
        sc.force_update()
        ws = sc.get_active_workspace()
        out = []
        for w in sc.get_windows_stacked():
            if w.get_window_type() not in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG):
                continue
            if w.is_skip_tasklist() or w.is_pinned():
                continue
            if ws is not None and not w.is_on_workspace(ws):
                continue
            if w.get_transient() is not None:                    # dialogo de otra ventana
                continue
            if not self.redimensionable(w.get_xid()):
                continue
            out.append(w)
        return out

    def ordenar(self, solo_visibles=False):
        """Primero se elige que ventana va a la DERECHA (selector con miniaturas); luego:
        1 = maximizada; 2 = mitad y mitad; 3 = la elegida a la derecha (55 %) y las otras dos
        apiladas a la izquierda; 4 = 2x2 con la elegida arriba a la derecha; 5+ = la elegida a
        la derecha y el resto en una rejilla a la izquierda (1 columna hasta 3, luego 2)."""
        vs = self.ventanas_a_ordenar()
        if solo_visibles:                                            # doble clic en la barra
            vs = [w for w in vs if not w.is_minimized()]
        if not vs:
            subprocess.Popen(["notify-send", "-a", "Escritorio", "Ordenar", "No hay ventanas que ordenar aquí"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        if len(vs) == 1:
            self.aplicar(vs, vs[0])
            return
        self.selector.abrir(self.cx, self.cy, vs, lambda der: self.aplicar(vs, der))

    def preparar_ventana(self, w, ts):
        """Dejarla 'normal': visible, sin pantalla completa, sin enrollar ni maximizar."""
        try:
            if w.is_minimized():
                w.unminimize(ts)
            if w.is_fullscreen():
                w.set_fullscreen(False)
            if w.is_shaded():
                w.unshade()
            if w.is_maximized():
                w.unmaximize()
            if w.is_maximized_horizontally():
                w.unmaximize_horizontally()
            if w.is_maximized_vertically():
                w.unmaximize_vertically()
        except Exception as e:
            print("radial: preparar", e, flush=True)

    def aplicar(self, vs, act, n_ws=None, area=None, activar=True):
        sc = Wnck.Screen.get_default()
        sc.force_update()
        vivas = sc.get_windows()
        vs = [w for w in vs if w in vivas]                            # pudo cerrarse alguna
        if not vs:
            return
        if act not in vs:
            act = vs[-1]
        try:
            ts = GdkX11.x11_get_server_time(self.get_window())
        except Exception:
            ts = 0
        if area is None:
            wa = monitor_en(self.cx, self.cy).get_workarea()
            area = (wa.x, wa.y, wa.width, wa.height)
        X, Y, W, Hh = area
        otras = sorted([w for w in vs if w is not act], key=lambda w: (w.get_geometry()[1], w.get_geometry()[0]))
        n = len(vs)
        G = 0.55                                                     # "un poco mas de la mitad"
        if n == 1:
            sitios = [(act, (X, Y, W, Hh))]
        elif n == 2:
            sitios = [(otras[0], (X, Y, W // 2, Hh)), (act, (X + W // 2, Y, W - W // 2, Hh))]
        elif n == 4:
            resto = sorted(otras, key=lambda w: (w.get_geometry()[1] > Y + Hh / 2, w.get_geometry()[0]))
            huecos = [(X, Y, W // 2, Hh // 2), (X, Y + Hh // 2, W // 2, Hh - Hh // 2),
                      (X + W // 2, Y + Hh // 2, W - W // 2, Hh - Hh // 2)]
            sitios = [(act, (X + W // 2, Y, W - W // 2, Hh // 2))] + list(zip(resto, huecos))
        else:
            wd = int(W * G)
            wi = W - wd
            m = len(otras)
            cols = 1 if m <= 3 else 2                                # muchas: rejilla, no tiras finas
            filas = (m + cols - 1) // cols
            sitios = [(act, (X + wi, Y, wd, Hh))]
            for k, w in enumerate(otras):
                f, c = divmod(k, cols)
                en_fila = min(cols, m - f * cols)                     # la ultima fila puede ir sola
                x0 = X + c * wi // en_fila
                x1 = X + (c + 1) * wi // en_fila
                y0 = Y + f * Hh // filas
                y1 = Y + (f + 1) * Hh // filas
                sitios.append((w, (x0, y0, x1 - x0, y1 - y0)))
        n_ws = self.n_escritorio() if n_ws is None else n_ws
        self.quitar_mosaico(n_ws)
        for w, _r in sitios:
            self.preparar_ventana(w, ts)
        if len(sitios) > 1:
            self.mosaicos[n_ws] = Mosaico(self, n_ws, sitios, area)     # tambien las coloca
        else:
            self.colocar(sitios)
            # las que estaban minimizadas tardan en volver a mapearse y GTK cambia su sombra al
            # verse encajada (esquinas_gtk.py): mas pasadas para que todas acaben en su sitio
            for ms in (250, 600, 1100):
                GLib.timeout_add(ms, self.colocar, sitios)
        if activar:
            try:                                                     # la elegida queda activa
                act.activate(ts)
            except Exception:
                pass

    # ------------------------------------------------------------ animacion
    def animar(self):
        if self.tick is None:
            self.tick = self.add_tick_callback(self.paso)

    def paso(self, w, reloj):
        t = time.monotonic() - self.t0
        sigue = False
        if self.estado == "abriendo":
            self.p = min(1.0, t / T_ABRIR)
            if self.p >= 1:
                self.estado = "abierto"
            sigue = True
        elif self.estado == "cerrando":
            self.p = max(0.0, 1 - t / T_CERRAR)
            if self.p <= 0:
                self.estado = "cerrado"
                self.move(*FUERA)
                self.fondo = None
                acc, self.pendiente = getattr(self, "pendiente", None), None
                if acc is not None:
                    Gdk.Display.get_default().sync()             # el movimiento ya llego al servidor
                    GLib.timeout_add(60, self.lanzar, acc)       # y picom ya pinto sin el menu
            sigue = self.estado == "cerrando"
        # el arco dorado se desliza hacia la seleccion (por el camino corto)
        if self.sel >= 0:
            obj = ang(self.sel)
            if self.a_sel is None:
                self.a_sel = obj
            else:
                d = (obj - self.a_sel + math.pi) % (2 * math.pi) - math.pi
                if abs(d) > 0.002:
                    self.a_sel += d * 0.32
                    sigue = True
                else:
                    self.a_sel = obj
        self.queue_draw()
        if not sigue:
            self.tick = None
        return sigue

    # ------------------------------------------------------------ dibujo
    def dibujar(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.estado == "cerrado":
            return True
        if "poster" in self.capas:
            return self.dibujar_poster(cr)
        abriendo = self.estado != "cerrando"
        e = ease_out(self.p)
        a = e                                                  # opacidad global
        c = LADO / 2
        cr.translate(c, c)
        if abriendo:
            cr.scale(0.94 + 0.06 * e, 0.94 + 0.06 * e)
        else:
            cr.scale(0.96 + 0.04 * e, 0.96 + 0.04 * e)

        # 1) disco negro (lo de debajo, desenfocado, apenas se intuye) con borde difuminado
        rf = R_FONDO * ESCALA
        cr.save()
        cr.push_group()
        if self.fondo:
            s, wf = self.fondo
            cr.save()
            cr.translate(-c, -c)
            cr.scale(LADO / wf, LADO / wf)
            cr.set_source_surface(s, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint()
            cr.restore()
        cr.set_source_rgba(0.012, 0.010, 0.008, 0.9)
        cr.paint()
        cr.pop_group_to_source()
        m = cairo.RadialGradient(0, 0, rf * 0.8, 0, 0, rf + 14)
        m.add_color_stop_rgba(0, 0, 0, 0, a)
        m.add_color_stop_rgba(0.6, 0, 0, 0, 0.97 * a)
        m.add_color_stop_rgba(1, 0, 0, 0, 0)
        cr.mask(m)
        cr.restore()

        # 2) grabado dorado: entra girando
        giro = math.radians(-18) * (1 - e) if abriendo else 0
        if "grab" in self.capas:
            cr.save()
            cr.rotate(giro)
            cr.set_source_surface(self.capas["grab"], -c, -c)
            cr.paint_with_alpha(a)
            cr.restore()

        # 3) seleccion: la cuna de rayos y dunas de esa direccion se enciende (se desliza)
        hay = self.sel >= 0 and self.a_sel is not None
        if hay and "grab_on" in self.capas:
            s0 = self.a_sel
            for ancho, al in ((1.3, 0.35), (0.85, 1.0)):
                cr.save()
                cr.move_to(0, 0)
                cr.arc(0, 0, LADO, s0 - ancho * math.pi / N, s0 + ancho * math.pi / N)
                cr.close_path()
                cr.clip()
                cr.set_source_surface(self.capas["grab_on"], -c, -c)
                cr.paint_with_alpha(al * a)
                cr.restore()

        cr.scale(ESCALA, ESCALA)                               # de aqui en adelante, todo a escala

        if hay:                                                # arco de luz en el anillo de texto
            s0 = self.a_sel
            rr = R_BANDA_IN + 3
            for k in range(5, 0, -1):
                cr.new_path(); cr.arc(0, 0, rr, s0 - 0.22, s0 + 0.22)
                cr.set_source_rgba(*ORO_VIVO, 0.07 * a); cr.set_line_width(2 + k * 3.5); cr.stroke()
            cr.new_path(); cr.arc(0, 0, rr, s0 - 0.22, s0 + 0.22)
            cr.set_source_rgba(*ORO_VIVO, a); cr.set_line_width(2.2); cr.stroke()

        # 4) iconos (aparecen uno tras otro) y nombres del anillo
        for i, (nom, det, cp, _o) in enumerate(ACCIONES):
            ai = ang(i) + giro
            if abriendo:
                q = ease_out(max(0.0, min(1.0, (self.p - i * 0.045) / 0.6)))
            else:
                q = a
            if q <= 0:
                continue
            on = i == self.sel
            r = R_IC - 14 * (1 - q)
            x, y = r * math.cos(ai), r * math.sin(ai)
            if on:
                g = cairo.RadialGradient(x, y, 0, x, y, 40)
                g.add_color_stop_rgba(0, *ORO_VIVO, 0.28 * a); g.add_color_stop_rgba(1, *ORO_VIVO, 0)
                cr.set_source(g); cr.arc(x, y, 40, 0, 2 * math.pi); cr.fill()
            cr.new_path(); cr.arc(x, y, 21, 0, 2 * math.pi)        # aro fino alrededor del icono
            cr.set_source_rgba(*(ORO_VIVO if on else ORO_GRABADO), (0.9 if on else 0.45) * q)
            cr.set_line_width(1.1 if on else 0.8); cr.stroke()
            self.texto(cr, chr(cp), x, y, 21 if on else 18, ORO_VIVO if on else ORO_GRABADO,
                       alfa=q * (1 if on else 0.9), fuente="Phosphor", brillo=1.0 if on else 0)
            capa = self.capas.get("nom_on" if on else "nom")
            if capa:
                cr.save()
                cr.rotate(giro)
                cr.scale(1 / ESCALA, 1 / ESCALA)
                cr.set_source_surface(capa[i], -c, -c)
                cr.paint_with_alpha(q)
                cr.restore()

        # 5) centro: el nombre de la opcion con una linea fina a cada lado, o un destello
        if hay:
            nom, det = ACCIONES[self.sel][0], ACCIONES[self.sel][1]
            tam = 15 if len(nom) <= 8 else 11.5
            lay = self.layout(cr, nom, "Dune Rise", tam, esp=5)
            mitad = lay.get_pixel_extents()[0].width / 2
            for s in (-1, 1):
                x0, x1 = s * (mitad + 9), s * (R_CENTRO - 7)
                if s * (x1 - x0) > 6:
                    cr.move_to(x0, -5); cr.line_to(x1, -5)
                    cr.set_source_rgba(*ORO_GRABADO, 0.7 * a); cr.set_line_width(0.8); cr.stroke()
                    cr.arc(x1, -5, 1.6, 0, 2 * math.pi); cr.fill()
            self.texto(cr, nom, 0, -5, tam, ORO_VIVO, alfa=a, esp=5)
            self.texto(cr, det.upper(), 0, 21, 7, ORO_GRABADO, alfa=0.85 * a, fuente="Overpass SemiBold", esp=2.5)
        else:
            t = 9
            cr.move_to(0, -t); cr.line_to(t * 0.2, -t * 0.2); cr.line_to(t, 0); cr.line_to(t * 0.2, t * 0.2)
            cr.line_to(0, t); cr.line_to(-t * 0.2, t * 0.2); cr.line_to(-t, 0); cr.line_to(-t * 0.2, -t * 0.2)
            cr.close_path()
            cr.set_source_rgba(*ORO_GRABADO, 0.8 * a); cr.fill()
        return True

    def mascaras_cuna(self, RS, K):
        """Mascaras (una vez) de la cuna de seleccion apuntando a 0 rad, con bordes difuminados:
        'cuna' (dentro, sin el circulo central) y 'fuera' (el resto del disco)."""
        win = self.get_window()
        c = LADO / 2
        w = math.pi / N
        nucleo, borde = 0.5 * w, 0.85 * w                     # pleno hasta nucleo, se apaga hasta +borde
        cuna = win.create_similar_surface(cairo.CONTENT_ALPHA, LADO, LADO)
        m = cairo.Context(cuna)
        m.translate(c, c)
        m.set_operator(cairo.OPERATOR_SOURCE)
        paso = 0.008
        t = -(nucleo + borde)
        while t < nucleo + borde:
            d = abs(t + paso / 2)
            v = 1.0 if d <= nucleo else max(0.0, 1 - (d - nucleo) / borde)
            v = v * v * (3 - 2 * v)                            # smoothstep
            m.move_to(0, 0); m.arc(0, 0, RS + 2, t, t + paso * 1.05); m.close_path()
            m.set_source_rgba(0, 0, 0, v); m.fill()
            t += paso
        g = cairo.RadialGradient(0, 0, 150 * K, 0, 0, 200 * K)  # sin pisar el circulo central
        g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, 1)
        m.set_operator(cairo.OPERATOR_DEST_IN)
        m.set_source(g); m.paint()
        fuera = win.create_similar_surface(cairo.CONTENT_ALPHA, LADO, LADO)
        m = cairo.Context(fuera)
        m.translate(c, c)
        m.arc(0, 0, RS, 0, 2 * math.pi); m.set_source_rgba(0, 0, 0, 1); m.fill()
        m.set_operator(cairo.OPERATOR_DEST_OUT)
        t = -(nucleo + borde)
        while t < nucleo + borde:                              # quitar la cuna (sin el corte radial)
            d = abs(t + paso / 2)
            v = 1.0 if d <= nucleo else max(0.0, 1 - (d - nucleo) / borde)
            v = v * v * (3 - 2 * v)
            m.move_to(0, 0); m.arc(0, 0, RS + 2, t, t + paso * 1.05); m.close_path()
            m.set_source_rgba(0, 0, 0, v); m.fill()
            t += paso
        self.capas["cuna"], self.capas["fuera"] = cuna, fuera

    def dibujar_poster(self, cr):
        """Maqueta 2: el circulo del poster; la D y la E a los lados enmarcan el nombre de la
        opcion; al senalar, el resto del disco se apaga y su cuna queda a plena luz."""
        abriendo = self.estado != "cerrando"
        e = ease_out(self.p)
        a = e
        c = LADO / 2
        disco = self.capas["poster"]
        RS = disco.get_width() / 2
        K = RS / P_RP
        cr.translate(c, c)
        cr.scale(*(2 * [0.94 + 0.06 * e] if abriendo else 2 * [0.96 + 0.04 * e]))
        giro = math.radians(-18) * (1 - e) if abriendo else 0
        # sombra alrededor y disco (entra girando)
        g = cairo.RadialGradient(0, 0, RS - 4, 0, 0, RS + 18)
        g.add_color_stop_rgba(0, 0, 0, 0, 0.55 * a); g.add_color_stop_rgba(1, 0, 0, 0, 0)
        cr.set_source(g); cr.arc(0, 0, RS + 18, 0, 2 * math.pi); cr.fill()
        if self.fondo:                                         # debajo: el escritorio esmerilado
            s, wf = self.fondo
            cr.save()
            cr.arc(0, 0, RS - 1, 0, 2 * math.pi); cr.clip()
            cr.translate(-c, -c)
            cr.scale(LADO / wf, LADO / wf)
            cr.set_source_surface(s, 0, 0)
            cr.get_source().set_filter(cairo.FILTER_GOOD)
            cr.paint_with_alpha(a)
            cr.restore()
        I = INTEGRA
        velo = GRAFITO if I["grafito"] else (0, 0, 0)
        if I["grafito"]:                                       # velo de grafito calido + solo las lineas
            disco = self.capas["lineas"]
            cr.save()
            cr.arc(0, 0, RS - 1, 0, 2 * math.pi)
            cr.set_source_rgba(*GRAFITO, P_OPACIDAD * a); cr.fill()
            cr.restore()
            cr.save()
            cr.rotate(giro)
            cr.set_source_surface(disco, -RS, -RS)
            cr.paint_with_alpha(a)
            cr.restore()
        else:
            cr.save()
            cr.rotate(giro)
            cr.set_source_surface(disco, -RS, -RS)
            cr.paint_with_alpha(P_OPACIDAD * a)                # 28 % transparente
            cr.restore()
        if I["letania"]:                                       # letania como texto secundario
            cr.arc(0, 0, 521 * K, 0, 2 * math.pi); cr.arc_negative(0, 0, 489 * K, 2 * math.pi, 0)
            cr.set_source_rgba(*velo, 0.45 * a); cr.fill()
        if I["borde"]:                                         # el filo de luz de las tarjetas
            cr.new_path(); cr.arc(0, 0, RS - 1, 0, 2 * math.pi)
            cr.set_source_rgba(1, 1, 1, 0.13 * a); cr.set_line_width(1); cr.stroke()
        hay = self.sel >= 0 and self.a_sel is not None
        if hay:
            s0 = self.a_sel + giro
            if "cuna" not in self.capas:
                self.mascaras_cuna(RS, K)
            cr.save()                                          # el resto, apenas mas apagado
            cr.rotate(s0)
            cr.set_source_rgba(0, 0, 0, 0.22 * a)
            cr.mask_surface(self.capas["fuera"], -c, -c)
            cr.restore()
            cr.save()                                          # la cuna, avivada (oro sumado)
            cr.push_group()
            cr.rotate(giro)
            cr.set_source_surface(disco, -RS, -RS)
            cr.rotate(s0 - giro)
            cr.mask_surface(self.capas["cuna"], -c, -c)
            cr.pop_group_to_source()
            cr.set_operator(cairo.OPERATOR_ADD)
            cr.paint_with_alpha(0.45 * a)
            cr.restore()
            rr = 482 * K                                       # arco de luz que se desvanece en las puntas
            for k in range(-14, 15):
                t = k / 14
                f = math.cos(t * math.pi / 2) ** 1.5
                a0, a1 = s0 + t * 0.26 - 0.0095, s0 + t * 0.26 + 0.0095
                for lw, al in ((10, 0.07), (5, 0.12), (2, 0.9)):
                    cr.new_path(); cr.arc(0, 0, rr, a0, a1)
                    cr.set_source_rgba(*ORO_VIVO, al * f * a); cr.set_line_width(lw); cr.stroke()
            if I["punto"]:                                     # el punto naranja del sol del widget SOL
                px, py = rr * math.cos(s0), rr * math.sin(s0)
                g = cairo.RadialGradient(px, py, 0, px, py, 15)
                g.add_color_stop_rgba(0, 1.0, 0.416, 0.0, 0.55 * a); g.add_color_stop_rgba(1, 1.0, 0.416, 0.0, 0)
                cr.set_source(g); cr.arc(px, py, 15, 0, 2 * math.pi); cr.fill()
                cr.arc(px, py, 3.6, 0, 2 * math.pi); cr.set_source_rgba(1.0, 0.55, 0.2, a); cr.fill()
                cr.arc(px, py, 1.6, 0, 2 * math.pi); cr.set_source_rgba(1.0, 0.85, 0.6, a); cr.fill()
        # iconos sobre un disquito negro con aro dorado (aparecen uno tras otro)
        ri = 330 * K
        for i, (nom, det, cp, _o) in enumerate(ACCIONES):
            q = ease_out(max(0.0, min(1.0, (self.p - i * 0.045) / 0.6))) if abriendo else a
            if q <= 0:
                continue
            on = i == self.sel
            ai = ang(i) + giro
            r = ri - 12 * (1 - q)
            x, y = r * math.cos(ai), r * math.sin(ai)
            cr.arc(x, y, 17, 0, 2 * math.pi); cr.set_source_rgba(*velo, (0.8 if I["grafito"] else 0.92) * q); cr.fill()
            c_on, c_off = (CREMA, CREMA) if I["crema"] else (ORO_VIVO, ORO_GRABADO)
            if on:
                g = cairo.RadialGradient(x, y, 0, x, y, 34)
                g.add_color_stop_rgba(0, *(ARENA_GLOW_R if I["crema"] else ORO_VIVO), 0.3 * q)
                g.add_color_stop_rgba(1, *ORO_VIVO, 0)
                cr.set_source(g); cr.arc(x, y, 34, 0, 2 * math.pi); cr.fill()
            cr.arc(x, y, 17, 0, 2 * math.pi)
            cr.set_source_rgba(*(c_on if on else c_off), (0.95 if on else (0.3 if I["crema"] else 0.6)) * q)
            cr.set_line_width(1.1 if on else 0.8); cr.stroke()
            self.texto(cr, chr(cp), x, y, 17 if on else 14.5, c_on if on else c_off,
                       alfa=q * (1 if on else (0.85 if I["crema"] else 0.92)), fuente="Phosphor",
                       brillo=1 if on else 0)
        # centro: el nombre entre la D y la E, en su misma linea
        if hay:
            nom, det = ACCIONES[self.sel][0], ACCIONES[self.sel][1]
            if I["crema"]:                                     # como los numeros y rotulos de los widgets
                self.texto(cr, nom, 0, 0, 15 if len(nom) <= 8 else 11, CREMA, alfa=a, esp=5, brillo=1.5)
                self.texto(cr, det.upper(), 0, 27, 6.8, ARENA_SEC_R, alfa=a, fuente="Overpass Bold", esp=3)
            else:
                self.texto(cr, nom, 0, 0, 15 if len(nom) <= 8 else 11, ORO_VIVO, alfa=a, esp=5, brillo=0.6)
                self.texto(cr, det.upper(), 0, 27, 6.5, ORO_GRABADO, alfa=0.9 * a, fuente="Overpass SemiBold", esp=2.5)
        return True

    # ------------------------------------------------------------ entrada
    def elegir(self, xr, yr):
        dx, dy = xr - self.cx, yr - self.cy
        if math.hypot(dx, dy) < MUERTO * ESCALA:
            return -1
        a = math.atan2(dy, dx) + math.pi / 2
        return int(round(a / (2 * math.pi / N))) % N

    def mover(self, w, e):
        if self.estado not in ("abriendo", "abierto"):
            return True
        if math.hypot(e.x_root - self.px0, e.y_root - self.py0) > 18:
            self.movido = True
        s = self.elegir(e.x_root, e.y_root)
        if s != self.sel:
            self.sel = s
            if s < 0:
                self.a_sel = None
            self.animar()
        return True

    def pulsar(self, w, e):
        if e.type != Gdk.EventType.BUTTON_PRESS or self.estado not in ("abriendo", "abierto"):
            return True
        s = self.elegir(e.x_root, e.y_root)
        if e.button in (1, 3) and s >= 0 and math.hypot(e.x_root - self.cx, e.y_root - self.cy) < R_FONDO * ESCALA:
            self.cerrar(s)
        else:
            self.cerrar()                                       # centro o fuera: cancelar
        return True

    def soltar(self, w, e):
        # gesto: mantener el derecho, ir hacia una opcion y soltar
        if e.button == 3 and self.estado in ("abriendo", "abierto"):
            rapido = time.monotonic() - self.t0 < 0.25 and not self.movido
            s = self.elegir(e.x_root, e.y_root)
            if not rapido and s >= 0:
                self.cerrar(s)
        return True

    def tecla(self, w, e):
        k = e.keyval
        if k == Gdk.KEY_Escape:
            self.cerrar()
        elif k in (Gdk.KEY_Right, Gdk.KEY_Down, Gdk.KEY_Tab):
            self.sel = (self.sel + 1) % N if self.sel >= 0 else 0
            self.animar()
        elif k in (Gdk.KEY_Left, Gdk.KEY_Up, Gdk.KEY_ISO_Left_Tab):
            self.sel = (self.sel - 1) % N if self.sel >= 0 else N - 1
            self.animar()
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) and self.sel >= 0:
            self.cerrar(self.sel)
        elif Gdk.KEY_1 <= k < Gdk.KEY_1 + N:
            self.cerrar(k - Gdk.KEY_1)
        elif k in (Gdk.KEY_Super_L, Gdk.KEY_Super_R):          # la tecla Windows manda
            self.cerrar()
            subprocess.Popen(["rofi", "-show", "combi"], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True



class Portapapeles(Gtk.Window):
    """Historial del portapapeles (solo texto, solo en memoria: nada se guarda en disco)
    y su lista de cristal al estilo del menu. Clic o 1-9 = copiarlo otra vez."""
    MAX = 25
    ANCHO = 640
    FILA = 50
    VISIBLES = 9
    CAB = 74            # cabecera (titulo)
    PIE = 36

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.alto = self.CAB + self.VISIBLES * self.FILA + self.PIE
        self.set_default_size(self.ANCHO + 80, self.alto + 80)
        self.set_size_request(self.ANCHO + 80, self.alto + 80)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK
                        | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.dibujar)
        self.connect("motion-notify-event", self.mover)
        self.connect("button-press-event", self.pulsar)
        self.connect("key-press-event", self.tecla)
        self.connect("grab-broken-event", lambda *_: self.cerrar() or False)
        self.items = []                    # [(texto, hora)], el mas reciente primero
        self.abierta = False
        self.sobre = -1
        self.p = 0.0
        self.t0 = 0
        self.tick = None
        self.fondo = None
        self.move(*FUERA)
        self.show_all()
        self.cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        self.cb.connect("owner-change", lambda *_: self.cb.request_text(self.recibido))

    # --- historial
    def recibido(self, cb, txt):
        if not txt or not txt.strip():
            return
        txt = txt[:20000]
        self.items = [(t, h) for t, h in self.items if t != txt]
        self.items.insert(0, (txt, time.time()))
        del self.items[self.MAX:]

    def copiar(self, i):
        txt = self.items[i][0]
        self.cb.set_text(txt, -1)
        self.cb.store()

    # --- abrir / cerrar
    def abrir(self, cx, cy):
        d = Gdk.Display.get_default()
        g = monitor_en(cx, cy).get_geometry()
        W, Hh = self.ANCHO + 80, self.alto + 80
        x = min(max(cx - W // 2, g.x), g.x + g.width - W)
        y = min(max(cy - Hh // 2, g.y + 28 - 40), g.y + g.height - Hh)
        self.ox, self.oy = x, y
        try:
            sup, k = esmerilar(x, y, W, Hh)
            self.fondo = (sup, sup.get_width() / W)
        except Exception:
            self.fondo = None
        self.abierta, self.sobre, self.p, self.t0 = True, -1, 0.0, time.monotonic()
        self.move(x, y)
        self.get_window().raise_()
        self.intentos = 0
        GLib.timeout_add(10, self.agarrar)
        self.animar()

    def agarrar(self):
        if not self.abierta:
            return False
        st = Gdk.Display.get_default().get_default_seat().grab(
            self.get_window(), Gdk.SeatCapabilities.ALL, False, None, None, None, None)
        if st == Gdk.GrabStatus.SUCCESS:
            return False
        self.intentos += 1
        return self.intentos < 40

    def cerrar(self):
        if not self.abierta:
            return
        self.abierta = False
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.move(*FUERA)
        self.fondo = None

    def animar(self):
        if self.tick is None:
            self.tick = self.add_tick_callback(self.paso)

    def paso(self, w, reloj):
        self.p = min(1.0, (time.monotonic() - self.t0) / 0.18)
        self.queue_draw()
        if self.p >= 1:
            self.tick = None
            return False
        return True

    # --- geometria
    def fila_en(self, x, y):
        x -= 40; y -= 40 + self.CAB
        if 0 <= x < self.ANCHO and y >= 0:
            i = int(y // self.FILA)
            if i < min(len(self.items), self.VISIBLES):
                return i
        return -1

    # --- dibujo
    def txt(self, cr, s, x, y, fuente, tam, color, alfa, esp=0, ancho=None, centro=False):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"{fuente} {tam}"))
        if esp:
            at = Pango.AttrList(); at.insert(Pango.attr_letter_spacing_new(int(esp * Pango.SCALE))); lay.set_attributes(at)
        if ancho:
            lay.set_width(int(ancho * Pango.SCALE)); lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_text(s, -1)
        ink, log = lay.get_pixel_extents()
        cr.move_to(x - log.width / 2 if centro else x, y - log.height / 2)
        cr.set_source_rgba(*color, alfa)
        PangoCairo.show_layout(cr, lay)

    def dibujar(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE); cr.set_source_rgba(0, 0, 0, 0); cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.abierta:
            return True
        a = ease_out(self.p)
        W, Hh = self.ANCHO, self.alto
        cr.translate(40, 40 + 14 * (1 - a))

        def caja(r=18):
            cr.new_sub_path()
            cr.arc(W - r, r, r, -math.pi / 2, 0); cr.arc(W - r, Hh - r, r, 0, math.pi / 2)
            cr.arc(r, Hh - r, r, math.pi / 2, math.pi); cr.arc(r, r, r, math.pi, 3 * math.pi / 2); cr.close_path()
        for k in range(8, 0, -1):                                   # sombra
            cr.save(); cr.translate(0, 10); cr.new_path(); caja(18 + k * 2.5)
            cr.set_source_rgba(0, 0, 0, 0.03 * a); cr.set_line_width(k * 5); cr.stroke(); cr.restore()
        cr.save(); cr.new_path(); caja(); cr.clip()
        if self.fondo:
            s, k = self.fondo
            cr.save(); cr.translate(-40, -40); cr.scale(1 / k, 1 / k)
            cr.set_source_surface(s, 0, 0); cr.get_source().set_filter(cairo.FILTER_GOOD); cr.paint_with_alpha(a); cr.restore()
        cr.set_source_rgba(0, 0, 0, 0.55 * a); cr.paint()
        cr.restore()
        cr.new_path(); caja(); cr.set_source_rgba(1, 1, 1, 0.10 * a); cr.set_line_width(1.2); cr.stroke()

        self.txt(cr, "PORTAPAPELES", W / 2, 38, "Dune Rise", 14, CREMA, a, esp=5, centro=True)
        g = cairo.LinearGradient(30, 0, W - 30, 0)                  # horizonte
        g.add_color_stop_rgba(0, *ARENA, 0); g.add_color_stop_rgba(0.5, *ARENA, 0.35 * a); g.add_color_stop_rgba(1, *ARENA, 0)
        cr.set_source(g); cr.rectangle(30, self.CAB - 8, W - 60, 1); cr.fill()

        if not self.items:
            self.txt(cr, "NADA COPIADO TODAVIA", W / 2, self.CAB + self.VISIBLES * self.FILA / 2,
                     "Dune Rise", 11, ARENA_SEC, 0.7 * a, esp=3, centro=True)
        ahora = time.time()
        for i, (t, h) in enumerate(self.items[:self.VISIBLES]):
            y = self.CAB + i * self.FILA
            on = i == self.sobre
            q = max(0.0, min(1.0, (self.p - i * 0.04) / 0.6)) if self.p < 1 else 1.0
            if on:
                cr.rectangle(14, y + 4, W - 28, self.FILA - 8); cr.set_source_rgba(*DORADO, 0.10 * a); cr.fill()
                cr.rectangle(14, y + 10, 3, self.FILA - 20); cr.set_source_rgba(*DORADO, a); cr.fill()
            self.txt(cr, str(i + 1), 40, y + self.FILA / 2, "Overpass SemiBold", 11,
                     DORADO if on else ARENA_SEC, q * (1 if on else 0.6), centro=True)
            linea = " ".join(t.split())
            self.txt(cr, linea, 66, y + self.FILA / 2, "Overpass", 12.5,
                     DORADO if on else CREMA, q * (1 if on else 0.88), ancho=W - 66 - 120)
            m = int((ahora - h) // 60)
            cuando = "ahora" if m < 1 else (f"hace {m} min" if m < 60 else f"hace {m // 60} h")
            self.txt(cr, cuando.upper(), W - 30 - 80, y + self.FILA / 2, "Overpass SemiBold", 7.5,
                     ARENA_SEC, q * 0.6, esp=1.5)
            if i < min(len(self.items), self.VISIBLES) - 1:
                cr.rectangle(60, y + self.FILA - 0.5, W - 90, 1); cr.set_source_rgba(1, 1, 1, 0.05 * a); cr.fill()
        self.txt(cr, "CLIC O 1-9 PARA COPIAR  ·  ESC PARA CERRAR", W / 2, Hh - self.PIE / 2 - 2,
                 "Overpass SemiBold", 7.5, ARENA_SEC, 0.5 * a, esp=2, centro=True)
        return True

    # --- entrada
    def mover(self, w, e):
        i = self.fila_en(e.x, e.y)
        if i != self.sobre:
            self.sobre = i
            self.queue_draw()
        return True

    def pulsar(self, w, e):
        if e.type != Gdk.EventType.BUTTON_PRESS:
            return True
        i = self.fila_en(e.x, e.y)
        if e.button == 1 and i >= 0:
            self.copiar(i)
        self.cerrar()
        return True

    def tecla(self, w, e):
        k = e.keyval
        n = min(len(self.items), self.VISIBLES)
        if k == Gdk.KEY_Escape:
            self.cerrar()
        elif Gdk.KEY_1 <= k < Gdk.KEY_1 + n:
            self.copiar(k - Gdk.KEY_1); self.cerrar()
        elif k in (Gdk.KEY_Down, Gdk.KEY_Tab) and n:
            self.sobre = (self.sobre + 1) % n; self.queue_draw()
        elif k in (Gdk.KEY_Up, Gdk.KEY_ISO_Left_Tab) and n:
            self.sobre = (self.sobre - 1) % n; self.queue_draw()
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and self.sobre >= 0:
            self.copiar(self.sobre); self.cerrar()
        return True



TOLERANCIA = 6      # px: si una ventana se aparta mas de su hueco, el mosaico se deshace


_X11 = {}


def marcar_mosaico(xid, si):
    """_DUNE_MOSAICO=1 en la ventana: picom (rounded-corners-exclude) y esquinas_gtk.py la
    dejan con esquinas rectas mientras este ordenada."""
    import ctypes
    if not _X11:
        X = ctypes.cdll.LoadLibrary("libX11.so.6")
        vp, ul = ctypes.c_void_p, ctypes.c_ulong
        X.XOpenDisplay.restype = vp
        X.XInternAtom.restype = ul
        X.XInternAtom.argtypes = [vp, ctypes.c_char_p, ctypes.c_int]
        X.XChangeProperty.argtypes = [vp, ul, ul, ul, ctypes.c_int, ctypes.c_int, vp, ctypes.c_int]
        X.XDeleteProperty.argtypes = [vp, ul, ul]
        X.XSync.argtypes = [vp, ctypes.c_int]
        d = X.XOpenDisplay(None)
        if not d:
            return
        _X11.update(X=X, d=d, marca=X.XInternAtom(d, b"_DUNE_MOSAICO", 0),
                    card=X.XInternAtom(d, b"CARDINAL", 0))
    X, d = _X11["X"], _X11["d"]
    if si:
        dato = (ctypes.c_long * 1)(1)
        X.XChangeProperty(d, xid, _X11["marca"], _X11["card"], 32, 0, ctypes.cast(dato, ctypes.c_void_p), 1)
    else:
        X.XDeleteProperty(d, xid, _X11["marca"])
    X.XSync(d, 0)                 # una ventana ya cerrada da BadWindow: lo ignora proteger_x()


_GUARDA_X = []


def proteger_x():
    """GDK cierra el programa ante cualquier error de X. Las miniaturas de ORDENAR dibujan
    desde ventanas de otras apps: si una se cierra despues, al liberar ese dibujo X responde
    RenderBadPicture/BadDrawable y radial moria. Esos errores (ventana que ya no existe) se
    ignoran; los demas siguen al manejador de GDK."""
    import ctypes
    X = ctypes.cdll.LoadLibrary("libX11.so.6")
    X.XSetErrorHandler.restype = ctypes.c_void_p
    X.XSetErrorHandler.argtypes = [ctypes.c_void_p]
    T = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
    previo = []

    def manejar(d, e):
        b = ctypes.string_at(e, 40)
        code, req = b[32], b[33]
        if code in (3, 4, 8, 9, 13) or code >= 128:  # Window, Pixmap, Match, Drawable, GC, extensiones
            sys.stderr.write(f"radial: error X ignorado code={code} req={req}\n")
            sys.stderr.flush()
            return 0
        return previo[0](d, e) if previo else 0
    cb = T(manejar)
    viejo = X.XSetErrorHandler(ctypes.cast(cb, ctypes.c_void_p))
    if viejo:
        previo.append(T(viejo))
    _GUARDA_X.extend([cb, previo])


class Mosaico:
    """Las ventanas ordenadas de un escritorio. Mientras sigan en su sitio llevan
    _DUNE_MOSAICO (esquinas rectas); si cierras una, las demas se reparten la pantalla. Se
    deshace solo si mueves, redimensionas, minimizas, maximizas o cambias de escritorio alguna."""
    def __init__(self, radial, n_ws, sitios, area):
        self.rad, self.n_ws, self.area = radial, n_ws, area
        self.celdas = list(sitios)                       # [(w, (x, y, ancho, alto))]
        self.vivo, self.vigilar, self.senales = True, False, []
        for w, _r in self.celdas:
            marcar_mosaico(w.get_xid(), True)
        self.rad.colocar(self.celdas)
        # las que estaban minimizadas tardan en volver a mapearse y GTK cambia su sombra al
        # verse encajada (esquinas_gtk.py): mas pasadas para que todas acaben en su sitio
        for ms in (250, 600, 1100):
            GLib.timeout_add(ms, lambda: self.vivo and self.rad.colocar(self.celdas) and False)
        for w, _r in self.celdas:
            for sig in ("geometry-changed", "state-changed", "workspace-changed"):
                self.senales.append((w, w.connect(sig, lambda *_a: self.comprobar())))
        GLib.timeout_add(1500, self.empezar)             # tras las pasadas de colocacion

    def empezar(self):
        if self.vivo:
            self.vigilar = True
            self.comprobar()
        return False

    def comprobar(self):
        if not self.vivo or not self.vigilar:
            return
        vivas = Wnck.Screen.get_default().get_windows()
        for w, r in self.celdas:
            if w not in vivas:
                GLib.idle_add(lambda: self.reordenar(w) and False)
                return
            ws = w.get_workspace()
            if (w.is_minimized() or w.is_maximized() or w.is_fullscreen() or w.is_shaded()
                    or ws is None or ws.get_number() != self.n_ws):
                break
            l, rr, tp, b = self.rad.margenes(w.get_xid())
            x, y, ww, hh = w.get_geometry()
            vis = (x + l, y + tp, ww - l - rr, hh - tp - b)
            if any(abs(p - q) > TOLERANCIA for p, q in zip(vis, r)):
                break
        else:
            return
        GLib.idle_add(lambda: self.rad.mosaicos.get(self.n_ws) is self and self.rad.quitar_mosaico(self.n_ws) or False)

    def reordenar(self, cerrada):
        """Se cerro una de las ventanas: las demas vuelven a repartirse la pantalla."""
        if not self.vivo:
            return
        vivas = Wnck.Screen.get_default().get_windows()
        resto = [(w, r) for w, r in self.celdas if w is not cerrada and w in vivas]
        if self.rad.mosaicos.get(self.n_ws) is self:
            self.rad.quitar_mosaico(self.n_ws)
        else:
            self.destruir()
        if not resto:
            return
        grande = max(resto, key=lambda c: c[1][2] * c[1][3])[0]
        vs, n_ws, area = [w for w, _r in resto], self.n_ws, self.area
        GLib.timeout_add(120, lambda: self.rad.aplicar(vs, grande, n_ws=n_ws, area=area, activar=False) and False)

    def destruir(self):
        self.vivo = False
        for w, _r in self.celdas:
            marcar_mosaico(w.get_xid(), False)
        for w, sid in self.senales:
            try:
                w.disconnect(sid)
            except Exception:
                pass
        self.senales = []

def miniatura(w, maxw, maxh):
    """Miniatura de una ventana (Wnck) escalada en el servidor X, sin la sombra de las apps
    GTK con barra propia. None si no se puede."""
    try:
        if w.is_minimized():                              # no se esta dibujando: sin foto
            return None
        d = Gdk.Display.get_default()
        gw = GdkX11.X11Window.foreign_new_for_display(d, w.get_xid())
        if gw is None:
            return None
        l, r, t, b = Radial.margenes(w.get_xid())
        W, H = gw.get_width() - l - r, gw.get_height() - t - b
        if W < 2 or H < 2:
            return None
        k = min(maxw / W, maxh / H, 1.0)
        src = gw.create_similar_surface(cairo.CONTENT_COLOR, W, H)
        c = cairo.Context(src)
        Gdk.cairo_set_source_window(c, gw, -l, -t)
        c.paint()
        while k < 0.5:                                    # mitades: promedia de verdad
            nw, nh = max(1, src.get_width() // 2), max(1, src.get_height() // 2)
            t2 = src.create_similar(cairo.CONTENT_COLOR, nw, nh)
            c = cairo.Context(t2); c.scale(nw / src.get_width(), nh / src.get_height())
            c.set_source_surface(src, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint()
            src, k = t2, k * 2
        tw, th = max(1, int(src.get_width() * k)), max(1, int(src.get_height() * k))
        out = src.create_similar(cairo.CONTENT_COLOR, tw, th)
        c = cairo.Context(out); c.scale(tw / src.get_width(), th / src.get_height())
        c.set_source_surface(src, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint()
        return out
    except Exception:
        return None


def icono_app(w, tam):
    tema = Gtk.IconTheme.get_default()
    for n in (w.get_class_group_name(), w.get_class_instance_name()):
        if not n:
            continue
        for c in (n, n.lower(), n.lower().replace(" ", "-")):
            if tema.has_icon(c):
                try:
                    return tema.load_icon(c, tam, Gtk.IconLookupFlags.FORCE_SIZE)
                except GLib.Error:
                    pass
    pb = w.get_icon()
    return pb.scale_simple(tam, tam, GdkPixbuf.InterpType.BILINEAR) if pb else None


class Selector(Gtk.Window):
    """ORDENAR: elegir la ventana que ira a la derecha. Miniaturas de cristal al estilo del menu."""
    TW, TH = 300, 188           # miniatura
    GAP = 26
    PAD = 34
    CAB = 96
    PIE = 44
    POR_FILA = 4

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK
                        | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.dibujar)
        self.connect("motion-notify-event", self.mover)
        self.connect("button-press-event", self.pulsar)
        self.connect("key-press-event", self.tecla)
        self.connect("grab-broken-event", lambda *_: self.cerrar() or False)
        self.abierta = False
        self.vs, self.minis, self.iconos = [], [], []
        self.sobre = -1
        self.p, self.t0, self.tick = 0.0, 0, None
        self.fondo = None
        self.set_default_size(10, 10)
        self.move(*FUERA)
        self.show_all()

    def medidas(self, n):
        cols = min(n, self.POR_FILA)
        filas = (n + self.POR_FILA - 1) // self.POR_FILA
        w = 2 * self.PAD + cols * self.TW + (cols - 1) * self.GAP
        h = self.CAB + filas * (self.TH + 52) + (filas - 1) * self.GAP + self.PIE
        return w, h

    def caja_de(self, i):
        n = len(self.vs)
        cols = min(n, self.POR_FILA)
        fila, col = divmod(i, self.POR_FILA)
        en_fila = min(cols, n - fila * self.POR_FILA)
        W, _ = self.medidas(n)
        x0 = (W - (en_fila * self.TW + (en_fila - 1) * self.GAP)) / 2
        return x0 + col * (self.TW + self.GAP), self.CAB + fila * (self.TH + 52 + self.GAP), self.TW, self.TH

    def abrir(self, cx, cy, vs, al_elegir):
        self.vs, self.al_elegir = list(vs), al_elegir
        # muchas ventanas: miniaturas mas pequenas para que el panel quepa en pantalla
        g0 = monitor_en(cx, cy).get_geometry()
        Selector.TW, Selector.TH = 300, 188
        for _ in range(8):
            w_, h_ = self.medidas(len(self.vs))
            if w_ <= g0.width - 120 and h_ <= g0.height - 140:
                break
            Selector.TW, Selector.TH = int(Selector.TW * 0.85), int(Selector.TH * 0.85)
        self.minis = [miniatura(w, self.TW, self.TH) for w in self.vs]
        self.iconos = [icono_app(w, 22) for w in self.vs]
        self.grandes = [icono_app(w, 64) if m is None else None for w, m in zip(self.vs, self.minis)]
        self.estados = [("MINIMIZADA" if w.is_minimized() else "PANTALLA COMPLETA" if w.is_fullscreen()
                         else "") for w in self.vs]
        W, Hh = self.medidas(len(self.vs))
        self.W, self.H = W, Hh
        M = 40
        self.resize(W + 2 * M, Hh + 2 * M)
        self.set_size_request(W + 2 * M, Hh + 2 * M)
        g = monitor_en(cx, cy).get_geometry()
        x = int(min(max(cx - W / 2 - M, g.x), g.x + g.width - W - 2 * M))
        y = int(min(max(cy - Hh / 2 - M, g.y + 28 - M), g.y + g.height - Hh - 2 * M))
        try:
            sup, k = esmerilar(x, y, W + 2 * M, Hh + 2 * M)
            self.fondo = (sup, sup.get_width() / (W + 2 * M))
        except Exception:
            self.fondo = None
        act = Wnck.Screen.get_default().get_active_window()
        self.sobre = self.vs.index(act) if act in self.vs else 0
        self.abierta, self.p, self.t0 = True, 0.0, time.monotonic()
        self.move(x, y)
        self.get_window().raise_()
        self.intentos = 0
        GLib.timeout_add(10, self.agarrar)
        if self.tick is None:
            self.tick = self.add_tick_callback(self.paso)

    def agarrar(self):
        if not self.abierta:
            return False
        st = Gdk.Display.get_default().get_default_seat().grab(
            self.get_window(), Gdk.SeatCapabilities.ALL, False, None, None, None, None)
        if st == Gdk.GrabStatus.SUCCESS:
            return False
        self.intentos += 1
        return self.intentos < 40

    def cerrar(self, elegida=None):
        if not self.abierta:
            return
        self.abierta = False
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.move(*FUERA)
        self.fondo, self.minis = None, []
        if elegida is not None:
            Gdk.Display.get_default().sync()
            GLib.timeout_add(40, lambda: self.al_elegir(self.vs[elegida]) and False)

    def paso(self, w, reloj):
        self.p = min(1.0, (time.monotonic() - self.t0) / 0.18)
        self.queue_draw()
        if self.p >= 1:
            self.tick = None
            return False
        return True

    def tile_en(self, x, y):
        x -= 40; y -= 40
        for i in range(len(self.vs)):
            bx, by, bw, bh = self.caja_de(i)
            if bx - 8 <= x <= bx + bw + 8 and by - 8 <= y <= by + bh + 44:
                return i
        return -1

    def txt(self, cr, s, x, y, fuente, tam, color, alfa, esp=0, ancho=None, centro=True):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(f"{fuente} {tam}"))
        if esp:
            at = Pango.AttrList(); at.insert(Pango.attr_letter_spacing_new(int(esp * Pango.SCALE))); lay.set_attributes(at)
        if ancho:
            lay.set_width(int(ancho * Pango.SCALE)); lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_text(s, -1)
        log = lay.get_pixel_extents()[1]
        cr.move_to(x - log.width / 2 if centro else x, y - log.height / 2)
        cr.set_source_rgba(*color, alfa)
        PangoCairo.show_layout(cr, lay)
        return log.width

    @staticmethod
    def redondo(cr, x, y, w, h, r):
        cr.new_sub_path()
        cr.arc(x + w - r, y + r, r, -math.pi / 2, 0); cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
        cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi); cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()

    def dibujar(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE); cr.set_source_rgba(0, 0, 0, 0); cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not self.abierta:
            return True
        a = ease_out(self.p)
        W, Hh = self.W, self.H
        cr.translate(40, 40 + 14 * (1 - a))
        for k in range(8, 0, -1):
            cr.save(); cr.translate(0, 10); cr.new_path(); self.redondo(cr, 0, 0, W, Hh, 18 + k * 2.5)
            cr.set_source_rgba(0, 0, 0, 0.03 * a); cr.set_line_width(k * 5); cr.stroke(); cr.restore()
        cr.save(); cr.new_path(); self.redondo(cr, 0, 0, W, Hh, 18); cr.clip()
        if self.fondo:
            sup, k = self.fondo
            cr.save(); cr.translate(-40, -40); cr.scale(1 / k, 1 / k)
            cr.set_source_surface(sup, 0, 0); cr.get_source().set_filter(cairo.FILTER_GOOD); cr.paint_with_alpha(a); cr.restore()
        cr.set_source_rgba(0, 0, 0, 0.55 * a); cr.paint()
        cr.restore()
        cr.new_path(); self.redondo(cr, 0, 0, W, Hh, 18); cr.set_source_rgba(1, 1, 1, 0.10 * a); cr.set_line_width(1.2); cr.stroke()

        self.txt(cr, "A LA DERECHA", W / 2, 40, "Dune Rise", 14, CREMA, a, esp=5)
        self.txt(cr, "elige la ventana que ocupará el lado derecho", W / 2, 68, "Overpass", 10, ARENA_SEC, 0.8 * a)
        g = cairo.LinearGradient(30, 0, W - 30, 0)
        g.add_color_stop_rgba(0, *ARENA, 0); g.add_color_stop_rgba(0.5, *ARENA, 0.35 * a); g.add_color_stop_rgba(1, *ARENA, 0)
        cr.set_source(g); cr.rectangle(30, self.CAB - 14, W - 60, 1); cr.fill()

        for i, v in enumerate(self.vs):
            bx, by, bw, bh = self.caja_de(i)
            on = i == self.sobre
            q = max(0.0, min(1.0, (self.p - i * 0.05) / 0.6)) if self.p < 1 else 1.0
            # miniatura centrada en su caja
            mini = self.minis[i] if i < len(self.minis) else None
            cr.save(); cr.new_path(); self.redondo(cr, bx, by, bw, bh, 10); cr.clip()
            cr.set_source_rgba(1, 1, 1, 0.05 * q); cr.paint()
            if mini is not None:
                mw, mh = mini.get_width(), mini.get_height()
                cr.set_source_surface(mini, bx + (bw - mw) / 2, by + (bh - mh) / 2)
                cr.paint_with_alpha(q * (1 if on else 0.62))
            elif self.grandes[i] is not None:                    # minimizada: su icono en grande
                gi_ = self.grandes[i]
                Gdk.cairo_set_source_pixbuf(cr, gi_, bx + (bw - 64) / 2, by + (bh - 64) / 2 - 10)
                cr.paint_with_alpha(q * (1 if on else 0.6))
            if self.estados[i]:
                self.txt(cr, self.estados[i], bx + bw / 2, by + bh - 22, "Dune Rise", 8.5,
                         DORADO if on else ARENA_SEC, q * 0.9, esp=3)
            cr.restore()
            cr.new_path(); self.redondo(cr, bx + 0.5, by + 0.5, bw - 1, bh - 1, 10)
            if on:
                cr.set_source_rgba(*DORADO, q); cr.set_line_width(2.5)
            else:
                cr.set_source_rgba(1, 1, 1, 0.12 * q); cr.set_line_width(1)
            cr.stroke()
            # esquema del resultado (pantalla con el lado derecho en dorado)
            if on:
                sx, sy, sw, sh = bx + bw - 52, by + 10, 42, 28
                cr.rectangle(sx, sy, sw, sh); cr.set_source_rgba(0, 0, 0, 0.6 * q); cr.fill()
                der = 0.5 if len(self.vs) == 2 else 0.55
                if len(self.vs) == 4:
                    cr.rectangle(sx + sw / 2 + 1, sy + 1, sw / 2 - 2, sh / 2 - 2)
                else:
                    cr.rectangle(sx + sw * (1 - der) + 1, sy + 1, sw * der - 2, sh - 2)
                cr.set_source_rgba(*DORADO, 0.9 * q); cr.fill()
                cr.rectangle(sx + 0.5, sy + 0.5, sw - 1, sh - 1); cr.set_source_rgba(*CREMA, 0.6 * q); cr.set_line_width(1); cr.stroke()
            # icono + nombre
            nombre = (v.get_name() or v.get_class_group_name() or "?")
            ic = self.iconos[i] if i < len(self.iconos) else None
            ty = by + bh + 24
            ancho_txt = bw - 40
            if ic is not None:
                Gdk.cairo_set_source_pixbuf(cr, ic, bx + 4, ty - 11)
                cr.paint_with_alpha(q)
            self.txt(cr, nombre, bx + 34, ty, "Overpass SemiBold" if on else "Overpass", 10.5,
                     DORADO if on else CREMA, q * (1 if on else 0.8), ancho=ancho_txt, centro=False)
            self.txt(cr, str(i + 1), bx + bw - 10, ty, "Overpass SemiBold", 9, ARENA_SEC, 0.5 * q)
        self.txt(cr, "CLIC O 1-9 PARA ELEGIR  ·  ESC PARA CANCELAR", W / 2, Hh - self.PIE / 2,
                 "Overpass SemiBold", 7.5, ARENA_SEC, 0.5 * a, esp=2)
        return True

    def mover(self, w, e):
        i = self.tile_en(e.x, e.y)
        if i >= 0 and i != self.sobre:
            self.sobre = i
            self.queue_draw()
        return True

    def pulsar(self, w, e):
        if e.type != Gdk.EventType.BUTTON_PRESS:
            return True
        i = self.tile_en(e.x, e.y)
        self.cerrar(i if (e.button == 1 and i >= 0) else None)
        return True

    def tecla(self, w, e):
        k, n = e.keyval, len(self.vs)
        if k == Gdk.KEY_Escape:
            self.cerrar()
        elif Gdk.KEY_1 <= k < Gdk.KEY_1 + min(n, 9):
            self.cerrar(k - Gdk.KEY_1)
        elif k in (Gdk.KEY_Right, Gdk.KEY_Tab, Gdk.KEY_Down):
            self.sobre = (self.sobre + 1) % n; self.queue_draw()
        elif k in (Gdk.KEY_Left, Gdk.KEY_ISO_Left_Tab, Gdk.KEY_Up):
            self.sobre = (self.sobre - 1) % n; self.queue_draw()
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) and self.sobre >= 0:
            self.cerrar(self.sobre)
        return True


def main():
    proteger_x()
    try:
        pid = int(open(PIDF).read())
        if pid != os.getpid() and "radial.py" in open(f"/proc/{pid}/cmdline").read():
            print("ya en marcha:", pid)
            return
    except (OSError, ValueError):
        pass
    with open(PIDF, "w") as f:
        f.write(str(os.getpid()))
    r = Radial()

    def salir(*_):
        try:
            r.hijo.terminate()
        except Exception:
            pass
        Gtk.main_quit()
        return False
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, salir)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGINT, salir)

    def prueba():                                   # kill -USR1: abrir en el puntero (pruebas)
        if r.estado == "cerrado":
            _s, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
            r.abrir(x, y, 0)
        else:
            r.cerrar()
        return True
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, prueba)

    def prueba_lista():                             # kill -USR2: lista del portapapeles (pruebas)
        if r.lista.abierta:
            r.lista.cerrar()
        else:
            _s, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
            r.lista.abrir(x, y)
        return True
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, prueba_lista)

    def prueba_selector():                          # kill -HUP: selector de ORDENAR SIN aplicar (pruebas)
        if r.selector.abierta:
            r.selector.cerrar()
            return True
        _s, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
        vs = r.ventanas_a_ordenar()
        if not vs:
            print("prueba: no hay ventanas", flush=True)
            return True
        r.selector.abrir(x, y, vs, lambda v: print("elegida (prueba):", v.get_name(), flush=True))
        return True
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGHUP, prueba_selector)

    def ordenar_barra():                            # kill -WINCH (doble clic en la barra de arriba):
        if r.selector.abierta:                      # ORDENAR solo con las NO minimizadas
            return True
        _s, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
        r.cx, r.cy = x, y
        r.ordenar(solo_visibles=True)
        return True
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGWINCH, ordenar_barra)
    Gtk.main()


if __name__ == "__main__":
    main()
