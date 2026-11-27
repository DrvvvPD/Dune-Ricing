#!/usr/bin/env python3
"""Reglas de escritorio para ventanas NUEVAS (las que ya existen o mueves a mano no se tocan).

  REGLAS = {clase: escritorio}   escritorio = numero (1, 2, 3...) o "actual"
  SEGUIR = True -> al abrir una ventana en otro escritorio, saltar a el.

Lo lanza ~/.config/autostart/reglas-ventanas.desktop  (pid en /tmp/reglas-ventanas.pid)
"""
import os, sys, time
import gi
gi.require_version("Wnck", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Wnck, Gtk, GLib

REGLAS = {
    "firefox": 1,
    "xfce4-terminal": "actual",
    "duneterm": "actual",
}
SEGUIR = True

TIPOS = (Wnck.WindowType.NORMAL, Wnck.WindowType.DIALOG)


def clase(w):
    for n in (w.get_class_group_name(), w.get_class_instance_name()):
        if n and n.lower() in REGLAS:
            return n.lower()
    return None


def aplicar(screen, w):
    c = clase(w)
    if c is None or w.get_window_type() not in TIPOS or w.is_sticky():
        return False
    # los dialogos van con su ventana padre: solo ventanas sin padre
    if w.get_transient() is not None:
        return False
    destino = REGLAS[c]
    if destino == "actual":
        ws = screen.get_active_workspace()
    else:
        ws = screen.get_workspace(destino - 1)
    if ws is None:
        return False
    if w.get_workspace() != ws:
        w.move_to_workspace(ws)
    if SEGUIR and ws != screen.get_active_workspace():
        t = Gtk.get_current_event_time() or int(time.monotonic() * 1000)
        ws.activate(t)
        GLib.timeout_add(60, lambda: (w.activate(int(time.monotonic() * 1000)), False)[1])
    return False


def main():
    with open("/tmp/reglas-ventanas.pid", "w") as f:
        f.write(str(os.getpid()))
    screen = Wnck.Screen.get_default()
    screen.force_update()
    existentes = {w.get_xid() for w in screen.get_windows()}

    def abierta(scr, w):
        if w.get_xid() in existentes:
            return
        # pequeña espera: algunas apps (firefox) ponen la clase un instante despues de mapear
        GLib.timeout_add(40, aplicar, scr, w)

    screen.connect("window-opened", abierta)
    Gtk.main()


if __name__ == "__main__":
    main()
