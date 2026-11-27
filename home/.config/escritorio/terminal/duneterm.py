#!/usr/bin/env python3
"""Duneterm: terminal con el cristal de los widgets del escritorio.

Mismo motor que xfce4-terminal (VTE). La ventana no lleva marco del gestor de
ventanas: la barra de titulo es nuestra (cristal algo mas oscuro), y su clic
derecho trae las opciones del antiguo menu (Archivo, Editar, Ver, Terminal,
Pestanas). El fondo es menulib.draw_glass (negro 45 % + borde de 1 px); el
desenfoque, las esquinas y la sombra los pone picom.

Uso: duneterm [-x|-e ORDEN...] [-w CARPETA] [-T TITULO]
Atajos: Ctrl+Mayus+C/V copiar/pegar, Ctrl+Mayus+T pestana, Ctrl+Mayus+N ventana,
Ctrl+Mayus+W cerrar pestana, Ctrl+Mayus+Q cerrar ventana, Ctrl+AvPag/RePag
pestanas, Ctrl + / - / 0 tamano de letra, F11 pantalla completa.
Ctrl+clic en un enlace lo abre.
"""
import os, sys, math, shlex
import cairo

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
gi.require_version("PangoCairo", "1.0")
gi.require_version("GdkX11", "3.0")
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)   # set_wmclass
from gi.repository import Gtk, Gdk, GLib, Gio, Pango, PangoCairo, Vte

sys.path.insert(0, os.path.expanduser("~/.config/polybar"))
import menulib                                  # draw_glass / rounded_rect / RADIUS / GLASS
# cristal de la terminal: un 10 % mas oscuro que el de los widgets
# (deja pasar el 90 % de lo que deja pasar GLASS: 0.55 -> 0.495, alfa 0.505)
CRISTAL = 1 - (1 - menulib.GLASS) * 0.90

# un proceso por version del archivo: si se edita, las ventanas nuevas ya no se cuelgan del proceso viejo
APP_ID = os.environ.get("DUNETERM_ID") or "local.duneterm.v%d" % int(os.path.getmtime(os.path.realpath(__file__)))

# --- aspecto (igual que la configuracion de xfce4-terminal que hicimos)
FUENTE = "SF Mono 13"
TEXTO = "#fcf2d9"            # crema de los widgets
ACENTO = "#ff6a00"           # naranja: negrita, cursor
SELECCION = "#6b3410"
PALETA = ["#1a1712", "#d9805f", "#b5c48f", "#f3cfa2", "#ff6a00", "#d8a0b8", "#ff9a4d", "#f9e2bd",
          "#6e655a", "#f0a080", "#cfdcaa", "#f9e2bd", "#ff8a33", "#ecbfd2", "#ffbb85", "#fefaf0"]
BARRA_H = 36                 # alto de la barra de titulo
OSCURO_BARRA = 0.20          # negro extra sobre el cristal en la barra ("un poco oscurecida")
BORDE = 6                    # franja para redimensionar (no hay marco del gestor)
CREMA = (0.988, 0.949, 0.851)
ARENA_SEC = (0.80, 0.72, 0.61)
NARANJA = (1.0, 0.416, 0.0)

CSS = b"""
#duneterm, #duneterm.background { background: none; }
#duneterm box, #duneterm notebook, #duneterm notebook > stack { background: none; border: none; box-shadow: none; }
#duneterm notebook > header { background: none; border: none; box-shadow: none; padding: 0 12px; }
#duneterm notebook > header tab { background: none; border: none; box-shadow: none; padding: 4px 14px; min-height: 0;
    color: rgba(252, 242, 217, 0.55); font-family: "Overpass"; font-size: 12px; }
#duneterm notebook > header tab:checked { color: #fcf2d9; box-shadow: inset 0 -2px #faac49; }
#duneterm notebook > header tab button { padding: 0; min-height: 16px; min-width: 16px; color: rgba(252, 242, 217, 0.5); }
#duneterm notebook > header tab button:hover { color: #faac49; background: none; }
#duneterm vte-terminal { padding: 10px 20px 16px 20px; }
"""


