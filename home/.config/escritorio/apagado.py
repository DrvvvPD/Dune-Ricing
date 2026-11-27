#!/usr/bin/env python3
"""Menu de apagado a pantalla completa (Alt+F4 sobre el escritorio). Maqueta apagado-b3 (arco y linea).
Flechas / rueda / clic en un lado = cambiar funcion. MANTENER Intro (o mantener pulsado el boton central) = ejecutar.
Esc o clic en vacio = cerrar.
Pruebas: APAGADO_PRUEBA=1 (no ejecuta nada, lo escribe en el log), APAGADO_CERRAR=segundos (se cierra solo),
APAGADO_PROG=0.34 (progreso fijo, para capturas)."""
import sys, os, math, time, subprocess, signal
sys.path.insert(0, "@HOME@/.config/polybar")
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib
Gdk.set_program_class("Apagado"); GLib.set_prgname("apagado")        # WM_CLASS apagado/Apagado (regla de opacidad 100 en picom)
import cairo
from PIL import Image, ImageFilter
import dunemenu as DM

PID = os.environ.get("APAGADO_PID", "/tmp/apagado.pid")
LOG = os.path.expanduser("~/.cache/apagado.log")
PRUEBA = os.environ.get("APAGADO_PRUEBA") == "1"
DEBUG = os.environ.get("APAGADO_DEBUG") == "1"
ORO = (0.980, 0.675, 0.286); ORO_V = (1.0, 0.80, 0.45); OSCURO = (0.10, 0.08, 0.06)
DUNE = "Dune Rise"
IC = DM.IC
FUN = [("APAGAR", "apagar", IC["power"], ["xfce4-session-logout", "--halt"]),
       ("REINICIAR", "reiniciar", IC["rest"], ["xfce4-session-logout", "--reboot"]),
       ("SUSPENDER", "suspender", IC["moon"], ["xfce4-session-logout", "--suspend"]),
       ("BLOQUEAR", "bloquear", IC["lock"], ["sh", "-c", "xflock4 || dm-tool lock"]),
       ("CERRAR SESION", "cerrar sesión", IC["out"], ["xfce4-session-logout", "--logout"])]
NOMBRE_CHICO = ["APAGAR", "REINICIAR", "SUSPENDER", "BLOQUEAR", "CERRAR SESIÓN"]
MANTENER = 1.3        # segundos de Intro mantenido para ejecutar
VACIAR = 0.35         # segundos en vaciarse si se suelta antes


def log(*a):
    with open(LOG, "a") as f:
        f.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")


def suave(t):
    return t * t * (3 - 2 * t)


