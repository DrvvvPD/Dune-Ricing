#!/usr/bin/env python3
"""Pantalla de acceso dentro de la sesion: el sistema solar (diseño del 2026-11-12).

Tapa todo el escritorio con el fondo desenfocado, oscuro y en grises, estrellas y el
sistema solar en 3D (posiciones reales de hoy, orbitas de puntos). No hay caja ni
linea: cada tecla enciende un planeta, de fuera hacia dentro, y lo pone a orbitar;
borrar lo apaga; Enter: el sol se enciende y la pantalla se desvanece. Error: se
apagan de dentro a fuera y el sol parpadea en terracota. Captura teclado y raton;
la contraseña se comprueba con PAM (servicio "login"). Ligera: todo lo fijo se pinta
una vez y se guarda en ~/.cache/acceso; en reposo no se redibuja nada.

Se lanza desde ~/.xprofile. Si algo fallara y no dejara entrar: Ctrl+Alt+F3, entrar
en la consola y `pkill -f acceso.py` (o Ctrl+Alt+F7 para volver).
Pruebas sin tocar el escritorio: ACCESO_PRUEBA=clave DISPLAY=:9 python3 acceso.py
(en un Xephyr; con ACCESO_PRUEBA la clave es esa y no se usa PAM).
Dejar la base hecha (tras cambiar el fondo): python3 acceso.py --preparar
"""
import bisect, ctypes, ctypes.util, hashlib, math, os, pwd, subprocess, sys, threading, time, warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib
import cairo
PIDF = "/tmp/acceso-%d.pid" % os.getuid()
LISTO = "/tmp/acceso-listo-%d" % os.getuid()    # existe en cuanto la ventana esta pintada (~/.xprofile lo espera)
T_INICIO = time.monotonic()
CACHE = os.path.expanduser("~/.cache/acceso")
PRUEBA = os.environ.get("ACCESO_PRUEBA")
USUARIO = pwd.getpwuid(os.getuid()).pw_name

MAX = 128                              # caracteres de contraseña como mucho
DIGITOS = 4                            # largo de la contraseña: con DIGITOS teclas se encienden todos los planetas
SALIR = "salir"                        # tecla Windows + esto: cierra sin contraseña (provisional)
MODIFICADORAS = {Gdk.KEY_Shift_L, Gdk.KEY_Shift_R, Gdk.KEY_Caps_Lock, Gdk.KEY_ISO_Level3_Shift,
                 Gdk.KEY_Num_Lock}


# ---------------- PAM (libpam por ctypes) ----------------
class PamMessage(ctypes.Structure):
    _fields_ = [("msg_style", ctypes.c_int), ("msg", ctypes.c_char_p)]


class PamResponse(ctypes.Structure):
    _fields_ = [("resp", ctypes.c_char_p), ("resp_retcode", ctypes.c_int)]


CONV_FUNC = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.POINTER(PamMessage)),
                             ctypes.POINTER(ctypes.POINTER(PamResponse)), ctypes.c_void_p)


class PamConv(ctypes.Structure):
    _fields_ = [("conv", CONV_FUNC), ("appdata_ptr", ctypes.c_void_p)]


def pam_ok(usuario, clave):
    """True si la contraseña es la de inicio de sesion del usuario."""
    if PRUEBA is not None:
        time.sleep(0.4)
        return clave == PRUEBA
    libpam = ctypes.CDLL(ctypes.util.find_library("pam"))
    libc = ctypes.CDLL(ctypes.util.find_library("c"))
    libc.calloc.restype = ctypes.c_void_p
    libc.calloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
    libc.strdup.restype = ctypes.c_void_p
    libc.strdup.argtypes = [ctypes.c_char_p]
    libpam.pam_start.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.POINTER(PamConv), ctypes.POINTER(ctypes.c_void_p)]
    libpam.pam_authenticate.argtypes = [ctypes.c_void_p, ctypes.c_int]
    libpam.pam_end.argtypes = [ctypes.c_void_p, ctypes.c_int]
    secreto = clave.encode()

    def conv(n, mensajes, respuestas, _):
        # PAM libera la memoria de las respuestas: hay que pedirla con calloc/strdup
        arr = libc.calloc(n, ctypes.sizeof(PamResponse))
        respuestas[0] = ctypes.cast(arr, ctypes.POINTER(PamResponse))
        for i in range(n):
            if mensajes[i].contents.msg_style == 1:             # PAM_PROMPT_ECHO_OFF: la contraseña
                respuestas[0][i].resp = ctypes.cast(libc.strdup(secreto), ctypes.c_char_p)
        return 0

    h = ctypes.c_void_p()
    conversacion = PamConv(CONV_FUNC(conv), None)
    if libpam.pam_start(b"login", usuario.encode(), ctypes.byref(conversacion), ctypes.byref(h)) != 0:
        return False
    r = libpam.pam_authenticate(h, 0)
    libpam.pam_end(h, r)
    return r == 0



