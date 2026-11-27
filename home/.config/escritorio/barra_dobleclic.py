#!/usr/bin/env python3
"""Doble clic en una zona VACIA de la barra de arriba (polybar) -> ORDENAR (radial.py, SIGWINCH).

Polybar no tiene accion de barra sin poner la mano en toda la barra, asi que se escucha
desde fuera: XInput2 RawButtonPress en la raiz (ctypes; sin capturar nada) da los clics y,
para saber si el clic cae en un boton o en el vacio, se mira el cursor que se esta
mostrando (XFixes): polybar pone la mano (cursor-click = pointer) solo sobre los botones.
"""
import ctypes, os, re, signal, subprocess, sys, time

PID = "/tmp/barra-dobleclic.pid"
RADIAL_PID = "/tmp/radial.pid"
PORTAPAPELES = "@HOME@/.config/polybar/menu.sh"      # menu.sh portapapeles (desplegable de menud)
T_DOBLE = 0.40                    # s entre clics
D_DOBLE = 8                       # px de margen entre los dos clics
MANOS = {b"pointer", b"hand", b"hand1", b"hand2", b"pointing_hand"}

X = ctypes.cdll.LoadLibrary("libX11.so.6")
F = ctypes.cdll.LoadLibrary("libXfixes.so.3")


class CursorImg(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short), ("width", ctypes.c_ushort),
                ("height", ctypes.c_ushort), ("xhot", ctypes.c_ushort), ("yhot", ctypes.c_ushort),
                ("serial", ctypes.c_ulong), ("pixels", ctypes.c_void_p), ("atom", ctypes.c_ulong),
                ("name", ctypes.c_char_p)]


X.XOpenDisplay.restype = ctypes.c_void_p
X.XDefaultRootWindow.restype = ctypes.c_ulong
X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
X.XQueryPointer.argtypes = [ctypes.c_void_p, ctypes.c_ulong] + [ctypes.POINTER(ctypes.c_ulong)] * 2 + \
    [ctypes.POINTER(ctypes.c_int)] * 4 + [ctypes.POINTER(ctypes.c_uint)]
X.XFree.argtypes = [ctypes.c_void_p]
F.XFixesGetCursorImage.restype = ctypes.POINTER(CursorImg)
F.XFixesGetCursorImage.argtypes = [ctypes.c_void_p]

dpy = X.XOpenDisplay(None)
root = X.XDefaultRootWindow(dpy)


def puntero():
    r, c = ctypes.c_ulong(), ctypes.c_ulong()
    rx, ry, wx, wy = ctypes.c_int(), ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    m = ctypes.c_uint()
    X.XQueryPointer(dpy, root, ctypes.byref(r), ctypes.byref(c), ctypes.byref(rx), ctypes.byref(ry),
                    ctypes.byref(wx), ctypes.byref(wy), ctypes.byref(m))
    return rx.value, ry.value, c.value


def cursor():
    p = F.XFixesGetCursorImage(dpy)
    if not p:
        return b""
    n = p.contents.name or b""
    X.XFree(p)
    return n


_barras = {"t": 0, "ids": set()}


def barras():
    """Ventanas de polybar (se refresca cada 10 s: la barra se puede reiniciar)."""
    if time.monotonic() - _barras["t"] > 10:
        try:
            out = subprocess.run(["xdotool", "search", "--class", "polybar"], capture_output=True,
                                 text=True, timeout=2).stdout
            ids = set()
            for w in (int(x) for x in out.split()):
                ids.add(w)
                for _ in range(4):                  # xfwm4 la mete en un marco: subir hasta el hijo de root
                    inf = subprocess.run(["xwininfo", "-id", str(w), "-tree"], capture_output=True,
                                         text=True, timeout=2).stdout
                    m = re.search(r"Parent window id: (0x[0-9a-f]+)( \(the root window\))?", inf)
                    if not m or m.group(2):
                        break
                    w = int(m.group(1), 16)
                    ids.add(w)
            _barras["ids"] = ids
        except Exception:
            pass
        _barras["t"] = time.monotonic()
    return _barras["ids"]


