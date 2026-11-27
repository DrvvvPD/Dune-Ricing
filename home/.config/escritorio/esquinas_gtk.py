#!/usr/bin/env python3
"""Esquinas rectas al acoplar ventanas GTK con barra propia (CSD: baobab, file-roller,
gnome-disks...). Esas ventanas se redondean ellas mismas y picom no puede quitarlo; GTK
solo las pone rectas si el gestor de ventanas le dice que estan acopladas con la
propiedad _GTK_EDGE_CONSTRAINTS (como hace mutter). xfwm4 no la pone: lo hace este proceso.

- Anuncia _GTK_EDGE_CONSTRAINTS en _NET_SUPPORTED de la raiz (GTK lo lee al arrancar
  cada app, asi que vale para las apps que se abran despues). Al salir lo quita.
- A cada ventana con _GTK_FRAME_EXTENTS le pone sus bordes: flotante = los 4
  redimensionables; encajada en un borde lateral y uno horizontal del area de trabajo
  (mitades y cuartos, la misma regla que picom) = acoplada.
Reinicio: kill $(cat /tmp/esquinas-gtk.pid); setsid -f python3 esquinas_gtk.py
"""
import ctypes, os, signal, sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, GLib, Wnck

PIDF = "/tmp/esquinas-gtk.pid"
FLOTANTE = 0xAA                     # los 4 bordes redimensionables, ninguno acoplado
ACOPLADA = 0x55                     # los 4 bordes acoplados
REDIM = {"top": 0x02, "right": 0x08, "bottom": 0x20, "left": 0x80}
TOL = 2                             # px de tolerancia con el borde del area de trabajo

x = ctypes.cdll.LoadLibrary("libX11.so.6")
c_ul, c_vp = ctypes.c_ulong, ctypes.c_void_p
x.XOpenDisplay.restype = c_vp
x.XInternAtom.restype = c_ul
x.XInternAtom.argtypes = [c_vp, ctypes.c_char_p, ctypes.c_int]
x.XDefaultRootWindow.restype = c_ul
x.XDefaultRootWindow.argtypes = [c_vp]
x.XChangeProperty.argtypes = [c_vp, c_ul, c_ul, c_ul, ctypes.c_int, ctypes.c_int, c_vp, ctypes.c_int]
x.XGetWindowProperty.argtypes = [c_vp, c_ul, c_ul, ctypes.c_long, ctypes.c_long, ctypes.c_int, c_ul,
                                 ctypes.POINTER(c_ul), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(c_ul),
                                 ctypes.POINTER(c_ul), ctypes.POINTER(c_vp)]
x.XFree.argtypes = [c_vp]
x.XFlush.argtypes = [c_vp]
x.XSetErrorHandler.argtypes = [c_vp]
# una ventana que se cierra entre medias da BadWindow: que no mate el proceso
_ERR = ctypes.CFUNCTYPE(ctypes.c_int, c_vp, c_vp)(lambda d, e: 0)
x.XSetErrorHandler(ctypes.cast(_ERR, c_vp))

D = x.XOpenDisplay(None)
ROOT = x.XDefaultRootWindow(D)
A = {n: x.XInternAtom(D, n.encode(), 0) for n in
     ("_NET_SUPPORTED", "_GTK_EDGE_CONSTRAINTS", "_GTK_FRAME_EXTENTS", "ATOM", "CARDINAL", "_NET_WORKAREA",
      "_DUNE_MOSAICO")}


def leer(win, prop, tipo):
    """Lista de valores de 32 bits de una propiedad (vacia si no esta)."""
    t, f, n, resto, datos = c_ul(), ctypes.c_int(), c_ul(), c_ul(), c_vp()
    if x.XGetWindowProperty(D, win, A[prop], 0, 4096, 0, A[tipo], ctypes.byref(t), ctypes.byref(f),
                            ctypes.byref(n), ctypes.byref(resto), ctypes.byref(datos)) != 0 or not datos.value:
        return []
    vals = list((c_ul * n.value).from_address(datos.value)) if f.value == 32 else []
    x.XFree(datos)
    return vals