# ---------------- el sistema solar ----------------
# elementos keplerianos aproximados (J2000, Standish): a, e, I, L, varpi, Omega, dL/siglo
# + tamaño de dibujo y tono de gris. Orden del sol hacia fuera.
PLANETAS = [
    ("MERCURIO", (0.38709927, 0.20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593, 149472.67411175), 1.5, .55),
    ("VENUS",    (0.72333566, 0.00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255, 58517.81538729), 2.2, .85),
    ("TIERRA",   (1.00000261, 0.01671123, -0.00001531, 100.46457166, 102.93768193, 0.0, 35999.37244981), 2.4, .95),
    ("MARTE",    (1.52371034, 0.09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891, 19140.30268499), 1.9, .62),
    ("JUPITER",  (5.20288700, 0.04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909, 3034.74612775), 3.4, .80),
    ("SATURNO",  (9.53667594, 0.05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448, 1222.49362201), 2.8, .74),
    ("URANO",    (19.18916464, 0.04725744, 0.77263783, 313.23810451, 170.95427630, 74.01692503, 428.48202785), 2.3, .66),
    ("NEPTUNO",  (30.06992276, 0.00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574, 218.45945325), 2.2, .58),
    ("PLUTON",   (39.48211675, 0.24882730, 17.14001206, 238.92903833, 224.06891629, 110.30393684, 145.20780515), 1.2, .50),
]
VEL = [60, 45, 36, 28, 18, 14, 10, 8, 6]       # grados/s cuando estan encendidos (los de dentro, mas rapidos)
ELEV, PERSP, R_LOG, KP, SOL = 36, 2.1, 340, 3.0, 1.65
ORO = (1.0, 0.76, 0.32)
ROJO = (0.851, 0.502, 0.373)
OSCURO = 0.742
ESTELA = 50.0                                   # grados de estela tras cada planeta encendido
T_ENC = 0.30                                    # s que tarda un planeta en encenderse/apagarse
QUIETO = 30                                     # s sin teclas: se borra lo escrito
VERSION = "sistema-v2-negro"
PASOS = [3.6, 3.6, 3.0, 3.6, 3.6, 3.6, 3.6, 3.6, 5.0]   # separacion de los puntos de cada orbita
TRAMOS = 6


def gris(v):
    return (v, v * 0.96, v * 0.90)