class Apagado(Gtk.Window):
    def __init__(self, residente=False):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.residente = residente; self.abierto = False; self.tick = None
        scr = self.get_screen()
        self.set_visual(scr.get_rgba_visual())
        self.set_app_paintable(True)
        raiz = Gdk.get_default_root_window()
        self.W, self.H = raiz.get_width(), raiz.get_height()
        self.raiz = raiz
        self.base = None; self.capa_min = None; self.fondo_peq = None; self.fondo_clave = None
        self.sel = 0; self.pos = 0.0            # pos = posicion animada del carrusel
        self.prog = 0.0; self.manteniendo = False; self.hecho = False
        self.aparece = 0.0; self.t0 = time.monotonic(); self.tult = self.t0
        self.pinta_capa()
        if residente:                            # la hora se repinta al cambiar de minuto, no al abrir
            GLib.timeout_add(1000 * (61 - time.localtime().tm_sec), self.cada_minuto)
        fijo = os.environ.get("APAGADO_PROG")
        self.prog_fijo = float(fijo) if fijo else None
        self.move(0, 0); self.set_default_size(self.W, self.H); self.resize(self.W, self.H)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.KEY_PRESS_MASK | Gdk.EventMask.KEY_RELEASE_MASK)
        self.connect("draw", self.on_draw)
        self.connect("key-press-event", self.on_key)
        self.connect("key-release-event", self.on_key_up)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("scroll-event", self.on_scroll)
        if os.environ.get("APAGADO_SINAGARRE") != "1":
            self.connect("map-event", lambda *a: self.agarrar())
        self.realize()
        if residente:
            GLib.idle_add(self.calentar)

    def calentar(self):
        """un fotograma fuera de pantalla al arrancar: llena cachés de halos, fuentes y Pango"""
        s = cairo.ImageSurface(cairo.FORMAT_RGB24, self.W, self.H)
        self.aparece = 1.0
        for p in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5):
            self.pos = p; self.on_draw(self, cairo.Context(s))
        self.aparece = 0.0; self.pos = 0.0
        return False

    def cada_minuto(self):
        if not self.abierto:
            self.pinta_capa()
        GLib.timeout_add(1000 * (61 - time.localtime().tm_sec), self.cada_minuto)
        return False

    def abrir(self):
        if self.abierto:
            return
        t = time.monotonic()
        if self.capa_min != time.strftime("%H:%M") or self.fondo_clave != self.clave_fondo():
            self.pinta_capa()
        self.sel = 0; self.pos = 0.0; self.prog = 0.0; self.manteniendo = False; self.hecho = False
        self.aparece = 0.0; self.t0 = self.tult = time.monotonic(); self.ultimo = None
        self.abierto = True
        self.move(0, 0); self.show_all()
        self.tick = self.add_tick_callback(self.paso)
        self.t_abrir = t; self.primero = True
        if DEBUG:
            log("abrir: fondo listo en %.0f ms" % ((time.monotonic() - t) * 1000))
        if os.environ.get("APAGADO_CERRAR"):
            GLib.timeout_add(int(float(os.environ["APAGADO_CERRAR"]) * 1000), self.salir)

    # ---------- fondo ----------
    def clave_fondo(self):
        ruta = ruta_fondo()
        try:
            return (ruta, os.path.getmtime(ruta))
        except OSError:
            return (ruta, 0)

    def fondo_dunas(self):
        """el fondo de pantalla (dunas) reducido 1/8 y difuminado; se rehace solo si cambia el fondo"""
        clave = self.clave_fondo()
        if getattr(self, "fondo_clave", None) == clave and self.fondo_peq is not None:
            return self.fondo_peq
        R = 8
        try:
            im = Image.open(clave[0]).convert("RGB")
        except OSError:
            im = Image.new("RGB", (self.W, self.H), (40, 22, 12))
        im = im.resize((self.W // R, self.H // R), Image.LANCZOS).filter(ImageFilter.GaussianBlur(5)).convert("RGBA")
        r, g, b, a = im.split()
        buf = bytearray(Image.merge("RGBA", (b, g, r, a)).tobytes())
        self._buf_peq = buf                     # que no se libere mientras la superficie viva
        self.fondo_peq = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_RGB24, im.width, im.height, im.width * 4)
        self.fondo_clave = clave
        return self.fondo_peq

    def pinta_capa(self):
        """fondo entero listo: dunas difuminadas + velo + vineta + hora y fecha. Se rehace cada minuto
        (con el menu cerrado), asi abrir no pinta nada caro."""
        peq = self.fondo_dunas()
        s = cairo.ImageSurface(cairo.FORMAT_RGB24, self.W, self.H); cr = cairo.Context(s)
        cr.save(); cr.scale(self.W / peq.get_width(), self.H / peq.get_height()); cr.set_source_surface(peq, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_BILINEAR); cr.get_source().set_extend(cairo.EXTEND_PAD)
        cr.paint(); cr.restore()
        cr.set_source_rgba(0, 0, 0, .61); cr.paint()      # .48 -> .61 = 25 % mas oscuro (0.52 -> 0.39 de luz)
        g = cairo.RadialGradient(self.W / 2, self.H / 2, self.H * .25, self.W / 2, self.H / 2, self.W * .7)
        g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, 0, 0, 0, .45)
        cr.set_source(g); cr.paint()
        k = self.H / 1440
        DM.numero(cr, time.strftime("%H:%M"), self.W / 2, 150 * k, 230 * k, align="c")
        DM.rotulo(cr, fecha(), self.W / 2, 455 * k, 19 * k, DM.ARENA, "c", .9, 6 * k)
        self.base = s; self.capa_min = time.strftime("%H:%M")

    # ---------- teclado / raton ----------
    def agarrar(self):
        seat = Gdk.Display.get_default().get_default_seat()
        r = seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True, None, None, None)
        if r != Gdk.GrabStatus.SUCCESS:
            self.intentos = getattr(self, "intentos", 0) + 1
            if self.intentos < 25 and self.abierto:
                GLib.timeout_add(20, self.agarrar)
            else:
                log("no pude agarrar el teclado", r)
            return False
        self.intentos = 0
        return False

    def mover(self, d):
        if self.hecho:
            return
        self.sel = (self.sel + d) % len(FUN); self.prog = 0.0; self.manteniendo = False

    def on_key(self, w, e):
        k = Gdk.keyval_name(e.keyval)
        if k == "Escape":
            self.salir()
        elif k in ("Left", "KP_Left", "Up"):
            self.mover(-1)
        elif k in ("Right", "KP_Right", "Down", "Tab"):
            self.mover(1)
        elif k in ("Return", "KP_Enter", "space"):
            self.manteniendo = True
        return True

    def on_key_up(self, w, e):
        if Gdk.keyval_name(e.keyval) in ("Return", "KP_Enter", "space"):
            self.manteniendo = False
        return True

    def centros(self):
        k = self.H / 1440
        out = []
        for d in range(-2, 3):
            cx, cy, R, _ = self.geo(d, k)
            out.append((d, cx, cy, R))
        return out

    def on_press(self, w, e):
        if e.button != 1:
            return True
        for d, cx, cy, R in self.centros():
            if math.hypot(e.x - cx, e.y - cy) <= R + 10:
                if d == 0:
                    self.manteniendo = True
                else:
                    self.mover(d)
                return True
        self.salir()
        return True

    def on_release(self, w, e):
        if e.button == 1:
            self.manteniendo = False
        return True

    def on_scroll(self, w, e):
        if e.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.LEFT):
            self.mover(-1)
        elif e.direction in (Gdk.ScrollDirection.DOWN, Gdk.ScrollDirection.RIGHT):
            self.mover(1)
        elif e.direction == Gdk.ScrollDirection.SMOOTH:
            ok, dx, dy = e.get_scroll_deltas()
            v = dx if abs(dx) > abs(dy) else dy
            if abs(v) > .3:
                self.mover(1 if v > 0 else -1)
        return True

    # ---------- animacion ----------
    def paso(self, w, reloj):
        t = time.monotonic(); dt = min(.05, t - self.tult); self.tult = t
        self.aparece = min(1.0, (t - self.t0) / .18)
        n = len(FUN)
        objetivo = self.sel                      # camino corto en el carrusel circular
        dif = (objetivo - self.pos + n / 2) % n - n / 2
        self.pos = (self.pos + dif * (1 - math.exp(-dt / .07))) % n
        if abs(dif) < .002:
            self.pos = float(self.sel)
        if not self.hecho:
            if self.manteniendo:
                self.prog = min(1.0, self.prog + dt / MANTENER)
                if self.prog >= 1.0:
                    self.ejecutar()
            else:
                self.prog = max(0.0, self.prog - dt / VACIAR)
        if self.capa_min != time.strftime("%H:%M"):
            self.pinta_capa(); self.sucio = True
        estado = (round(self.aparece, 3), round(self.pos, 4), round(self.prog, 4), self.sel)
        if estado != getattr(self, "ultimo", None) or getattr(self, "sucio", False):
            self.ultimo = estado; self.sucio = False
            self.queue_draw()
        return True

    def ejecutar(self):
        self.hecho = True
        nombre, _, _, cmd = FUN[self.sel]
        log("ejecuta", nombre, " ".join(cmd), "(PRUEBA)" if PRUEBA else "")
        GLib.timeout_add(220, self._lanzar, cmd)

    def _lanzar(self, cmd):
        self.salir()
        if not PRUEBA:
            subprocess.Popen(cmd, start_new_session=True)
        return False

    def salir(self, *a):
        if not self.abierto:
            return False
        self.abierto = False; self.manteniendo = False
        Gdk.Display.get_default().get_default_seat().ungrab()
        if self.tick is not None:
            self.remove_tick_callback(self.tick); self.tick = None
        self.hide()
        if not self.residente:
            Gtk.main_quit()
        return False

    # ---------- dibujo ----------
    def geo(self, d, k):
        """posicion del boton a distancia d (continua) del centro: arco"""
        sep, R0, arco, cy0 = 360 * k, 130 * k, 22 * k, 820 * k
        a = abs(d)
        esc = 1 - .42 * min(a, 1) - .18 * max(0, min(a - 1, 1))       # 1 -> .58 -> .40
        x = self.W / 2 + d * sep - (math.copysign(sep * .12 * (a - 1), d) if a > 1 else 0)
        y = cy0 + arco * d * d
        al = max(0, 1 - .38 * min(a, 1) - .30 * max(0, min(a - 1, 1)) - max(0, a - 2) * 1.0)   # 1 .62 .32 -> 0
        return x, y, R0 * esc, al

    def on_draw(self, w, cr):
        t_ini = time.monotonic()
        if self.base is None:
            return True
        A = suave(self.aparece)
        if A < 1:
            cr.set_operator(cairo.OPERATOR_SOURCE); cr.set_source_rgba(0, 0, 0, 0); cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
            cr.set_source_surface(self.base, 0, 0); cr.paint_with_alpha(A)
        else:                                       # la base es opaca: copia directa
            cr.set_operator(cairo.OPERATOR_SOURCE); cr.set_source_surface(self.base, 0, 0); cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
        k = self.H / 1440
        if A < 1:
            cr.push_group()
            cr.translate(0, (1 - A) * 18 * k)
        n = len(FUN)
        items = []
        for i in range(n):
            d = (i - self.pos + n / 2) % n - n / 2
            items.append((abs(d), d, i))
        for a, d, i in sorted(items, reverse=True):
            cx, cy, R, al = self.geo(d, k)
            if al <= .01:
                continue
            centro = max(0.0, 1 - a)                        # 1 en el centro, 0 a un paso
            boton(cr, cx, cy, R, FUN[i][2], centro, al)
            if a > .5:
                DM.texto(cr, NOMBRE_CHICO[i], cx, cy + R + 34 * k, 14 * k, 700, DM.ARENA_SEC, "c", 2.4 * k, al * min(1, (a - .5) * 2))
        prog = self.prog_fijo if self.prog_fijo is not None else self.prog
        nombre_linea(cr, self.W / 2, 820 * k + 220 * k, FUN[self.sel][0], suave(prog), k)
        DM.texto(cr, "mantén intro para " + FUN[self.sel][1], self.W / 2, 820 * k + 330 * k, 20 * k, 500, DM.ARENA_SEC, "c", 1, .8)
        if A < 1:
            cr.pop_group_to_source(); cr.paint_with_alpha(A)
        if DEBUG and getattr(self, "primero", False):
            self.primero = False
            GLib.idle_add(lambda: log("primer fotograma en pantalla a los %.0f ms" % ((time.monotonic() - self.t_abrir) * 1000)) and False)
        if DEBUG:
            log("frame A=%.2f dt=%.1fms" % (A, (time.monotonic() - t_ini) * 1000))
        return True