def escribir(win, prop, tipo, vals):
    arr = (c_ul * len(vals))(*vals)
    x.XChangeProperty(D, win, A[prop], A[tipo], 32, 0, arr, len(vals))
    x.XFlush(D)


def anunciar(si=True):
    """Pone (o quita) _GTK_EDGE_CONSTRAINTS en _NET_SUPPORTED. True si hubo que cambiarlo."""
    sop = leer(ROOT, "_NET_SUPPORTED", "ATOM")
    if not sop:
        return False
    tiene = A["_GTK_EDGE_CONSTRAINTS"] in sop
    if si and not tiene:
        escribir(ROOT, "_NET_SUPPORTED", "ATOM", sop + [A["_GTK_EDGE_CONSTRAINTS"]])
        return True
    if not si and tiene:
        escribir(ROOT, "_NET_SUPPORTED", "ATOM", [a for a in sop if a != A["_GTK_EDGE_CONSTRAINTS"]])
        return True
    return False


puesto = {}                          # xid -> valor ya escrito


def bordes(w):
    """Valor de _GTK_EDGE_CONSTRAINTS para una ventana CSD (None si no lo es)."""
    xid = w.get_xid()
    ext = leer(xid, "_GTK_FRAME_EXTENTS", "CARDINAL")
    if len(ext) != 4:
        return None
    l, r, t, b = ext
    if leer(xid, "_DUNE_MOSAICO", "CARDINAL") == [1]:      # ordenada por el menu radial (ORDENAR)
        return ACOPLADA
    gx, gy, gw, gh = w.get_client_window_geometry()
    vx, vy, vx2, vy2 = gx + l, gy + t, gx + gw - r, gy + gh - b     # lo que se ve, sin la sombra
    wa = leer(ROOT, "_NET_WORKAREA", "CARDINAL")[:4] or [0, 0, 1 << 16, 1 << 16]
    ax, ay, ax2, ay2 = wa[0], wa[1], wa[0] + wa[2], wa[1] + wa[3]
    toca = {"left": vx <= ax + TOL, "right": vx2 >= ax2 - TOL, "top": vy <= ay + TOL, "bottom": vy2 >= ay2 - TOL}
    if (toca["left"] or toca["right"]) and (toca["top"] or toca["bottom"]):
        v = ACOPLADA
        for lado, bit in REDIM.items():                                # los bordes interiores se pueden estirar
            if not toca[lado]:
                v |= bit
        return v
    return FLOTANTE


def revisar(w, *_):
    if w.get_window_type() != Wnck.WindowType.NORMAL:
        return
    v = bordes(w)
    if v is None:
        return
    xid = w.get_xid()
    if puesto.get(xid) != v:
        escribir(xid, "_GTK_EDGE_CONSTRAINTS", "CARDINAL", [v])
        puesto[xid] = v


def abierta(scr, w):
    revisar(w)
    w.connect("geometry-changed", revisar)
    w.connect("state-changed", revisar)


def cerrada(scr, w):
    puesto.pop(w.get_xid(), None)


def salir(*_):
    anunciar(False)
    Gtk.main_quit()
    return False


def main():
    try:
        pid = int(open(PIDF).read())
        if pid != os.getpid() and "esquinas_gtk" in open(f"/proc/{pid}/cmdline").read():
            print("ya en marcha:", pid)
            return
    except (OSError, ValueError):
        pass
    open(PIDF, "w").write(str(os.getpid()))
    anunciar(True)
    scr = Wnck.Screen.get_default()
    scr.force_update()
    for w in scr.get_windows():
        abierta(scr, w)
    scr.connect("window-opened", abierta)
    scr.connect("window-closed", cerrada)
    scr.connect("window-manager-changed", lambda *_: anunciar(True))
    GLib.timeout_add_seconds(30, lambda: anunciar(True) or True)        # por si xfwm se reinicia
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, s, salir)
    Gtk.main()


if __name__ == "__main__":
    main()