def helio(el, L):
    """Posicion heliocentrica (x, y, z) en UA del punto de la orbita con longitud media L
    (inclinaciones x3 para que se lea el 3D; Pluton x1.4)."""
    a, e, I, _, w, O, _ = el
    M = math.radians((L - w) % 360)
    E = M
    for _ in range(6):
        E = E - (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
    xp, yp = a * (math.cos(E) - e), a * math.sqrt(1 - e * e) * math.sin(E)
    om, O_, I_ = math.radians(w - O), math.radians(O), math.radians(I)
    co, so, cO, sO, cI, sI = math.cos(om), math.sin(om), math.cos(O_), math.sin(O_), math.cos(I_), math.sin(I_)
    x = (co * cO - so * sO * cI) * xp + (-so * cO - co * sO * cI) * yp
    y = (co * sO + so * cO * cI) * xp + (-so * sO + co * cO * cI) * yp
    z = ((so * sI) * xp + (co * sI) * yp) * (1.4 if I > 10 else 3)
    return x, y, z


class Escena:
    """Geometria en unidades logicas (las de la maqueta: pantalla 2160x1440 con zoom S)."""
    def __init__(self, W, H):
        self.S = 1.32 * H / 1440
        self.cx, self.cy = W / 2 / self.S, (H / 2 - 120 * H / 1440) / self.S
        self.se, self.ce = math.sin(math.radians(ELEV)), math.cos(math.radians(ELEV))
        T = (time.time() - 946728000) / 86400 / 36525           # siglos desde J2000
        self.L0 = [(el[3] + el[6] * T) % 360 for _, el, _, _ in PLANETAS]
        self.orb = [[self.proy(i, helio(el, j / 2)) for j in range(721)] for i, (_, el, _, _) in enumerate(PLANETAS)]
        self.puntos = [self.puntear(i) for i in range(len(PLANETAS))]
        self.Ls = [[p[0] for p in pts] for pts in self.puntos]
        self.acum = []
        for o in self.orb:
            a, c = [0.0], 0.0
            for (x0, y0, _, _), (x1, y1, _, _) in zip(o, o[1:]):
                c += math.hypot(x1 - x0, y1 - y0)
                a.append(c)
            self.acum.append(a)
        xs = [p[0] for o in self.orb for p in o] + [self.plano(1.13, a / 10)[0] for a in range(63)]
        ys = [p[1] for o in self.orb for p in o] + [self.plano(1.13, a / 10)[1] for a in range(63)]
        m = 40                                                       # halos, varillas, Saturno
        self.caja = tuple(int(v) for v in ((min(xs) - m) * self.S, (min(ys) - m) * self.S,
                                           (max(xs) - min(xs) + 2 * m) * self.S, (max(ys) - min(ys) + 2 * m) * self.S))

    def radio(self, i):
        return 0.20 + 0.80 * (i / 8) ** 0.85

    def proy(self, i, p):
        x, y, z = p
        d = math.sqrt(x * x + y * y + z * z) or 1
        r = self.radio(i)
        x, y, z = x / d * r, y / d * r, z / d * r
        Yv, D = y * self.se + z * self.ce, y * self.ce - z * self.se
        k = PERSP / (PERSP + D)
        return self.cx + x * R_LOG * k, self.cy - Yv * R_LOG * k, D, k

    def plano(self, rr, ang):
        x, y = rr * math.cos(ang), rr * math.sin(ang)
        Yv, D = y * self.se, y * self.ce
        k = PERSP / (PERSP + D)
        return self.cx + x * R_LOG * k, self.cy - Yv * R_LOG * k, D

    def puntear(self, i):
        """Los puntos de la orbita a paso constante en pantalla: (L, x, y, D, k)."""
        paso = PASOS[i]
        pts, out, acc = self.orb[i], [], 0.0
        for j in range(len(pts) - 1):
            (x0, y0, d0, k0), (x1, y1, d1, k1) = pts[j], pts[j + 1]
            seg = math.hypot(x1 - x0, y1 - y0)
            t = acc
            while t <= seg:
                f = t / seg if seg else 0
                out.append(((j + f) / 2, x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, d0 + (d1 - d0) * f, k0 + (k1 - k0) * f))
                t += paso
            acc = t - seg
        return out

    def planeta(self, i, av):
        L = (self.L0[i] + av) % 360
        p = helio(PLANETAS[i][1], L)
        f = math.sqrt(sum(c * c for c in p)) / (math.hypot(p[0], p[1]) or 1)
        return L, self.proy(i, p), self.proy(i, (p[0] * f, p[1] * f, 0))


def _puntos(cr, pts, paso, a0, r0):
    acc = 0.0
    for (x0, y0, d0), (x1, y1, d1) in zip(pts, pts[1:]):
        seg = math.hypot(x1 - x0, y1 - y0)
        t = acc
        while t <= seg:
            f = t / seg if seg else 0
            d = d0 + (d1 - d0) * f
            cr.arc(x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, r0, 0, 2 * math.pi)
            cr.set_source_rgba(0.86, 0.83, 0.77, a0 * (0.35 + 0.65 * (1 - (d + 1.1) / 2.2)))
            cr.fill()
            t += paso
        acc = t - seg


def pintar_base(cr, W, H, esc, fondo):
    """Todo lo que no se mueve: fondo oscuro y en grises, estrellas, plano y orbitas."""
    # fondo negro puro, sin fondo de pantalla ni velos
    cr.set_source_rgb(0, 0, 0)
    cr.paint()
    import random
    Z = 1.6
    w, h = W / Z, H / Z
    cr.save()
    cr.scale(Z, Z)
    rnd = random.Random(7)
    for _ in range(int(55 * w * h / (245 * 245))):
        x, y = rnd.uniform(6, w - 6), rnd.uniform(6, h)
        k = rnd.random()
        cr.set_source_rgba(0.85, 0.92, 1.0, 0.18 + 0.5 * k * k)
        cr.arc(x, y, 0.35 + 0.75 * k ** 3, 0, 2 * math.pi)
        cr.fill()
        if k > 0.93:
            for dx, dy in ((1, 0), (0, 1)):
                gl = cairo.LinearGradient(x - dx * 4, y - dy * 4, x + dx * 4, y + dy * 4)
                gl.add_color_stop_rgba(0, 0.85, 0.92, 1, 0)
                gl.add_color_stop_rgba(0.5, 0.85, 0.92, 1, 0.45)
                gl.add_color_stop_rgba(1, 0.85, 0.92, 1, 0)
                cr.set_source(gl)
                cr.set_line_width(0.5)
                cr.move_to(x - dx * 4, y - dy * 4)
                cr.line_to(x + dx * 4, y + dy * 4)
                cr.stroke()
    cr.restore()
    cr.set_operator(cairo.OPERATOR_HSL_SATURATION)              # blanco y negro
    cr.set_source_rgb(0.5, 0.5, 0.5)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.set_source_rgba(0.55, 0.50, 0.45, 0.025)
    cr.paint()
    # el plano y las orbitas, en unidades logicas
    S = esc.S
    cr.save()
    cr.scale(S, S)
    cr.save()
    cr.translate(esc.cx, esc.cy)
    cr.scale(1, esc.se)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, R_LOG * 1.05)
    g.add_color_stop_rgba(0, *gris(0.85), 0.035)
    g.add_color_stop_rgba(0.5, *gris(0.85), 0.012)
    g.add_color_stop_rgba(1, *gris(0.85), 0)
    cr.arc(0, 0, R_LOG * 1.05, 0, 2 * math.pi)
    cr.set_source(g)
    cr.fill()
    cr.restore()
    for j in range(4):
        a = j * math.pi / 2
        _puntos(cr, [esc.plano(0.10 + 0.95 * t / 40, a) for t in range(41)], 5, 0.18, 0.42)
    _puntos(cr, [esc.plano(1.08, math.radians(d / 2)) for d in range(0, 721)], 2.6, 0.26, 0.45)
    for j in range(12):
        a = j * math.pi / 6
        _puntos(cr, [esc.plano(1.08 + 0.05 * t / 4, a) for t in range(5)], 1.8, 0.40, 0.45)
    for i, pts in enumerate(esc.puntos):
        col = (0.98, 0.95, 0.88) if i == 2 else (0.86, 0.83, 0.77)
        for L, x, y, d, k in pts:
            luz = 0.35 + 0.65 * (1 - (d + 1.0) / 2.0)
            a, r = ((0.60 if i == 2 else 0.42) * luz * 0.62, (0.62 if i == 2 else 0.50) * k)
            cr.arc(x, y, r, 0, 2 * math.pi)
            cr.set_source_rgba(*col, a)
            cr.fill()
    cr.restore()