# ---------- piezas de dibujo ----------
FONDO_DEF = "@HOME@/Imágenes/dune wallp/fondo-dune-luna-2160x1440.png"
_RUTA = {"t": 0, "ruta": FONDO_DEF}


def ruta_fondo():
    """imagen de fondo de xfdesktop (se pregunta como mucho cada 30 s)"""
    if time.monotonic() - _RUTA["t"] < 30:
        return _RUTA["ruta"]
    _RUTA["t"] = time.monotonic()
    try:
        out = subprocess.run(["xfconf-query", "-c", "xfce4-desktop", "-l", "-v"], capture_output=True,
                             text=True, timeout=2).stdout
        cands = [l.split(None, 1) for l in out.splitlines() if l.split(None, 1)[0].endswith("/last-image")]
        cands.sort(key=lambda c: (not c[0].endswith("workspace0/last-image"), c[0]))
        for _, r in cands:
            if os.path.exists(r.strip()):
                _RUTA["ruta"] = r.strip(); break
    except Exception:
        pass
    return _RUTA["ruta"]


def fecha():
    dias = ["LUNES", "MARTES", "MIERCOLES", "JUEVES", "VIERNES", "SABADO", "DOMINGO"]
    meses = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE",
             "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
    t = time.localtime()
    return f"{dias[t.tm_wday]} {t.tm_mday} DE {meses[t.tm_mon - 1]}"


