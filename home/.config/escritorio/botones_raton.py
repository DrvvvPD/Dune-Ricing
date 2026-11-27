#!/usr/bin/env python3
"""Botones extra del raton (Logitech G305, reasignados en su memoria con ratbagctl/Piper):

  boton lateral de atras    -> X boton 8  -> PEGAR   (Ctrl+V; en terminales Ctrl+Shift+V)
  boton lateral de delante  -> X boton 9  -> COPIAR  (Ctrl+C; en terminales Ctrl+Shift+C)
  boton de DPI              -> X boton 10 -> selector de escritorios: mantener, mover a la
                               carta y soltar = ir; un toque corto lo deja abierto.

Agarre pasivo asincrono de esos botones en la raiz (XInput2): las apps no los ven.
Si este proceso muere, X libera los agarres solo (los botones vuelven a ser atras/adelante).
Perfil del raton antes del cambio: guardados/g305-perfil-antes-*.txt
"""
import ctypes, os, signal, subprocess, sys, time, select

PID = "/tmp/botones-raton.pid"
SELECTOR_PID = "/tmp/selector-escritorios.pid"
PEGAR, COPIAR, SELECTOR = 8, 9, 10
MAESTRO = 2                          # "Virtual core pointer"
TERMINALES = {"duneterm", "xfce4-terminal", "gnome-terminal-server", "gnome-terminal", "xterm",
              "uxterm", "kitty", "alacritty", "terminator", "tilix", "konsole", "urxvt", "st-256color"}

X = ctypes.cdll.LoadLibrary("libX11.so.6")
Xi = ctypes.cdll.LoadLibrary("libXi.so.6")
Xt = ctypes.cdll.LoadLibrary("libXtst.so.6")
Xt.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
X.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
X.XOpenDisplay.restype = ctypes.c_void_p
X.XDefaultRootWindow.restype = ctypes.c_ulong
X.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
for f in ("XFlush", "XPending", "XConnectionNumber"):
    getattr(X, f).argtypes = [ctypes.c_void_p]


class XIEventMask(ctypes.Structure):
    _fields_ = [("deviceid", ctypes.c_int), ("mask_len", ctypes.c_int), ("mask", ctypes.POINTER(ctypes.c_ubyte))]


class XIGrabModifiers(ctypes.Structure):
    _fields_ = [("modifiers", ctypes.c_int), ("status", ctypes.c_int)]


class Cookie(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("extension", ctypes.c_int), ("evtype", ctypes.c_int),
                ("cookie", ctypes.c_uint), ("data", ctypes.c_void_p)]


class Ev(ctypes.Structure):          # cabecera comun de XIDeviceEvent / XIRawEvent
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("extension", ctypes.c_int), ("evtype", ctypes.c_int),
                ("time", ctypes.c_ulong), ("deviceid", ctypes.c_int), ("sourceid", ctypes.c_int),
                ("detail", ctypes.c_int)]


class XEvent(ctypes.Union):
    _fields_ = [("cookie", Cookie), ("pad", ctypes.c_long * 24)]


XI_ButtonPress, XI_ButtonRelease, XI_RawButtonRelease = 4, 5, 16
GenericEvent = 35
XIGrabModeSync, XIGrabModeAsync = 0, 1
XIAsyncDevice, XIReplayDevice = 0, 2
XIAnyModifier = 1 << 31

Xi.XIGrabButton.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(XIEventMask),
                            ctypes.c_int, ctypes.POINTER(XIGrabModifiers)]
Xi.XIAllowEvents.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
Xi.XIUngrabDevice.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ulong]
Xi.XIUngrabButton.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_ulong,
                              ctypes.c_int, ctypes.POINTER(XIGrabModifiers)]
Xi.XISelectEvents.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(XIEventMask), ctypes.c_int]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def mascara(*tipos):
    bits = (ctypes.c_ubyte * 4)()
    for t in tipos:
        bits[t >> 3] |= 1 << (t & 7)
    return bits


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def mascara(*tipos):
    bits = (ctypes.c_ubyte * 4)()
    for t in tipos:
        bits[t >> 3] |= 1 << (t & 7)
    return bits


def senal_selector():
    try:
        os.kill(int(open(SELECTOR_PID).read()), signal.SIGUSR1)
    except (OSError, ValueError) as e:
        log("no se pudo avisar al selector:", e)


def clase_activa():
    try:
        return subprocess.run(["xdotool", "getactivewindow", "getwindowclassname"], capture_output=True,
                              text=True, timeout=1).stdout.strip().lower()
    except Exception:
        return ""


def teclas(letra):
    combo = ("ctrl+shift+" if clase_activa() in TERMINALES else "ctrl+") + letra
    subprocess.Popen(["xdotool", "key", "--clearmodifiers", combo])
    return combo


def main():
    try:
        pid = int(open(PID).read())
        if pid != os.getpid() and "botones_raton" in open(f"/proc/{pid}/cmdline").read():
            sys.exit(0)
    except (OSError, ValueError):
        pass
    open(PID, "w").write(str(os.getpid()))
    dpy = X.XOpenDisplay(None)
    if not dpy:
        sys.exit("sin display")
    root = X.XDefaultRootWindow(dpy)
    op, ev_, er = ctypes.c_int(), ctypes.c_int(), ctypes.c_int()
    if not X.XQueryExtension(dpy, b"XInputExtension", ctypes.byref(op), ctypes.byref(ev_), ctypes.byref(er)):
        sys.exit("sin XInput")
    ma, mi = ctypes.c_int(2), ctypes.c_int(2)
    Xi.XIQueryVersion(dpy, ctypes.byref(ma), ctypes.byref(mi))
    bits = mascara(XI_ButtonPress, XI_ButtonRelease)
    for b in (PEGAR, COPIAR, SELECTOR):
        mods = (XIGrabModifiers * 1)(XIGrabModifiers(XIAnyModifier, 0))
        fallos = Xi.XIGrabButton(dpy, MAESTRO, b, root, 0, XIGrabModeAsync, XIGrabModeAsync, 0,
                                 ctypes.byref(XIEventMask(MAESTRO, 4, bits)), 1, mods)
        X.XSync(dpy, 0)
        if fallos or mods[0].status:
            log(f"no se pudo agarrar el boton {b}")
    log("escuchando botones 8 (pegar), 9 (copiar), 10 (selector)")
    fd = X.XConnectionNumber(dpy)
    e = XEvent()
    while True:
        while X.XPending(dpy):
            X.XNextEvent(dpy, ctypes.byref(e))
            c = e.cookie
            if c.type != GenericEvent or c.extension != op.value:
                continue
            if not X.XGetEventData(dpy, ctypes.byref(e.cookie)):
                continue
            try:
                d = ctypes.cast(e.cookie.data, ctypes.POINTER(Ev)).contents
                tipo, det = e.cookie.evtype, d.detail
            finally:
                X.XFreeEventData(dpy, ctypes.byref(e.cookie))
            if tipo != XI_ButtonPress:
                continue
            if det == PEGAR:
                log("pegar", teclas("v"))
            elif det == COPIAR:
                log("copiar", teclas("c"))
            elif det == SELECTOR:
                Xi.XIUngrabDevice(dpy, MAESTRO, 0)          # el selector agarra y recibe la suelta
                X.XSync(dpy, 0)
                senal_selector()
                log("selector")
        select.select([fd], [], [], 5)


if __name__ == "__main__":
    main()
