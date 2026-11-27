#!/usr/bin/env python3
"""F8: la ventana activa a la mitad IZQUIERDA de la pantalla; si ya esta ahi, a la DERECHA
(y vuelta). Respeta la sombra invisible de las apps GTK con barra propia (_GTK_FRAME_EXTENTS),
igual que ORDENAR del menu circular."""
import subprocess
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gdk, Wnck

TOL = 16      # px: "ya esta en la mitad izquierda"


def margenes(xid):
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


def main():
    sc = Wnck.Screen.get_default()
    sc.force_update()
    w = sc.get_active_window()
    if w is None or w.get_window_type() not in (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG):
        return
    l, r, t, b = margenes(w.get_xid())
    gx, gy, gw, gh = w.get_geometry()                       # marco (incluye la sombra CSD)
    vx, vy, vw, vh = gx + l, gy + t, gw - l - r, gh - t - b  # lo que se ve
    d = Gdk.Display.get_default()
    wa = d.get_monitor_at_point(vx + vw // 2, vy + vh // 2).get_workarea()
    X, Y, W, H = wa.x, wa.y, wa.width, wa.height
    izq = (X, Y, W // 2, H)
    der = (X + W // 2, Y, W - W // 2, H)
    en_izq = all(abs(a - c) <= TOL for a, c in zip((vx, vy, vw, vh), izq))
    x, y, ww, hh = der if en_izq and not w.is_maximized() else izq
    if w.is_minimized():
        w.unminimize(0)
    if w.is_fullscreen():
        w.set_fullscreen(False)
    if w.is_maximized():
        w.unmaximize()
    if w.is_maximized_horizontally():
        w.unmaximize_horizontally()
    if w.is_maximized_vertically():
        w.unmaximize_vertically()
    mask = (Wnck.WindowMoveResizeMask.X | Wnck.WindowMoveResizeMask.Y
            | Wnck.WindowMoveResizeMask.WIDTH | Wnck.WindowMoveResizeMask.HEIGHT)
    w.set_geometry(Wnck.WindowGravity.NORTHWEST, mask, x - l, y - t, ww + l + r, hh + t + b)
    Gdk.Display.get_default().flush()


if __name__ == "__main__":
    main()