_HALOS = {}


def halo_c(cr, cx, cy, r, a=.45, n=26, col=ORO):
    """halo en anillos concentricos; se guarda pintado (las fills eran el 60 % del fotograma)"""
    clave = (round(r), round(a, 2), n, col)
    h = _HALOS.get(clave)
    if h is None:
        if len(_HALOS) > 200:
            _HALOS.clear()
        R = int(round(r) + n * 1.6) + 2
        h = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2 * R, 2 * R); c = cairo.Context(h)
        for i in range(n, 0, -1):
            c.arc(R, R, round(r) + i * 1.6, 0, 2 * math.pi)
            c.set_source_rgba(*col, a * (1 - i / n) ** 2 / n * 2.4); c.fill()
        _HALOS[clave] = h
    R = h.get_width() / 2
    cr.set_source_surface(h, cx - R, cy - R); cr.paint()


def mezcla(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def boton(cr, cx, cy, R, cp, sel, alpha):
    """sel continuo 0..1 (para la animacion del carrusel)"""
    if sel > .01:
        halo_c(cr, cx, cy, R, .55 * sel, 34)
    cr.arc(cx, cy + 8, R, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, .25 * alpha); cr.fill()
    cr.arc(cx, cy, R, 0, 2 * math.pi); cr.set_source_rgba(0, 0, 0, .32 * alpha * (1 - sel)); cr.fill()
    if sel > .01:
        g = cairo.LinearGradient(0, cy - R, 0, cy + R); g.add_color_stop_rgba(0, *ORO, .30 * sel); g.add_color_stop_rgba(1, *ORO, .10 * sel)
        cr.arc(cx, cy, R, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(cx, cy, R, 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, .04 * alpha); cr.fill()
    g = cairo.LinearGradient(0, cy - R, 0, cy + R)
    g.add_color_stop_rgba(0, *mezcla(DM.ARENA, ORO_V, sel), (.30 + .65 * sel) * alpha)
    g.add_color_stop_rgba(1, *mezcla(DM.ARENA, ORO, sel), (.08 + .27 * sel) * alpha)
    cr.arc(cx, cy, R - .75, 0, 2 * math.pi); cr.set_source(g); cr.set_line_width(1.5); cr.stroke()
    DM.icono(cr, cp, cx, cy, R * .78, mezcla(DM.ARENA, ORO_V, sel), alpha=(.75 + .25 * sel) * alpha)


def nombre_linea(cr, cx, cy, nombre, prog, k, ancho=520):
    DM.texto(cr, nombre, cx, cy, 50 * k, 400, ORO_V, "c", 10 * k, fam=DUNE)
    ancho *= k; ly = cy + 56 * k
    DM.horizonte(cr, cx - ancho, cx + ancho, ly, .55)
    if prog <= 0:
        return
    w = ancho * prog
    g = cairo.LinearGradient(cx - w, 0, cx + w, 0)
    g.add_color_stop_rgba(0, *ORO, .2); g.add_color_stop_rgba(.5, *ORO_V, 1); g.add_color_stop_rgba(1, *ORO, .2)
    cr.rectangle(cx - w, ly - 1, 2 * w, 3); cr.set_source(g); cr.fill()
    for sx in (-1, 1):
        halo_c(cr, cx + sx * w, ly + .5, 3, .9, 12, ORO_V)


def vivo():
    try:
        pid = int(open(PID).read()); os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def main():
    """--daemon: residente (autostart), se abre con SIGUSR1. Sin argumentos: si hay residente le avisa;
    si no, abre el menu en este proceso y sale al cerrarlo."""
    pid = vivo()
    if "--daemon" not in sys.argv:
        if pid:
            os.kill(pid, signal.SIGUSR1)
            return
        w = Apagado(False); w.abrir(); Gtk.main()
        return
    if pid:
        return
    open(PID, "w").write(str(os.getpid()))
    w = Apagado(True)
    def senal():
        try:
            w.abrir()
        except Exception:
            import traceback
            log("ERROR al abrir:", traceback.format_exc())
            w.abierto = False
        return True
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, senal)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, lambda: (w.salir(), True)[1])   # cerrar desde fuera
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda: (Gtk.main_quit(), False)[1])
    log("residente listo, pid", os.getpid())
    try:
        Gtk.main()
    finally:
        try:
            if int(open(PID).read()) == os.getpid():
                os.unlink(PID)
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    main()
