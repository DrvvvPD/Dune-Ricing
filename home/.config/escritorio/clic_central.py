#!/usr/bin/env python3
"""Clic central MANTENIDO (raton) -> abre el selector de escritorios; mover a la carta y soltar.

Un clic central corto sigue llegando a la app de siempre (abrir enlace en pestaña, pegar...).
Como: agarre pasivo (asincrono: el puntero nunca se congela) del boton 2 en la raiz (XInput2).
La pulsacion llega aqui y no a la app; se espera la suelta como mucho ESPERA s:
  - suelta antes  -> se quita el agarre un instante y se repite el clic con XTest en el mismo
                     sitio: la app recibe su clic central normal.
  - sigue pulsado -> se suelta el agarre y se abre el selector (SIGUSR1); el selector recibe
                     la suelta y va a la carta que haya bajo el puntero.
(Probado: con agarre SINCRONO no se puede saber cuando se suelta, ni con eventos raw.)
Seguridad: si este proceso muere, X libera el agarre solo; cada espera tiene limite.
"""
import ctypes, os, select, signal, sys, time

PID = "/tmp/clic-central.pid"
SELECTOR_PID = "/tmp/selector-escritorios.pid"
ESPERA = 0.25                        # s que hay que mantener el clic central
BOTON = 2
MAESTRO = 2                          # "Virtual core pointer" (todos los ratones)
LIMITE = float(os.environ.get("CLIC_CENTRAL_LIMITE", "0"))   # >0: salir a los N s (pruebas)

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


def abrir_selector():
    try:
        os.kill(int(open(SELECTOR_PID).read()), signal.SIGUSR1)
    except (OSError, ValueError) as e:
        log("no se pudo avisar al selector:", e)


def main():
    try:
        pid = int(open(PID).read())
        if pid != os.getpid() and "clic_central" in open(f"/proc/{pid}/cmdline").read():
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

    def agarrar():
        mods = (XIGrabModifiers * 1)(XIGrabModifiers(XIAnyModifier, 0))
        fallos = Xi.XIGrabButton(dpy, MAESTRO, BOTON, root, 0, XIGrabModeAsync, XIGrabModeAsync, 0,
                                 ctypes.byref(XIEventMask(MAESTRO, 4, bits)), 1, mods)
        X.XSync(dpy, 0)
        return not fallos and not mods[0].status

    def soltar_agarre():
        mods = (XIGrabModifiers * 1)(XIGrabModifiers(XIAnyModifier, 0))
        Xi.XIUngrabButton(dpy, MAESTRO, BOTON, root, 1, mods)
        X.XSync(dpy, 0)

    if not agarrar():
        sys.exit("no se pudo agarrar el boton central")
    log("escuchando clic central")

    fd = X.XConnectionNumber(dpy)
    e = XEvent()
    t_inicio = time.monotonic()

    def siguiente(timeout):
        """(evtype, detail, time) del siguiente evento XI2, o None si vence el tiempo."""
        fin = time.monotonic() + timeout
        while True:
            while X.XPending(dpy):
                X.XNextEvent(dpy, ctypes.byref(e))
                c = e.cookie
                if c.type != GenericEvent or c.extension != op.value:
                    continue
                if X.XGetEventData(dpy, ctypes.byref(e.cookie)):
                    try:
                        d = ctypes.cast(e.cookie.data, ctypes.POINTER(Ev)).contents
                        return e.cookie.evtype, d.detail, d.time
                    finally:
                        X.XFreeEventData(dpy, ctypes.byref(e.cookie))
            resto = fin - time.monotonic()
            if resto <= 0:
                return None
            select.select([fd], [], [], resto)

    while True:
        if LIMITE and time.monotonic() - t_inicio > LIMITE:
            log("limite de prueba: salgo")
            return
        r = siguiente(1.0)
        if r is None:
            continue
        tipo, det, t = r
        if tipo != XI_ButtonPress or det != BOTON:
            continue
        # pulsado (la app no lo ha visto). ¿Se suelta a tiempo?
        fin = time.monotonic() + ESPERA
        suelto = False
        while not suelto:
            resto = fin - time.monotonic()
            if resto <= 0:
                break
            r = siguiente(resto)
            if r and r[0] == XI_ButtonRelease and r[1] == BOTON:
                suelto = True
        if suelto:                                   # clic corto: repetirlo para la app
            soltar_agarre()
            Xt.XTestFakeButtonEvent(dpy, BOTON, 1, 0)
            Xt.XTestFakeButtonEvent(dpy, BOTON, 0, 0)
            X.XSync(dpy, 0)
            if not agarrar():
                time.sleep(0.05)
                if not agarrar():
                    sys.exit("no se pudo volver a agarrar el boton central")
            log("clic corto -> app")
        else:                                        # mantenido: el selector se encarga
            Xi.XIUngrabDevice(dpy, MAESTRO, 0)
            X.XSync(dpy, 0)
            log("mantenido -> selector")
            abrir_selector()


if __name__ == "__main__":
    main()