def base_en_cache(W, H, esc):
    """La base entera se guarda en ~/.cache/acceso (una vez por fondo y tamaño de pantalla)."""
    clave = hashlib.sha1(f"negro{W}x{H}{VERSION}".encode()).hexdigest()[:16]
    hecho = os.path.join(CACHE, f"base-{clave}.png")
    if os.path.exists(hecho):
        try:
            return cairo.ImageSurface.create_from_png(hecho)
        except Exception:
            pass
    fondo = None
    sf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    pintar_base(cairo.Context(sf), W, H, esc, fondo)
    try:
        os.makedirs(CACHE, exist_ok=True)
        for f in os.listdir(CACHE):
            os.remove(os.path.join(CACHE, f))
        sf.write_to_png(hecho)
    except OSError:
        pass
    return sf


def fondo_pantalla():
    try:
        return subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-p",
                               "/backdrop/screen0/monitor0/workspace0/last-image"],
                              capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def suave(x):
    return 0.0 if x <= 0 else 1.0 if x >= 1 else x * x * (3 - 2 * x)


class Acceso(Gtk.Window):
    """Teclas: cada una enciende un planeta, de fuera hacia dentro, y lo pone a orbitar.
    Borrar: se apaga el ultimo y se frena. Mas de 9: todo acelera. Enter: el sol se
    enciende y la pantalla se desvanece. Error: se apagan de dentro a fuera y el sol
    parpadea en terracota. Sin nada encendido no se redibuja nada (0 % CPU)."""

    def __init__(self):
        super().__init__(type=Gtk.WindowType.POPUP)                # sin gestor de ventanas: no se mueve ni se cierra
        scr = self.get_screen()
        self.W, self.H = scr.get_width(), scr.get_height()
        self.set_default_size(self.W, self.H)
        self.move(0, 0)
        self.set_app_paintable(True)
        self.set_keep_above(True)
        self.set_wmclass("acceso", "Acceso")
        self.esc = Escena(self.W, self.H)
        n = len(PLANETAS)
        self.enc = [0.0] * n                                         # 0..1 encendido
        self.av = [0.0] * n                                          # grados avanzados
        self.apagar_en = [0.0] * n                                   # error: cuando se apaga cada uno
        self.clave = ""
        self.desde = [0.0] * n                                       # cuando empieza a encenderse cada uno
        self.n_prev = 0
        self.estado = "escribiendo"                                  # escribiendo / comprobando / error / dentro
        self.t_estado = 0.0
        self.t_tecla = time.monotonic()
        self.base = None
        self.anim = None
        self.t_prev = 0.0
        self.add_events(Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self.dibujar)
        self.connect("key-press-event", self.tecla)
        self.connect("map-event", lambda *_: GLib.idle_add(self.agarrar))
        GLib.timeout_add(150, self.arriba)

    # --- que nada se use mientras esta puesta
    def agarrar(self, intento=0):
        gw = self.get_window()
        if gw is None:
            return False
        seat = Gdk.Display.get_default().get_default_seat()
        r = seat.grab(gw, Gdk.SeatCapabilities.ALL, True, None, None, None, None)
        if r != Gdk.GrabStatus.SUCCESS:                             # otro programa tiene el teclado: reintenta
            if intento < 600:
                GLib.timeout_add(100, self.agarrar, intento + 1)
            else:
                print("acceso: no pude capturar el teclado", r, file=sys.stderr)
        return False

    def arriba(self):
        """Por encima de todo (otras ventanas sin gestor, como las del escritorio, se suben solas)."""
        if self.estado == "dentro":
            return False
        gw = self.get_window()
        if gw is not None:
            gw.raise_()
        if time.monotonic() - T_INICIO > 30 and not getattr(self, "lento", False):
            self.lento = True                                       # pasado el arranque, mas tranquilo
            GLib.timeout_add(400, self.arriba)
            return False
        if self.clave and self.estado == "escribiendo" and time.monotonic() - self.t_tecla > QUIETO:
            self.clave = ""                                          # nadie escribe: se olvida y se apaga
            self.n_prev = 0
            self.animar()
        return True

    # --- teclado
    def tecla(self, w, e):
        if self.estado in ("comprobando", "dentro"):
            return True
        k = e.keyval
        # salida provisional: tecla Windows y luego "salir" (sin Intro) cierra la pantalla
        if k in (Gdk.KEY_Super_L, Gdk.KEY_Super_R):
            self.atajo, self.t_atajo = "", time.monotonic()
            return True
        if getattr(self, "atajo", None) is not None:
            if e.is_modifier or k in MODIFICADORAS:                # Mayus/Bloq Mayus no cortan el atajo
                return True
            u = Gdk.keyval_to_unicode(k)
            c = chr(u).lower() if u >= 32 else ""
            if time.monotonic() - self.t_atajo < 5 and c and SALIR.startswith(self.atajo + c):
                self.atajo += c
                if self.atajo == SALIR:
                    self.atajo = None
                    self.resultado(True)
                return True
            self.atajo = None                                      # no era "salir": la tecla cuenta normal
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_ISO_Enter):
            if self.clave:
                self.comprobar()
        elif k == Gdk.KEY_BackSpace:
            self.clave = "" if e.state & Gdk.ModifierType.CONTROL_MASK else self.clave[:-1]
        elif k == Gdk.KEY_Escape or (k == Gdk.KEY_u and e.state & Gdk.ModifierType.CONTROL_MASK):
            self.clave = ""
        else:
            c = Gdk.keyval_to_unicode(k)
            if c >= 32 and c != 127 and len(self.clave) < MAX and not (e.state & Gdk.ModifierType.CONTROL_MASK):
                self.clave += chr(c)
        if self.estado == "error":
            self.estado = "escribiendo"
        self.t_tecla = time.monotonic()
        self.escalonar()
        self.animar()
        return True

    def comprobar(self):
        self.estado, self.t_estado = "comprobando", time.monotonic()
        clave = self.clave
        self.animar()
        GLib.idle_add(lambda: self.capa_luz() and False)              # se sube mientras PAM comprueba

        def hilo():
            ok = False
            try:
                ok = pam_ok(USUARIO, clave)
            except Exception as err:
                print("acceso: PAM:", err, file=sys.stderr)
            GLib.idle_add(self.resultado, ok)
        threading.Thread(target=hilo, daemon=True).start()

    def resultado(self, ok):
        ahora = time.monotonic()
        self.clave = ""
        self.n_prev = 0
        if ok:
            self.estado, self.t_estado = "dentro", ahora
            Gdk.Display.get_default().get_default_seat().ungrab()
        else:
            self.estado, self.t_estado = "error", ahora
            for i in range(len(PLANETAS)):                         # se apagan de dentro hacia fuera
                self.apagar_en[i] = ahora + i * 0.07
        self.animar()
        return False

    # --- animacion: un temporizador a 25 fps que solo corre mientras algo se mueve
    def encendidos(self):
        """Cuantos planetas tocan con lo escrito: DIGITOS teclas = los 9 (de 2 en 2 o de 3 en 3)."""
        n = len(PLANETAS)
        return min(n, int(len(self.clave) * n / DIGITOS + 0.5))

    def escalonar(self):
        """Los que se encienden con la misma tecla salen uno tras otro, de fuera hacia dentro."""
        c, ahora = self.encendidos(), time.monotonic()
        n = len(PLANETAS)
        for j, r in enumerate(range(self.n_prev, c)):
            self.desde[n - 1 - r] = ahora + 0.09 * j
        self.n_prev = c

    def objetivo(self, i, ahora):
        if self.estado == "error":
            return 0.0 if ahora >= self.apagar_en[i] else self.enc[i]
        if self.estado in ("comprobando", "dentro"):
            return 1.0 if self.enc[i] > 0.01 else 0.0
        r = len(PLANETAS) - 1 - i                                   # 0 = Pluton
        return 1.0 if r < self.encendidos() and ahora >= self.desde[i] else 0.0

    def animar(self):
        if self.anim is None:
            self.t_prev = time.monotonic()
            self.anim = GLib.timeout_add(40, self.paso)     # 25 fps
        self.queue_draw()

    def paso(self):
        ahora = time.monotonic()
        dt = min(0.1, ahora - self.t_prev)
        self.t_prev = ahora
        n = len(PLANETAS)
        extra = 1 + min(1.5, 0.35 * max(0, len(self.clave) - DIGITOS))   # mas teclas de la cuenta: acelera
        if self.estado == "dentro":
            extra = 1 + 6 * suave((ahora - self.t_estado) / 1.2)
        vivo = False
        for i in range(n):
            o = self.objetivo(i, ahora)
            d = dt / T_ENC
            self.enc[i] = min(o, self.enc[i] + d) if o > self.enc[i] else max(o, self.enc[i] - d)
            self.av[i] += VEL[i] * self.enc[i] * extra * dt
            vivo |= self.enc[i] > 0.001 or o > 0 or ahora < self.desde[i]
        t = ahora - self.t_estado
        if self.estado == "dentro":
            if t > 0.5:
                self.set_opacity(1 - suave((t - 0.5) / 0.8))
            if t > 1.35:
                Gtk.main_quit()
                return False
            vivo = True
        elif self.estado == "comprobando":
            vivo = True
        elif self.estado == "error":
            vivo |= t < 0.8
        if self.estado == "dentro":
            self.queue_draw()
        else:
            self.queue_draw_area(*self.esc.caja)
        if not vivo:
            self.anim = None
            return False
        return True

    # --- dibujo
    def avisar_lista(self):
        """Ya se ve: el resto de la sesion puede arrancar detras."""
        Gdk.Display.get_default().flush()
        try:
            open(LISTO, "w").close()
        except OSError:
            pass
        threading.Thread(target=self.luz_en_hilo, daemon=True).start()   # sin parar el teclado
        return False

    def dibujar(self, w, cr):
        if self.base is None:
            img = base_en_cache(self.W, self.H, self.esc)
            self.base = self.get_window().create_similar_surface(cairo.CONTENT_COLOR, self.W, self.H)
            c = cairo.Context(self.base)                              # copia en el servidor X: pintarla es casi gratis
            c.set_source_surface(img, 0, 0)
            c.paint()
            GLib.idle_add(self.avisar_lista)
        cr.set_source_surface(self.base, 0, 0)
        cr.paint()
        ahora = time.monotonic()
        t = ahora - self.t_estado
        flash = suave(t / 0.45) if self.estado == "dentro" else 0.0
        rojo = 0.0
        if self.estado == "error" and t < 0.8:
            rojo = abs(math.sin(t * 16)) * (1 - t / 0.8)
        pulso = 0.12 * (0.5 - 0.5 * math.cos(t * 5)) if self.estado == "comprobando" else 0.0
        esc = self.esc
        cr.save()
        cr.scale(esc.S, esc.S)
        pls = []
        for i in range(len(PLANETAS)):
            L, p, pie = esc.planeta(i, self.av[i])
            pls.append((p[2], i, L, p, pie))
            if self.enc[i] > 0.01:
                self.estela(cr, i, L)
        pls.sort(reverse=True)
        for D, i, L, p, pie in pls:
            if D > 0:
                self.esfera(cr, i, p, pie)
        self.sol(cr, flash, rojo, pulso)
        for D, i, L, p, pie in pls:
            if D <= 0:
                self.esfera(cr, i, p, pie)
        cr.restore()
        if flash > 0:                                               # la luz del sol llena la pantalla
            cr.set_operator(cairo.OPERATOR_ADD)                      # (capa hecha una vez, aqui solo se suma)
            cr.set_source_surface(self.capa_luz(), 0, 0)
            cr.paint_with_alpha(flash)
            cr.set_operator(cairo.OPERATOR_OVER)
        return True

    def luz_en_hilo(self):
        """El destello del sol a 1/4 de resolucion (degradados suaves: no se nota), en otro hilo."""
        q = 4
        w, h = self.W // q + 1, self.H // q + 1
        img = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        c = cairo.Context(img)
        c.set_source_rgb(0, 0, 0)
        c.paint()
        c.scale(1 / q, 1 / q)
        sx, sy = self.esc.cx * self.esc.S, self.esc.cy * self.esc.S
        c.set_operator(cairo.OPERATOR_ADD)
        for rad, a in ((self.W * 0.9, 0.22), (420 * self.H / 1440, 0.35), (160 * self.H / 1440, 0.55), (60 * self.H / 1440, 0.8)):
            g = cairo.RadialGradient(sx, sy, 0, sx, sy, rad)
            g.add_color_stop_rgba(0, 1.0, 0.86, 0.55, a)
            g.add_color_stop_rgba(0.35, 1.0, 0.72, 0.30, a * 0.35)
            g.add_color_stop_rgba(1, 1.0, 0.70, 0.30, 0)
            c.set_source(g)
            c.paint()
        img.flush()
        self.luz_peq = img

    def capa_luz(self):
        """Subida al servidor X a tamaño completo la primera vez que hace falta (Intro)."""
        if getattr(self, "luz", None) is None:
            img = getattr(self, "luz_peq", None)
            if img is None:                                         # aun no estaba: se hace ya
                self.luz_en_hilo()
                img = self.luz_peq
            self.luz = self.get_window().create_similar_surface(cairo.CONTENT_COLOR, self.W, self.H)
            c = cairo.Context(self.luz)
            c.scale(4, 4)
            c.set_source_surface(img, 0, 0)
            c.get_source().set_filter(cairo.FILTER_BILINEAR)
            c.paint()
        return self.luz

    def estela(self, cr, i, L):
        """Los puntos de la orbita recorridos en los ultimos ESTELA grados, encendidos
        (agrupados por brillo: un fill por grupo)."""
        e = self.enc[i]
        col = (0.98, 0.95, 0.88) if i == 2 else (0.86, 0.83, 0.77)
        pts, Ls = self.esc.puntos[i], self.esc.Ls[i]
        a0 = (L - ESTELA) % 360
        if a0 < L:
            tramo = pts[bisect.bisect_left(Ls, a0):bisect.bisect_right(Ls, L)]
        else:                                                       # la estela cruza los 0 grados
            tramo = pts[bisect.bisect_left(Ls, a0):] + pts[:bisect.bisect_right(Ls, L)]
        cubos = {}
        ka, kb, kr = (0.60, 0.35, 0.62) if i == 2 else (0.42, 0.50, 0.50)
        for Lp, x, y, d, k in tramo:
            s = (1 - ((L - Lp) % 360) / ESTELA) ** 1.6 * e
            a = ka * (0.35 + 0.65 * (1 - (d + 1.0) / 2.0)) * 0.4 * e + kb * s
            cubos.setdefault(round(min(1, a) * 16), []).append((x, y, kr * k + 0.30 * s))
        for q, lista in cubos.items():
            for x, y, r in lista:
                cr.new_sub_path()
                cr.arc(x, y, r, 0, 2 * math.pi)
            cr.set_source_rgba(*col, q / 16)
            cr.fill()

    def esfera(self, cr, i, p, pie):
        x, y, D, k = p
        nombre, _, sz, tono = PLANETAS[i]
        e = self.enc[i]
        r = sz * k * 1.15 * KP
        cx, cy = self.esc.cx, self.esc.cy
        if e > 0.02:                                                # halo de encendido
            g = cairo.RadialGradient(x, y, r * 0.9, x, y, r * 3.2)
            g.add_color_stop_rgba(0, 1.0, 0.93, 0.80, 0.22 * e)
            g.add_color_stop_rgba(1, 1.0, 0.93, 0.80, 0)
            cr.arc(x, y, r * 3.2, 0, 2 * math.pi)
            cr.set_source(g)
            cr.fill()
        col = tuple(c * (0.38 + 0.62 * e) for c in gris(tono))
        px, py = pie[0], pie[1]                                     # varilla de puntos hasta el plano
        largo = math.hypot(px - x, py - y)
        m = max(1, int(largo / 2.2))
        if m > 1:                                                   # degradado en vez de un fill por punto
            for q in range(1, m):
                f = q / m
                cr.new_sub_path()
                cr.arc(x + (px - x) * f, y + (py - y) * f, 0.42, 0, 2 * math.pi)
            g = cairo.LinearGradient(x, y, px, py)
            g.add_color_stop_rgba(0, 0.9, 0.87, 0.8, 0.40)
            g.add_color_stop_rgba(1, 0.9, 0.87, 0.8, 0.12)
            cr.set_source(g)
            cr.fill()
        cr.save()
        cr.translate(px, py)
        cr.scale(1, 0.45)
        cr.arc(0, 0, 1.6 * pie[3], 0, 2 * math.pi)
        cr.restore()
        cr.set_source_rgba(0.9, 0.87, 0.8, 0.22)
        cr.fill()
        cr.arc(x, y, r * 1.8, 0, 2 * math.pi)
        cr.set_source_rgba(*col, 0.05 * (0.6 + 0.4 * k))
        cr.fill()
        dx, dy = cx - x, cy - y
        dd = math.hypot(dx, dy) or 1
        hx, hy = x + dx / dd * r * 0.45, y + dy / dd * r * 0.45      # luz del sol
        g = cairo.RadialGradient(hx, hy, r * 0.1, x, y, r * 1.05)
        g.add_color_stop_rgb(0, *(min(1, c * 1.15 + 0.1) for c in col))
        g.add_color_stop_rgb(0.45, *col)
        g.add_color_stop_rgb(1, *(c * 0.06 for c in col))
        anillo = nombre == "SATURNO"
        if anillo:
            cr.save(); cr.translate(x, y); cr.scale(1, 0.38); cr.arc(0, 0, r * 2.3, math.pi, 2 * math.pi); cr.restore()
            cr.set_source_rgba(*col, 0.55); cr.set_line_width(1.0); cr.stroke()
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.set_source(g)
        cr.fill()
        if anillo:
            cr.save(); cr.translate(x, y); cr.scale(1, 0.38); cr.arc(0, 0, r * 2.3, 0, math.pi); cr.restore()
            cr.set_source_rgba(*col, 0.75); cr.set_line_width(1.0); cr.stroke()

    def sol(self, cr, flash, rojo, pulso):
        cx, cy = self.esc.cx, self.esc.cy
        s = SOL * (1 + 0.6 * flash + pulso)
        mezcla = lambda a, b: tuple(p + (q - p) * rojo for p, q in zip(a, b))
        halo = mezcla(ORO, ROJO)
        for kk, a in ((22, 0.035), (14, 0.07), (9, 0.14), (6.2, 0.30)):
            cr.arc(cx, cy, kk * s, 0, 2 * math.pi)
            cr.set_source_rgba(*halo, a * (1 + pulso * 2))
            cr.fill()
        g = cairo.RadialGradient(cx - 1.5 * s, cy - 1.5 * s, 0.5, cx, cy, 5 * s)
        g.add_color_stop_rgb(0, *mezcla((1, 0.98, 0.86), (1, 0.80, 0.70)))
        g.add_color_stop_rgb(1, *mezcla((1.0, 0.74, 0.30), ROJO))
        cr.arc(cx, cy, 5 * s, 0, 2 * math.pi)
        cr.set_source(g)
        cr.fill()


def main():
    if "--preparar" in sys.argv:                                    # solo deja la base hecha en la cache
        scr = Gdk.Screen.get_default()
        base_en_cache(scr.get_width(), scr.get_height(), Escena(scr.get_width(), scr.get_height()))
        return
    try:
        pid = int(open(PIDF).read())
        if pid != os.getpid() and "acceso.py" in open(f"/proc/{pid}/cmdline").read():
            return
    except (OSError, ValueError):
        pass
    open(PIDF, "w").write(str(os.getpid()))
    try:
        os.remove(LISTO)
    except OSError:
        pass
    w = Acceso()
    w.show_all()
    Gtk.main()
    try:
        os.remove(PIDF)
    except OSError:
        pass


if __name__ == "__main__":
    main()