def rgba(s, a=1.0):
    c = Gdk.RGBA()
    c.parse(s)
    c.alpha = a
    return c


class Barra(Gtk.DrawingArea):
    """Barra de titulo: titulo centrado y tres botones a la derecha."""
    BOTONES = ("min", "max", "cerrar")

    def __init__(self, ventana):
        super().__init__()
        self.v = ventana
        self.set_size_request(-1, BARRA_H)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                        | Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("leave-notify-event", lambda *a: self.encima(None))
        self.sobre = None
        self.pulsado = None
        self.arrastre = None

    def zonas(self):
        w = self.get_allocated_width()
        x = w - 14 - 28
        z = {}
        for b in reversed(self.BOTONES):
            z[b] = (x, (BARRA_H - 28) / 2, 28, 28)
            x -= 32
        return z

    def boton_en(self, x, y):
        for b, (bx, by, bw, bh) in self.zonas().items():
            if bx <= x < bx + bw and by <= y < by + bh:
                return b
        return None

    def encima(self, b):
        if b != self.sobre:
            self.sobre = b
            self.queue_draw()

    def on_motion(self, w, e):
        a = self.arrastre
        if a and e.state & Gdk.ModifierType.BUTTON1_MASK and abs(e.x_root - a[0]) + abs(e.y_root - a[1]) > 4:
            self.arrastre = None
            self.v.begin_move_drag(1, int(a[0]), int(a[1]), e.time)
            return True
        self.encima(self.boton_en(e.x, e.y))

    def on_press(self, w, e):
        b = self.boton_en(e.x, e.y)
        if e.button == 1 and b:
            self.pulsado = b
            return True
        if e.type == Gdk.EventType._2BUTTON_PRESS and e.button == 1:
            self.v.alternar_max()
            return True
        if e.type != Gdk.EventType.BUTTON_PRESS:
            return True
        if e.button == 1:                               # se mueve al arrastrar (asi llega el doble clic)
            self.arrastre = (e.x_root, e.y_root)
        elif e.button == 2:
            self.v.get_window().lower()
        elif e.button == 3:
            self.v.menu(e, barra=True)
        return True

    def on_release(self, w, e):
        b = self.boton_en(e.x, e.y)
        if e.button == 1 and b and b == self.pulsado:
            {"min": self.v.iconify, "max": self.v.alternar_max, "cerrar": self.v.cerrar}[b]()
        self.pulsado = None
        self.arrastre = None
        return True

    def on_draw(self, w, cr):
        W = self.get_allocated_width()
        activa = self.v.is_active()
        # la barra, un poco mas oscura que el resto del cristal (sin tapar el borde de 1 px)
        cr.save()
        if self.v.cuadrada():
            cr.rectangle(0, 0, W, BARRA_H)
        else:
            r = menulib.RADIUS
            menulib.rounded_rect(cr, 1, 2, W - 2, BARRA_H + 2 * r, r - 1)
            cr.clip()
            cr.rectangle(0, 0, W, BARRA_H)
        cr.set_source_rgba(0, 0, 0, OSCURO_BARRA)
        cr.fill()
        cr.restore()
        g = cairo.LinearGradient(0, 0, W, 0)            # separacion barra / texto
        g.add_color_stop_rgba(0, 1, 1, 1, 0)
        g.add_color_stop_rgba(0.5, 1, 1, 1, 0.08)
        g.add_color_stop_rgba(1, 1, 1, 1, 0)
        cr.set_source(g)
        cr.rectangle(0, BARRA_H - 1, W, 1)
        cr.fill()
        # el titulo
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Overpass 10.5"))
        lay.set_text(self.v.titulo_actual(), -1)
        lay.set_ellipsize(Pango.EllipsizeMode.END)
        lay.set_width(int((W - 2 * 130) * Pango.SCALE))
        lay.set_alignment(Pango.Alignment.CENTER)
        _, log = lay.get_pixel_extents()
        cr.set_source_rgba(*(CREMA if activa else ARENA_SEC), 0.92 if activa else 0.7)
        cr.move_to(130, (BARRA_H - log.height) / 2)
        PangoCairo.show_layout(cr, lay)
        # botones (lineas finas, como los iconos de los widgets)
        for b, (bx, by, bw, bh) in self.zonas().items():
            cx, cy = bx + bw / 2, by + bh / 2
            if self.sobre == b:
                cr.arc(cx, cy, 13, 0, 2 * math.pi)
                cr.set_source_rgba(1, 1, 1, 0.08)
                cr.fill()
            col = NARANJA if self.sobre == b else CREMA
            cr.set_source_rgba(*col, 1.0 if self.sobre == b else (0.75 if activa else 0.45))
            cr.set_line_width(1.4)
            cr.set_line_cap(1)
            if b == "min":
                cr.move_to(cx - 5, cy + 0.5)
                cr.line_to(cx + 5, cy + 0.5)
            elif b == "max":
                if self.v.maximizada:
                    menulib.rounded_rect(cr, cx - 3.5, cy - 2.5, 7, 7, 1.5)
                    cr.move_to(cx - 1.5, cy - 5)
                    cr.line_to(cx + 5, cy - 5)
                    cr.line_to(cx + 5, cy + 1.5)
                else:
                    menulib.rounded_rect(cr, cx - 4.5, cy - 4.5, 9, 9, 2)
            else:
                cr.move_to(cx - 4.5, cy - 4.5)
                cr.line_to(cx + 4.5, cy + 4.5)
                cr.move_to(cx + 4.5, cy - 4.5)
                cr.line_to(cx - 4.5, cy + 4.5)
            cr.stroke()
        return False


