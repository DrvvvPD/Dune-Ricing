#!/usr/bin/env python3
"""Servidor residente de los desplegables de la barra (wifi, bt, bateria, volumen).

Mantiene Python + GTK cargados para que los menus se abran al instante.
menu.sh escribe el nombre del menu en /tmp/menud.fifo; aqui se ejecuta el
script de ese menu dentro de este mismo proceso (menulib.SERVER = True).
Un segundo clic en el icono cierra el menu abierto."""
import os, runpy, signal, sys, time, traceback
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import menulib
menulib.SERVER = True
from menulib import Gtk, GLib

DIR = os.path.dirname(os.path.realpath(__file__))
PIDF = "/tmp/menud.pid"
FIFO = "/tmp/menud.fifo"
MENUS = {  # orden -> (script, nombre de la ventana en menulib.OPEN)
    "wifi":  ("wifi-menu.py", "wifi-menu"),
    "bt":    ("bt-menu.py", "bt-menu"),
    "power": ("power-menu.py", "power-menu"),
    "vol":   ("vol-mixer.py", "vol-mixer"),
    "avisos": ("avisos-menu.py", "avisos-menu"),
    "portapapeles": ("portapapeles-menu.py", "portapapeles"),
    "crono": ("crono-menu.py", "crono-menu"),
}


def open_menu(cmd):
    if cmd not in MENUS:
        return
    script, name = MENUS[cmd]
    win = menulib.OPEN.get(name)
    if win is not None and not getattr(win, "closing", False):
        win.close_menu()                      # segundo clic en el icono: cerrar
        return
    if time.time() - menulib.LAST_CLOSED.get(name, 0) < 0.4:
        return                                # el mismo clic que lo cerro al perder el foco
    medir = os.path.exists("/tmp/menud.medir")          # touch /tmp/menud.medir = tiempos en el log
    t0 = time.perf_counter()
    perfil = None
    if os.path.exists("/tmp/menud.perfil"):             # touch /tmp/menud.perfil = cProfile en el log
        import cProfile
        perfil = cProfile.Profile()
        perfil.enable()
    try:
        runpy.run_path(os.path.join(DIR, script), run_name="__menud__")
    except SystemExit:
        pass
    except Exception:
        traceback.print_exc()
    if perfil:
        perfil.disable()
        import pstats, io
        out = io.StringIO()
        pstats.Stats(perfil, stream=out).sort_stats("cumulative").print_stats(18)
        print(out.getvalue(), flush=True)
    if medir:
        t1 = time.perf_counter()
        win = menulib.OPEN.get(name)
        def primer(*a):
            print(f"{cmd}: script {1000 * (t1 - t0):.0f} ms, primer fotograma {1000 * (time.perf_counter() - t0):.0f} ms",
                  flush=True)
            win.disconnect(hid)
            return False
        if win is not None:
            hid = win.connect_after("draw", primer)


def on_fifo(fd, cond):
    try:
        data = os.read(fd, 4096).decode(errors="ignore")
    except BlockingIOError:
        return True
    for cmd in data.split():
        GLib.idle_add(lambda c=cmd: open_menu(c) and False)
    return True


def precalentar():
    """Al arrancar: cargar ya los modulos de dibujo y pedir wifi/bt/volumen en segundo
    plano, para que ni la primera apertura espere a nmcli / bluetoothctl / pactl."""
    try:
        import dunemenu, datos              # noqa: F401  (PIL, Pango, dunedig...)
        datos.precargar()
        # primera ventana del proceso = carga del tema GTK, CSS y fuentes (~55 ms): hacerla ya
        from menulib import Gdk, CSS, scale_css
        w = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis:
            w.set_visual(vis)
        prov = Gtk.CssProvider()
        prov.load_from_data(scale_css(CSS))
        box = Gtk.Box()
        box.pack_start(dunemenu.Dibujo(30, lambda cr, ww, h, d: (
            dunemenu.rotulo(cr, "WI-FI", 2, h / 2, 13), dunemenu.icono(cr, 0xe4ea, 40, h / 2, 14),
            dunemenu.numero(cr, "0123456789%", 60, 2, 20))), True, True, 0)
        w.add(box)
        w.realize()
        box.show_all()
        import cairo
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, 300, 40)
        c = cairo.Context(s)
        dunemenu.rotulo(c, "WI-FI", 2, 20, 13)
        dunemenu.icono(c, 0xe4ea, 40, 20, 14)
        dunemenu.numero(c, "0123456789", 60, 2, 20)
        dunemenu.cifra(c, "0123456789", 60, 2, 20)
        w.destroy()
    except Exception:
        traceback.print_exc()
    return False


def main():
    GLib.idle_add(precalentar)
    if not os.path.exists(FIFO):
        os.mkfifo(FIFO, 0o600)
    fd = os.open(FIFO, os.O_RDONLY | os.O_NONBLOCK)
    keep = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)   # evita EOF continuo sin escritores
    GLib.io_add_watch(fd, GLib.IO_IN, on_fifo)
    with open(PIDF, "w") as f:
        f.write(str(os.getpid()))
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, lambda: Gtk.main_quit() or False)
    try:
        Gtk.main()
    finally:
        os.close(keep)
        try:
            if open(PIDF).read().strip() == str(os.getpid()):
                os.remove(PIDF)
        except OSError:
            pass


if __name__ == "__main__":
    main()