def ordenar():
    try:
        os.kill(int(open(RADIAL_PID).read()), signal.SIGWINCH)
    except (OSError, ValueError):
        pass


Xi = ctypes.cdll.LoadLibrary("libXi.so.6")


class XIEventMask(ctypes.Structure):
    _fields_ = [("deviceid", ctypes.c_int), ("mask_len", ctypes.c_int), ("mask", ctypes.POINTER(ctypes.c_ubyte))]


class Cookie(ctypes.Structure):          # XGenericEventCookie
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("extension", ctypes.c_int), ("evtype", ctypes.c_int),
                ("cookie", ctypes.c_uint), ("data", ctypes.c_void_p)]


class RawEv(ctypes.Structure):           # XIRawEvent (solo la cabecera que se usa)
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("extension", ctypes.c_int), ("evtype", ctypes.c_int),
                ("time", ctypes.c_ulong), ("deviceid", ctypes.c_int), ("sourceid", ctypes.c_int),
                ("detail", ctypes.c_int)]


class XEvent(ctypes.Union):
    _fields_ = [("cookie", Cookie), ("pad", ctypes.c_long * 24)]


XI_RawButtonPress = 15
GenericEvent = 35


def clics():
    """Generador: boton de cada pulsacion (eventos raw de XInput2 en la raiz: no se
    pisa con el gestor de ventanas, que tiene el ButtonPress normal de la raiz)."""
    op, ev, er = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    if not X.XQueryExtension(dpy, b"XInputExtension", ctypes.byref(op), ctypes.byref(ev), ctypes.byref(er)):
        sys.exit("sin XInput")
    ma, mi = ctypes.c_int(2), ctypes.c_int(0)
    Xi.XIQueryVersion(dpy, ctypes.byref(ma), ctypes.byref(mi))
    bits = (ctypes.c_ubyte * 4)()
    bits[XI_RawButtonPress >> 3] |= 1 << (XI_RawButtonPress & 7)
    m = XIEventMask(1, 4, bits)                                  # XIAllMasterDevices
    Xi.XISelectEvents(dpy, ctypes.c_ulong(root), ctypes.byref(m), 1)
    X.XFlush(dpy)
    e = XEvent()
    while True:
        X.XNextEvent(dpy, ctypes.byref(e))
        c = e.cookie
        if c.type != GenericEvent or c.extension != op.value:
            continue
        if X.XGetEventData(dpy, ctypes.byref(e.cookie)):
            try:
                if e.cookie.evtype == XI_RawButtonPress and e.cookie.data:
                    yield ctypes.cast(e.cookie.data, ctypes.POINTER(RawEv)).contents.detail
            finally:
                X.XFreeEventData(dpy, ctypes.byref(e.cookie))


def main():
    try:
        pid = int(open(PID).read())
        if pid != os.getpid() and "barra_dobleclic" in open(f"/proc/{pid}/cmdline").read():
            sys.exit(0)
    except (OSError, ValueError):
        pass
    open(PID, "w").write(str(os.getpid()))
    ultimo = None                                   # (t, x, y) del ultimo clic en vacio
    for boton in clics():
        if boton not in (1, 3):
            ultimo = None
            continue
        x, y, hijo = puntero()
        cur = cursor()
        if boton == 3:                                      # clic derecho en el vacio -> portapapeles
            ultimo = None
            if hijo in barras() and cur not in MANOS:
                print("clic derecho -> PORTAPAPELES", flush=True)
                subprocess.Popen([PORTAPAPELES, "portapapeles"], stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True)
            continue
        if y < 40:                                          # registro (solo clics arriba del todo)
            print(f"clic {x},{y} hijo={hex(hijo)} barra={hijo in barras()} cursor={cur}", flush=True)
        if hijo not in barras() or cur in MANOS:            # fuera de la barra o sobre un boton
            ultimo = None
            continue
        t = time.monotonic()
        if ultimo and t - ultimo[0] < T_DOBLE and abs(x - ultimo[1]) <= D_DOBLE and abs(y - ultimo[2]) <= D_DOBLE:
            ultimo = None
            print("doble clic -> ORDENAR", flush=True)
            ordenar()
        else:
            ultimo = (t, x, y)

if __name__ == "__main__":
    main()