class Ventana(Gtk.ApplicationWindow):
    def __init__(self, app, orden=None, carpeta=None, titulo=None):
        super().__init__(application=app)
        self.set_name("duneterm")
        self.set_wmclass("duneterm", "Duneterm")
        self.set_title("Terminal")
        self.set_icon_name("duneterm")
        self.set_decorated(False)
        self.set_app_paintable(True)
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_default_size(980, 620)
        self.maximizada = False
        self.completa = False
        self.pegada = False
        self.acoplada = False          # media pantalla / esquina: esquinas rectas
        self.titulo_fijo = titulo
        self.tam_letra = 1.0

        caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.barra = Barra(self)
        caja.pack_start(self.barra, False, False, 0)
        self.libro = Gtk.Notebook()
        self.libro.set_show_border(False)
        self.libro.set_scrollable(True)
        self.libro.connect("switch-page", lambda *a: GLib.idle_add(self.al_cambiar))
        self.libro.connect("page-removed", self.al_quitar)
        caja.pack_start(self.libro, True, True, 0)
        self.caja = caja
        self.add(caja)
        self.margenes()

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_borde)
        self.connect("motion-notify-event", self.on_cursor)
        self.connect("key-press-event", self.on_tecla)
        self.connect("window-state-event", self.on_estado)
        self.connect("configure-event", self.on_geometria)
        self.connect("notify::is-active", lambda *a: self.barra.queue_draw())
        self.connect("delete-event", lambda *a: self.cerrar() or True)

        self.nueva_pestana(orden, carpeta)
        self.show_all()

    # --- cristal: el de los widgets (sin esquinas si ocupa toda la pantalla)
    def on_draw(self, w, cr):
        if self.cuadrada():
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_rgba(0, 0, 0, CRISTAL)
            cr.paint()
            cr.set_operator(cairo.OPERATOR_OVER)
        else:
            menulib.draw_glass(w, cr, CRISTAL, borde=menulib.BORDE_ORO)   # linea oro como menus y widgets
        return False

    def cuadrada(self):
        return self.maximizada or self.completa or self.acoplada

    def on_geometria(self, w, e):
        """Acoplada = ocupa todo el alto util o esta encajada en una esquina del
        area de trabajo (mosaico de xfwm4). Misma regla que picom.conf."""
        gw = self.get_window()
        if gw is None:
            return False
        x, y = gw.get_root_origin()
        ww, hh = e.width, e.height
        wa = self.get_display().get_monitor_at_window(gw).get_workarea()
        T = 3
        alto = hh >= wa.height - T
        lado = x <= wa.x + T or x + ww >= wa.x + wa.width - T
        borde_v = y <= wa.y + T or y + hh >= wa.y + wa.height - T
        nueva = alto or (lado and borde_v)
        if nueva != self.acoplada:
            self.acoplada = nueva
            self.queue_draw()
            self.barra.queue_draw()
        return False

    def margenes(self):
        m = 0 if (self.maximizada or self.completa) else BORDE
        self.libro.set_margin_start(m)                  # la barra va de borde a borde
        self.libro.set_margin_end(m)
        self.libro.set_margin_bottom(m)

    def on_estado(self, w, e):
        st = e.new_window_state
        self.maximizada = bool(st & (Gdk.WindowState.MAXIMIZED | Gdk.WindowState.TILED))
        self.completa = bool(st & Gdk.WindowState.FULLSCREEN)
        self.pegada = bool(st & Gdk.WindowState.STICKY)
        self.barra.set_visible(not self.completa)
        self.margenes()
        self.queue_draw()
        return False

    # --- redimensionar por los bordes (no hay marco)
    def borde_en(self, x, y):
        if self.maximizada or self.completa:
            return None
        W, H = self.get_allocated_width(), self.get_allocated_height()
        izq, der, abajo, arriba = x < BORDE + 4, x > W - BORDE - 4, y > H - BORDE - 4, y < 4
        E = Gdk.WindowEdge
        if abajo and izq: return E.SOUTH_WEST
        if abajo and der: return E.SOUTH_EAST
        if arriba and izq: return E.NORTH_WEST
        if arriba and der: return E.NORTH_EAST
        if abajo: return E.SOUTH
        if izq: return E.WEST
        if der: return E.EAST
        if arriba: return E.NORTH
        return None

    CURSORES = {"SOUTH_WEST": "sw-resize", "SOUTH_EAST": "se-resize", "NORTH_WEST": "nw-resize",
                "NORTH_EAST": "ne-resize", "SOUTH": "s-resize", "NORTH": "n-resize",
                "WEST": "w-resize", "EAST": "e-resize"}

    def on_cursor(self, w, e):
        if e.window != self.get_window():
            return False
        b = self.borde_en(e.x, e.y)
        nombre = self.CURSORES.get(b.value_nick.upper().replace("-", "_")) if b is not None else None
        cur = Gdk.Cursor.new_from_name(self.get_display(), nombre) if nombre else None
        self.get_window().set_cursor(cur)
        return False

    def on_borde(self, w, e):
        if e.window != self.get_window() or e.button != 1:
            return False
        b = self.borde_en(e.x, e.y)
        if b is not None:
            self.begin_resize_drag(b, e.button, int(e.x_root), int(e.y_root), e.time)
            return True
        return False

    # --- pestanas
    def term(self):
        p = self.libro.get_nth_page(self.libro.get_current_page())
        return p

    def nueva_pestana(self, orden=None, carpeta=None):
        t = Vte.Terminal()
        t.set_font(Pango.FontDescription(FUENTE))
        t.set_font_scale(self.tam_letra)
        t.set_colors(rgba(TEXTO), rgba("#000000", 0.0), [rgba(c) for c in PALETA])
        t.set_color_bold(rgba(ACENTO))
        t.set_color_cursor(rgba(ACENTO))
        t.set_color_cursor_foreground(rgba("#14110d"))
        t.set_color_highlight(rgba(SELECCION))
        t.set_color_highlight_foreground(rgba("#fefaf0"))
        t.set_bold_is_bright(False)
        t.set_clear_background(False)                   # no borrar: debajo esta el cristal de la ventana
        t.set_scrollback_lines(20000)
        t.set_audible_bell(False)
        t.set_mouse_autohide(True)
        t.set_allow_hyperlink(True)
        t.set_cursor_blink_mode(Vte.CursorBlinkMode.OFF)
        try:
            rx = Vte.Regex.new_for_match(r"(https?|file)://[^\s<>\"'`]+[^\s<>\"'`.,;:!?)\]]", -1, 0x00080400)
            t.match_set_cursor_name(t.match_add_regex(rx, 0), "pointer")
        except GLib.Error:
            pass
        t.connect("child-exited", self.al_salir)
        t.connect("window-title-changed", lambda t: self.al_titulo(t))
        t.connect("button-press-event", self.on_clic_texto)
        t.pid = None
        carpeta = carpeta or self.carpeta_actual() or os.path.expanduser("~")
        shell = os.environ.get("SHELL") or "/bin/bash"
        argv = ["/bin/sh", "-c", orden] if isinstance(orden, str) else (orden or [shell])
        env = ["COLORTERM=truecolor", "TERM_PROGRAM=duneterm"]
        t.spawn_async(Vte.PtyFlags.DEFAULT, carpeta, argv, env, GLib.SpawnFlags.SEARCH_PATH,
                      None, None, -1, None, self.al_lanzar, t)
        etiqueta = Gtk.Box(spacing=6)
        lbl = Gtk.Label(label="Terminal")
        lbl.set_ellipsize(Pango.EllipsizeMode.START)       # se ve el final (la carpeta)
        lbl.set_width_chars(16)
        lbl.set_max_width_chars(28)
        x = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.MENU)
        x.set_relief(Gtk.ReliefStyle.NONE)
        x.connect("clicked", lambda b: self.cerrar_pestana(t))
        etiqueta.pack_start(lbl, True, True, 0)
        etiqueta.pack_start(x, False, False, 0)
        etiqueta.show_all()
        t.lbl = lbl
        t.show()
        n = self.libro.append_page(t, etiqueta)
        self.libro.set_tab_reorderable(t, True)
        self.libro.set_show_tabs(self.libro.get_n_pages() > 1)
        self.libro.set_current_page(n)
        t.grab_focus()
        return t

    def al_lanzar(self, t, pid, err, datos=None):
        if err is not None or pid == -1:
            t = datos if isinstance(datos, Vte.Terminal) else t
            t.feed(("\r\nNo se pudo lanzar: %s\r\n" % (err.message if err else "?")).encode())
            return
        t.pid = pid

    def carpeta_actual(self):
        t = self.term() if self.libro.get_n_pages() else None
        if t is None or not getattr(t, "pid", None):
            return None
        uri = t.get_current_directory_uri()
        if uri:
            try:
                return GLib.filename_from_uri(uri)[0]
            except GLib.Error:
                pass
        try:
            return os.readlink("/proc/%d/cwd" % t.pid)
        except OSError:
            return None

    def al_salir(self, t, estado):
        self.cerrar_pestana(t)

    def cerrar_pestana(self, t=None):
        t = t or self.term()
        n = self.libro.page_num(t)
        if n >= 0:
            self.libro.remove_page(n)

    def al_quitar(self, libro, hijo, n):
        if libro.get_n_pages() == 0:
            self.destroy()
            return
        libro.set_show_tabs(libro.get_n_pages() > 1)

    def al_cambiar(self):
        t = self.term()
        if t is not None:
            t.grab_focus()
        self.barra.queue_draw()
        return False

    def al_titulo(self, t):
        tit = t.get_window_title() or "Terminal"
        t.lbl.set_text(tit)
        if t is self.term():
            self.set_title(self.titulo_actual())
            self.barra.queue_draw()

    def titulo_actual(self):
        if self.titulo_fijo:
            return self.titulo_fijo
        t = self.term() if self.libro.get_n_pages() else None
        return (t.get_window_title() if t else None) or "Terminal"

    # --- ventana
    def alternar_max(self):
        self.unmaximize() if self.maximizada else self.maximize()

    def alternar_completa(self):
        self.unfullscreen() if self.completa else self.fullscreen()

    def cerrar(self):
        self.destroy()

    def redimensionar(self):
        """Como 'Redimensionar' del gestor de ventanas: se mueve el raton (o las flechas)
        y un clic / Intro lo deja. Se le pide a xfwm con _NET_WM_MOVERESIZE_SIZE_KEYBOARD."""
        import ctypes
        x11 = ctypes.cdll.LoadLibrary("libX11.so.6")
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XInternAtom.restype = ctypes.c_ulong
        x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XSendEvent.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
        x11.XFlush.argtypes = x11.XCloseDisplay.argtypes = [ctypes.c_void_p]

        class Ev(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                        ("display", ctypes.c_void_p), ("window", ctypes.c_ulong),
                        ("message_type", ctypes.c_ulong), ("format", ctypes.c_int),
                        ("data", ctypes.c_long * 5), ("_pad", ctypes.c_long * 8)]
        d = x11.XOpenDisplay(self.get_display().get_name().encode())
        if not d:
            return False
        try:
            _, px, py, _ = self.get_screen().get_root_window().get_pointer()
            ev = Ev()
            ev.type = 33                                   # ClientMessage
            ev.send_event = 1
            ev.display = d
            ev.window = self.get_window().get_xid()
            ev.message_type = x11.XInternAtom(d, b"_NET_WM_MOVERESIZE", 0)
            ev.format = 32
            ev.data[:] = [px, py, 9, 0, 1]                 # 9 = SIZE_KEYBOARD, fuente = aplicacion
            x11.XSendEvent(d, x11.XDefaultRootWindow(d), 0, (1 << 19) | (1 << 20), ctypes.byref(ev))
            x11.XFlush(d)
        finally:
            x11.XCloseDisplay(d)
        return False

    def escritorios(self):
        """[(indice, nombre, es_el_actual)] segun el gestor de ventanas (EWMH)."""
        gw = self.get_window()
        if gw is None:
            return []
        try:
            from gi.repository import GdkX11
            n = GdkX11.X11Screen.get_number_of_desktops(self.get_screen())
            mio = gw.get_desktop()
        except Exception:
            return []
        nombres = []
        try:
            import subprocess
            out = subprocess.run(["xprop", "-root", "_NET_DESKTOP_NAMES"], capture_output=True,
                                 text=True, timeout=1).stdout
            if "=" in out:
                nombres = [x.strip().strip('"') for x in out.split("=", 1)[1].split('",')]
        except Exception:
            pass
        def nombre(i):
            x = nombres[i] if i < len(nombres) else ""
            return x if x and not x.isdigit() else "Escritorio %s" % (x or i + 1)
        return [(i, nombre(i), i == mio) for i in range(n)]

    def mover_a(self, i):
        self.get_window().move_to_desktop(i)

    def letra(self, f):
        self.tam_letra = 1.0 if f is None else max(0.5, min(3.0, self.tam_letra * f))
        for i in range(self.libro.get_n_pages()):
            self.libro.get_nth_page(i).set_font_scale(self.tam_letra)

    def poner_titulo(self):
        d = Gtk.Dialog(title="Título de la ventana", transient_for=self, modal=True)
        d.add_buttons("Cancelar", Gtk.ResponseType.CANCEL, "Aceptar", Gtk.ResponseType.OK)
        d.set_default_response(Gtk.ResponseType.OK)
        e = Gtk.Entry(text=self.titulo_fijo or "", activates_default=True)
        e.set_placeholder_text("vacío = el que ponga el programa")
        b = d.get_content_area()
        b.set_border_width(12)
        b.add(e)
        d.show_all()
        if d.run() == Gtk.ResponseType.OK:
            self.titulo_fijo = e.get_text().strip() or None
            self.set_title(self.titulo_actual())
            self.barra.queue_draw()
        d.destroy()

    def on_clic_texto(self, t, e):
        if e.button == 1 and e.state & Gdk.ModifierType.CONTROL_MASK:
            uri = t.hyperlink_check_event(e) or t.match_check_event(e)[0]
            if uri:
                try:
                    Gio.AppInfo.launch_default_for_uri(uri, None)
                except GLib.Error as err:
                    print("enlace:", err, file=sys.stderr)
                return True
        if e.button == 3 and e.type == Gdk.EventType.BUTTON_PRESS:
            self.menu(e, barra=False)
            return True
        return False

    # --- el menu (lo que antes estaba en la barra de menu)
    def menu(self, e, barra):
        t = self.term()
        app = self.get_application()
        m = Gtk.Menu()
        m.attach_to_widget(self, None)

        def item(texto, f, atajo=None, activo=True, en=m):
            it = Gtk.MenuItem()
            caja = Gtk.Box(spacing=24)
            caja.pack_start(Gtk.Label(label=texto, xalign=0), True, True, 0)
            if atajo:
                a = Gtk.Label(label=atajo, xalign=1)
                a.get_style_context().add_class("dim-label")
                caja.pack_end(a, False, False, 0)
            it.add(caja)
            it.set_sensitive(activo)
            it.connect("activate", lambda *_: f())
            en.append(it)
            return it

        def sub(texto):
            it = Gtk.MenuItem(label=texto)
            s = Gtk.Menu()
            it.set_submenu(s)
            m.append(it)
            return s

        def sep(en=m):
            en.append(Gtk.SeparatorMenuItem())

        hay_sel = t is not None and t.get_has_selection()
        if not barra:                                     # en el texto: lo de siempre a mano
            item("Copiar", lambda: t.copy_clipboard_format(Vte.Format.TEXT), "Ctrl+Mayús+C", hay_sel)
            item("Pegar", lambda: t.paste_clipboard(), "Ctrl+Mayús+V")
            sep()
        s = sub("Archivo")
        item("Nueva pestaña", lambda: self.nueva_pestana(), "Ctrl+Mayús+T", en=s)
        item("Nueva ventana", lambda: Ventana(app, carpeta=self.carpeta_actual()), "Ctrl+Mayús+N", en=s)
        sep(s)
        item("Cerrar pestaña", lambda: self.cerrar_pestana(), "Ctrl+Mayús+W", en=s)
        item("Cerrar ventana", self.cerrar, "Ctrl+Mayús+Q", en=s)
        s = sub("Editar")
        item("Copiar", lambda: t.copy_clipboard_format(Vte.Format.TEXT), "Ctrl+Mayús+C", hay_sel, en=s)
        item("Copiar como HTML", lambda: t.copy_clipboard_format(Vte.Format.HTML), None, hay_sel, en=s)
        item("Pegar", lambda: t.paste_clipboard(), "Ctrl+Mayús+V", en=s)
        item("Pegar selección", lambda: t.paste_primary(), "Mayús+Insert", en=s)
        sep(s)
        item("Seleccionar todo", lambda: t.select_all(), "Ctrl+Mayús+A", en=s)
        s = sub("Ver")
        item("Salir de pantalla completa" if self.completa else "Pantalla completa",
             self.alternar_completa, "F11", en=s)
        item("Restaurar" if self.maximizada else "Maximizar", self.alternar_max, en=s)
        sep(s)
        item("Ampliar", lambda: self.letra(1.1), "Ctrl++", en=s)
        item("Reducir", lambda: self.letra(1 / 1.1), "Ctrl+-", en=s)
        item("Tamaño normal", lambda: self.letra(None), "Ctrl+0", en=s)
        s = sub("Terminal")
        item("Establecer título…", self.poner_titulo, en=s)
        sep(s)
        item("Restablecer", lambda: t.reset(True, False), en=s)
        item("Restablecer y limpiar", lambda: t.reset(True, True), en=s)
        s = sub("Pestañas")
        n = self.libro.get_n_pages()
        item("Pestaña anterior", lambda: self.libro.prev_page(), "Ctrl+RePág", n > 1, en=s)
        item("Pestaña siguiente", lambda: self.libro.next_page(), "Ctrl+AvPág", n > 1, en=s)
        if barra:                                         # lo que daba el gestor de ventanas
            sep()
            item("Minimizar", self.iconify)
            item("Restaurar" if self.maximizada else "Maximizar", self.alternar_max)
            item("Redimensionar", lambda: GLib.timeout_add(350, self.redimensionar),   # cuando el menu suelte el raton
                 activo=not (self.maximizada or self.completa))
            item("Salir de pantalla completa" if self.completa else "Pantalla completa",
                 self.alternar_completa, "F11")
            esc = self.escritorios()
            if esc:
                s = sub("Mover a escritorio")
                for i, nombre, actual in esc:
                    item(nombre, lambda i=i: self.mover_a(i), activo=not actual, en=s)
                sep(s)
                todos = Gtk.CheckMenuItem(label="En todos los escritorios")
                todos.set_active(self.pegada)
                todos.connect("toggled", lambda w: self.stick() if w.get_active() else self.unstick())
                s.append(todos)
            sep()
            item("Cerrar", self.cerrar, "Ctrl+Mayús+Q")
        m.show_all()
        m.connect("deactivate", lambda *_: GLib.idle_add(lambda: (t and t.grab_focus()) and False))
        m.popup_at_pointer(e)

    # --- atajos
    def on_tecla(self, w, e):
        k = Gdk.keyval_to_lower(e.keyval)
        mods = e.state & Gtk.accelerator_get_default_mod_mask()
        C, S = Gdk.ModifierType.CONTROL_MASK, Gdk.ModifierType.SHIFT_MASK
        t = self.term()
        if mods == C | S:
            acc = {Gdk.KEY_c: lambda: t.copy_clipboard_format(Vte.Format.TEXT),
                   Gdk.KEY_v: lambda: t.paste_clipboard(),
                   Gdk.KEY_t: lambda: self.nueva_pestana(),
                   Gdk.KEY_n: lambda: Ventana(self.get_application(), carpeta=self.carpeta_actual()),
                   Gdk.KEY_w: lambda: self.cerrar_pestana(),
                   Gdk.KEY_q: self.cerrar,
                   Gdk.KEY_a: lambda: t.select_all()}.get(k)
            if acc:
                acc()
                return True
        if mods == C:
            if k in (Gdk.KEY_plus, Gdk.KEY_equal, Gdk.KEY_KP_Add):
                self.letra(1.1); return True
            if k in (Gdk.KEY_minus, Gdk.KEY_KP_Subtract):
                self.letra(1 / 1.1); return True
            if k in (Gdk.KEY_0, Gdk.KEY_KP_0):
                self.letra(None); return True
            if k == Gdk.KEY_Page_Up:
                self.libro.prev_page(); return True
            if k == Gdk.KEY_Page_Down:
                self.libro.next_page(); return True
        if mods == S and k == Gdk.KEY_Insert:
            t.paste_primary(); return True
        if mods == 0 and k == Gdk.KEY_F11:
            self.alternar_completa(); return True
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        prov = Gtk.CssProvider()
        prov.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

    def do_command_line(self, cl):
        args = cl.get_arguments()[1:]
        orden = carpeta = titulo = None
        i = 0
        while i < len(args):
            a = args[i]
            if a in ("-x", "--execute"):                  # el resto es la orden
                orden = args[i + 1:]
                break
            if a in ("-e", "--command") and i + 1 < len(args):
                orden = shlex.split(args[i + 1]); i += 2; continue
            if a.startswith("--command="):
                orden = shlex.split(a.split("=", 1)[1]); i += 1; continue
            if a in ("-w", "--working-directory", "--default-working-directory") and i + 1 < len(args):
                carpeta = args[i + 1]; i += 2; continue
            if a.startswith("--working-directory="):
                carpeta = a.split("=", 1)[1]; i += 1; continue
            if a in ("-T", "--title") and i + 1 < len(args):
                titulo = args[i + 1]; i += 2; continue
            i += 1                                        # opciones de otras terminales: se ignoran
        carpeta = carpeta or cl.get_cwd()
        v = Ventana(self, orden or None, carpeta, titulo)
        v.present()
        return 0


if __name__ == "__main__":
    sys.exit(App().run(sys.argv))
