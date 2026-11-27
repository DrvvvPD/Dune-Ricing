#!/usr/bin/env python3
import gi, math, os, re, signal, subprocess, sys, threading, time
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo

# ---------- Ajustes ----------
TOP_GAP = 32      # distancia a la barra
GLASS = 0.45      # opacidad del fondo (igual que el buscador de rofi: #00000073)
RADIUS = 16       # esquinas (igual que corner-radius de picom)
REVEAL_MS = 0     # sin bajada en GTK: redimensionar la ventana en cada fotograma daba tirones.
                  # El menu aparece ya a su tamaño y lo anima picom (GPU, 60 fps): "appear"/"disappear".
MARGIN = 10       # margen mínimo con el borde de la pantalla
SCALE = 1.3225    # tamaño de todos los desplegables (1.0 = original; 1.15 -> +15 % el 2026-11-15)

# Modo servidor (menud.py): un solo proceso con GTK ya cargado abre los menús
# al instante. Los menús se destruyen al cerrarse en vez de salir del proceso.
SERVER = False
OPEN = {}          # nombre -> ventana abierta
LAST_CLOSED = {}   # nombre -> hora de cierre (evita reabrir con el mismo clic)
BAR_H = 28


def pastilla(name, abrir=True):
    """Pastilla bajo el icono de la barra mientras su menu esta abierto.
    La dibuja barfondo.py (fondo de la barra): aqui solo se le avisa.
    abrir=True: si el puntero esta sobre la barra, la pone bajo el icono clicado.
    abrir=False: la quita, solo si sigue siendo la de este menu."""
    f = "/tmp/barra-pastilla"
    try:
        if abrir:
            _s, x, y = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
            if y >= BAR_H:
                return
            txt = f"{name} {x}\n"
        else:
            try:
                if open(f).read().split()[:1] != [name]:
                    return
            except OSError:
                return
            txt = ""
        with open(f, "w") as fh:
            fh.write(txt)
        os.kill(int(open("/tmp/barfondo.pid").read()), signal.SIGUSR2)
    except (OSError, ValueError):
        pass


def S(v):
    """Escala una medida en px (las de 1px se quedan en 1px)."""
    return v if abs(v) <= 1 else round(v * SCALE)


def scale_css(css):
    """Multiplica por SCALE todos los 'Npx' de una hoja CSS (bytes)."""
    return re.sub(rb"(-?\d+(?:\.\d+)?)px",
                  lambda m: b"%dpx" % S(float(m.group(1))) if abs(float(m.group(1))) > 1
                  else m.group(0), css)


def rounded_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


BORDE_ORO = (0.980, 0.675, 0.286, 0.30)   # #faac49 al 30 %: borde de rofi, agenda y menus de la barra


def draw_glass(widget, cr, alfa=None, borde=None):
    """Fondo de cristal con esquinas suavizadas (encajan con el recorte de
    picom, radio RADIUS), borde interior en degradado y brillo superior
    que se desvanece en los extremos."""
    import cairo
    w, h = widget.get_allocated_width(), widget.get_allocated_height()
    cr.set_operator(cairo.OPERATOR_SOURCE)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.set_antialias(cairo.ANTIALIAS_BEST)
    r = RADIUS
    if h < 2 * r + 4:
        return False
    # relleno
    rounded_rect(cr, 0, 0, w, h, r)
    cr.set_source_rgba(0, 0, 0, GLASS if alfa is None else alfa)
    cr.fill()
    # borde: 1px por dentro, más claro arriba
    rounded_rect(cr, 0.5, 0.5, w - 1, h - 1, r - 0.5)
    if borde:                      # (r, g, b, a): borde de color liso (agenda: dorado como rofi)
        cr.set_source_rgba(*borde)
    else:
        g = cairo.LinearGradient(0, 0, 0, h)
        g.add_color_stop_rgba(0, 1, 1, 1, 0.20)
        g.add_color_stop_rgba(min(0.35, 60 / h), 1, 1, 1, 0.09)
        g.add_color_stop_rgba(1, 1, 1, 1, 0.06)
        cr.set_source(g)
    cr.set_line_width(1)
    cr.stroke()
    # brillo superior (segunda línea, se desvanece hacia los lados)
    hl = cairo.LinearGradient(r, 0, w - r, 0)
    hl.add_color_stop_rgba(0, 1, 1, 1, 0)
    hl.add_color_stop_rgba(0.5, 1, 1, 1, 0.16)
    hl.add_color_stop_rgba(1, 1, 1, 1, 0)
    cr.set_source(hl)
    cr.move_to(r, 1.5)
    cr.line_to(w - r, 1.5)
    cr.stroke()
    return False

CSS = b"""
window, window.background, decoration { background: none; background-color: transparent; box-shadow: none; border: none; }
label { color: #f5f5f7; font-family: "Overpass", "JetBrainsMono Nerd Font"; font-size: 15px; }
.title { font-size: 17px; font-weight: 600; }
.sub { color: #98989d; font-size: 12px; }
.cap { color: #c7c7cc; font-size: 12px; }
.gl { color: #98989d; font-family: "JetBrainsMono Nerd Font"; font-size: 13px; }
.ib { color: #ffffff; font-family: "JetBrainsMono Nerd Font"; font-size: 16px; min-width: 34px; min-height: 34px; border-radius: 10px; background-color: #faac49; }
.ib.off { color: #d1d1d6; background-color: rgba(255,255,255,0.14); }
.circ { color: #ffffff; font-family: "JetBrainsMono Nerd Font"; font-size: 21px; min-width: 56px; min-height: 56px; border-radius: 28px; background-color: rgba(255,255,255,0.12); }
box.row { padding: 8px 10px; border-radius: 12px; background-color: transparent; }
box.row.sel { background-color: rgba(255,255,255,0.10); }
box.cell { padding: 10px 2px 8px 2px; border-radius: 14px; background-color: transparent; }
box.cell.sel .circ { background-color: #faac49; }
separator { background-color: rgba(255,255,255,0.10); min-height: 1px; }
entry { background-color: rgba(255,255,255,0.10); color: #f5f5f7; border: none; border-radius: 10px; padding: 10px 12px; min-height: 0; box-shadow: none; font-size: 15px; caret-color: #faac49; }
entry:focus { background-color: rgba(255,255,255,0.14); box-shadow: none; }
"""


def hbox(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=S(spacing))

def vbox(spacing=0):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=S(spacing))

def label(text, cls=None, xalign=None, ellipsize=False, chars=None):
    l = Gtk.Label(label=text)
    if cls:
        l.get_style_context().add_class(cls)
    if xalign is not None:
        l.set_xalign(xalign)
    if ellipsize:
        l.set_ellipsize(3)
    if chars:
        l.set_max_width_chars(chars)
    return l

def glyph(text):
    return label(text, "gl")

class Glyph(Gtk.DrawingArea):
    """Icono centrado por su tamaño real (no por el de la tipografía)."""
    def __init__(self, text, cls, fsize, box, off=False):
        super().__init__()
        self.text, self.fsize = text, fsize * SCALE
        ctx = self.get_style_context()
        ctx.add_class(cls)
        if off:
            ctx.add_class("off")
        self.set_size_request(S(box), S(box))
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        ctx = self.get_style_context()
        W, H = self.get_allocated_width(), self.get_allocated_height()
        Gtk.render_background(ctx, cr, 0, 0, W, H)
        layout = PangoCairo.create_layout(cr)
        fd = Pango.FontDescription("JetBrainsMono Nerd Font")
        fd.set_absolute_size(self.fsize * Pango.SCALE)
        layout.set_font_description(fd)
        layout.set_text(self.text, -1)
        ink, _ = layout.get_pixel_extents()
        cr.move_to((W - ink.width) / 2 - ink.x, (H - ink.height) / 2 - ink.y)
        Gdk.cairo_set_source_rgba(cr, ctx.get_color(Gtk.StateFlags.NORMAL))
        PangoCairo.show_layout(cr, layout)
        return False


def ibox(g, on=True):
    gl = Glyph(g, "ib", 17, 34, off=not on)
    gl.set_valign(Gtk.Align.CENTER)
    gl.set_halign(Gtk.Align.CENTER)
    return gl


class Toggle(Gtk.DrawingArea):
    """Interruptor deslizante dibujado a mano (no depende del tema GTK)."""
    W, H = S(46), S(28)

    def __init__(self, on, cb):
        super().__init__()
        self.on, self.cb = bool(on), cb
        self.pos = 1.0 if self.on else 0.0
        self.set_size_request(self.W, self.H)
        self.set_valign(Gtk.Align.CENTER)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_press)

    def on_press(self, *a):
        self.on = not self.on
        target = 1.0 if self.on else 0.0

        def step():
            d = target - self.pos
            if abs(d) < 0.06:
                self.pos = target
                self.queue_draw()
                return False
            self.pos += d * 0.35
            self.queue_draw()
            return True
        GLib.timeout_add(16, step)
        self.cb(self.on)
        return True

    def on_draw(self, w, cr):
        W, H, t = self.W, self.H, self.pos
        r = H / 2
        cr.new_sub_path()
        cr.arc(W - r, r, r, -math.pi / 2, math.pi / 2)
        cr.arc(r, r, r, math.pi / 2, 3 * math.pi / 2)
        cr.close_path()
        cr.set_source_rgba(1, 1 * (1 - t) + 0.416 * t, 1 * (1 - t), 0.22 * (1 - t) + t)
        cr.fill()
        kr = r - 3
        cr.arc(r + t * (W - H), r, kr, 0, 2 * math.pi)
        cr.set_source_rgba(1, 1, 1, 1)
        cr.fill()
        return False


class Bars(Gtk.DrawingArea):
    """Barras de señal WiFi."""
    def __init__(self, sig):
        super().__init__()
        self.n = 0 if sig <= 0 else 1 + (sig >= 25) + (sig >= 50) + (sig >= 75)
        self.set_size_request(S(22), S(16))
        self.set_valign(Gtk.Align.CENTER)
        self.set_margin_start(S(8))
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        cr.scale(SCALE, SCALE)
        for i in range(4):
            bh = 5 + i * 3.5
            cr.set_source_rgba(1, 1, 1, 0.92 if i < self.n else 0.25)
            cr.rectangle(i * 6, 16 - bh, 4, bh)
            cr.fill()
        return False


class Bar(Gtk.DrawingArea):
    """Barra de progreso fina (batería)."""
    def __init__(self, frac, color):
        super().__init__()
        self.frac, self.color = max(0.0, min(1.0, frac)), color
        self.set_size_request(-1, S(6))
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        W, H = self.get_allocated_width(), self.get_allocated_height()
        r = H / 2

        def pill(wd):
            cr.new_sub_path()
            cr.arc(wd - r, r, r, -math.pi / 2, math.pi / 2)
            cr.arc(r, r, r, math.pi / 2, 3 * math.pi / 2)
            cr.close_path()
        cr.set_source_rgba(1, 1, 1, 0.14)
        pill(W)
        cr.fill()
        cr.set_source_rgba(*self.color)
        pill(max(H, W * self.frac))
        cr.fill()
        return False


def single_instance(name):
    """Segundo clic en el icono = cierra el menú abierto."""
    if SERVER:
        return
    pidf, closed = f"/tmp/dm-{name}.pid", f"/tmp/dm-{name}.closed"
    try:
        pid = int(open(pidf).read().strip())
        with open(f"/proc/{pid}/cmdline") as f:
            if name in f.read() and pid != os.getpid():
                os.kill(pid, signal.SIGTERM)
                sys.exit(0)
    except (OSError, ValueError):
        pass
    try:
        if time.time() - os.path.getmtime(closed) < 0.4:
            sys.exit(0)
    except OSError:
        pass
    open(pidf, "w").write(str(os.getpid()))


class DropMenu(Gtk.Window):
    def __init__(self, name, width):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.name, self.width = name, S(width)
        self.items, self.sel = [], -1
        self.closing, self.armed, self.esc_hook = False, False, None
        self.pidf = f"/tmp/dm-{name}.pid"
        self.closedf = f"/tmp/dm-{name}.closed"
        self.cx = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()[1]

        GLib.set_prgname("volmix")
        self.set_wmclass("volmix", "volmix")   # misma clase que el mezclador: opacidad 100 en picom
        self.set_title(name)
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.stick()
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self.set_size_request(self.width, -1)

        prov = Gtk.CssProvider()
        prov.load_from_data(scale_css(CSS))
        self.add_screen_css(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)

        self.body = vbox(8)
        for m in ("top", "bottom", "start", "end"):
            getattr(self.body, f"set_margin_{m}")(S(14))
        self.rev = Gtk.Revealer()
        self.rev.set_transition_type(Gtk.RevealerTransitionType.NONE)
        self.rev.set_transition_duration(REVEAL_MS)
        self.rev.set_reveal_child(True)                 # tamaño final desde el primer fotograma
        self.rev.add(self.body)
        self.add(self.rev)

        self.connect("draw", self.on_draw)
        self.connect("configure-event", lambda w, e: (self.get_mapped() and
                     self.hueco((*self.get_position(), e.width, e.height))) or False)
        self.connect("map-event", lambda *_: self.hueco((*self.get_position(), *self.get_size())) or False)
        self.connect("unmap", lambda *_: self.hueco((0, 0, 0, 0)))   # residentes (agenda) solo se ocultan
        self.connect("key-press-event", self.on_key)
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("destroy", self.on_destroy)
        if not SERVER:
            GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, self.on_term)

    def add_screen_css(self, prov, prio):
        """CSS para toda la pantalla; en modo servidor se retira al cerrar."""
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov, prio)
        self.__dict__.setdefault("_provs", []).append(prov)

    def on_destroy(self, *a):
        if SERVER:
            for p in self.__dict__.get("_provs", []):
                Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), p)
            if OPEN.get(self.name) is self:
                OPEN.pop(self.name, None)
        else:
            Gtk.main_quit()

    # ---------- dibujo ----------
    def on_draw(self, widget, cr):
        return draw_glass(widget, cr, borde=BORDE_ORO)

    def place(self):
        d = Gdk.Display.get_default()
        mon = d.get_primary_monitor() or d.get_monitor(0)
        g = mon.get_geometry()
        x = min(max(g.x + MARGIN, self.cx - self.width // 2), g.x + g.width - self.width - MARGIN)
        self.move(x, g.y + TOP_GAP)
        return False

    # ---------- elementos seleccionables ----------
    def item(self, box, action, double=False, secundaria=None, arrastre=None):
        """Elemento pulsable. Tacto de boton de verdad: al apretar se marca "pulsado"
        (las filas pintadas lo animan) y la accion va al SOLTAR dentro; soltar fuera la
        cancela. double=True: el primer clic "arma" (cuenta atras visible si la fila sabe
        dibujarla) y el segundo dentro del tiempo de doble clic la ejecuta. La zona de clic
        va por encima de los hijos para que los widgets con ventana propia no se queden
        con el evento. Puntero de mano encima."""
        ev = Gtk.EventBox()
        ev.set_visible_window(False)
        ev.set_above_child(True)
        ev.add(box)
        ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                      | Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                      | Gdk.EventMask.BUTTON1_MOTION_MASK)
        arr = {"x0": None, "dx": 0.0, "movida": False}

        def mover(dx):
            box.dx = dx
            box.queue_draw()

        def motion(w, e):
            if arrastre is None or arr["x0"] is None:
                return False
            dx = e.x_root - arr["x0"]
            if abs(dx) > 6 and not arr["movida"]:
                arr["movida"] = True
                pulsado(False)
            if arr["movida"]:
                arr["dx"] = dx
                mover(dx)
            return True

        def soltar_arrastre():
            """Lejos: sale hacia su lado y se borra. Cerca: vuelve a su sitio."""
            lado = 1 if arr["dx"] > 0 else -1
            ancho = box.get_allocated_width()
            if abs(arr["dx"]) >= S(70):
                def volar():
                    arr["dx"] += lado * S(40)
                    mover(arr["dx"])
                    if abs(arr["dx"]) < ancho:
                        return True
                    arrastre(ev)
                    return False
            else:
                def volar():
                    arr["dx"] *= .6
                    if abs(arr["dx"]) < 1:
                        mover(0.0)
                        return False
                    mover(arr["dx"])
                    return True
            GLib.timeout_add(16, volar)
        i = len(self.items)
        self.items.append((box, action))
        ctx = box.get_style_context()

        def pulsado(v):
            (ctx.add_class if v else ctx.remove_class)("pulsado")
            box.queue_draw()

        def enter(w, e):
            self.set_sel(i)
            win = self.get_window()
            if win:
                win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), "pointer"))
            return False

        def leave(w, e):
            if e.detail != Gdk.NotifyType.INFERIOR:
                win = self.get_window()
                if win:
                    win.set_cursor(None)
            return False

        def press(w, e):
            if e.button == 3 and secundaria and e.type == Gdk.EventType.BUTTON_PRESS:
                self._pulsando3 = i
                return True
            if e.button != 1 or e.type != Gdk.EventType.BUTTON_PRESS:
                return True          # GTK manda ademas 2BUTTON/3BUTTON: se ignoran
            self._pulsando = i
            self.set_sel(i)
            pulsado(True)
            arr.update(x0=e.x_root, dx=0.0, movida=False)
            return True

        def release(w, e):
            if e.button == 3 and secundaria:   # clic derecho: accion secundaria (p. ej. borrar)
                a = w.get_allocation()
                if getattr(self, "_pulsando3", None) == i and 0 <= e.x < a.width and 0 <= e.y < a.height:
                    secundaria(ev)
                self._pulsando3 = None
                return True
            if e.button != 1:
                return True
            pulsado(False)
            arr["x0"] = None
            if arr["movida"]:
                arr["movida"] = False
                self._pulsando = None
                soltar_arrastre()
                return True
            if getattr(self, "_pulsando", None) != i:
                return True
            self._pulsando = None
            a = w.get_allocation()
            if not (0 <= e.x < a.width and 0 <= e.y < a.height):
                return True          # soltado fuera: cancelado
            if not double:
                self.activate(i)
                return True
            # doble clic medido a mano: GTK no siempre lo detecta recien abierta la ventana
            dct = Gtk.Settings.get_default().get_property("gtk-double-click-time") or 400
            dct = max(dct, 500)
            last_i, last_t = getattr(self, "_last_press", (-1, 0))
            if last_i == i and 0 <= e.time - last_t <= dct:
                self._last_press = (-1, 0)
                if hasattr(box, "desarmar"):
                    box.desarmar()
                self.activate(i)
            else:
                for b, _ in self.items:
                    if b is not box and hasattr(b, "desarmar"):
                        b.desarmar()
                self._last_press = (i, e.time)
                if hasattr(box, "armar"):
                    box.armar(dct)
            return True
        ev.connect("enter-notify-event", enter)
        ev.connect("leave-notify-event", leave)
        ev.connect("button-press-event", press)
        ev.connect("button-release-event", release)
        ev.connect("motion-notify-event", motion)
        return ev

    def destello(self, i, fn):
        """Teclado (Intro): la fila se ve pulsada un instante y luego actua."""
        if 0 <= i < len(self.items):
            box = self.items[i][0]
            ctx = box.get_style_context()
            ctx.add_class("pulsado")
            box.queue_draw()

            def fin():
                ctx.remove_class("pulsado")
                box.queue_draw()
                fn()
                return False
            GLib.timeout_add(90, fin)

    def set_sel(self, i):
        self.sel = i
        for j, (b, _) in enumerate(self.items):
            ctx = b.get_style_context()
            (ctx.add_class if j == i else ctx.remove_class)("sel")
            b.queue_draw()                  # filas pintadas a mano (dunemenu.Dibujo) leen "sel" al dibujar
        return False

    def move_sel(self, d):
        n = len(self.items)
        if n:
            self.set_sel((self.sel + d) % n if self.sel >= 0 else (0 if d > 0 else n - 1))

    def activate(self, i):
        if 0 <= i < len(self.items):
            self.items[i][1]()
        return True

    # ---------- teclado y foco ----------
    def on_key(self, w, e):
        k = e.keyval
        if k == Gdk.KEY_Escape:
            if self.esc_hook and self.esc_hook():
                return True
            self.close_menu()
            return True
        if isinstance(self.get_focus(), Gtk.Entry):
            return False
        if k in (Gdk.KEY_Down, Gdk.KEY_Right, Gdk.KEY_Tab):
            self.move_sel(1)
        elif k in (Gdk.KEY_Up, Gdk.KEY_Left, Gdk.KEY_ISO_Left_Tab):
            self.move_sel(-1)
        elif k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.destello(self.sel, lambda s=self.sel: self.activate(s))
        return True

    def on_focus_out(self, *a):
        if self.armed:
            self.close_menu()
        return False

    def arm(self):
        self.armed = True
        return False

    # ---------- ciclo de vida ----------
    def hueco(self, r):
        """Avisa a la isla de notificaciones de donde esta el desplegable (o de que se fue)."""
        if self.closing and r[2]:
            return
        try:
            from gi.repository import Gio
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call(
                "org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.dune.Isla", "Hueco",
                GLib.Variant("(siiii)", (self.name, *[int(v) for v in r])), None,
                Gio.DBusCallFlags.NO_AUTO_START, 500, None, None, None)
        except GLib.Error:
            pass

    def mark_closed(self):
        self.hueco((0, 0, 0, 0))
        LAST_CLOSED[self.name] = time.time()
        pastilla(self.name, False)
        try:
            open(self.closedf, "w").write(str(time.time()))
        except OSError:
            pass
        try:
            os.remove(self.pidf)
        except OSError:
            pass

    def on_term(self):
        self.mark_closed()
        Gtk.main_quit()
        return False

    def close_menu(self):
        if self.closing:
            return
        self.closing = True
        self.mark_closed()
        self.hide()
        GLib.idle_add(self.end)

    def end(self):
        if SERVER:
            self.destroy()
        else:
            Gtk.main_quit()
        return False

    def finish_with(self, fn):
        """Oculta el menú, ejecuta fn en segundo plano y sale al terminar."""
        if self.closing:
            return
        self.closing = True
        self.mark_closed()
        self.hide()

        def work():
            try:
                fn()
            finally:
                GLib.idle_add(self.end)
        threading.Thread(target=work).start()

    def reveal(self):
        self.rev.set_reveal_child(True)
        return False

    def go(self):
        pastilla(self.name)
        self.place()                                    # antes de mapear: aparece ya en su sitio
        self.show_all()
        if SERVER:
            # sin clic directo sobre la ventana: pedir el foco con la hora del servidor X
            from gi.repository import GdkX11
            win = self.get_window()
            self.present_with_time(GdkX11.x11_get_server_time(win) if win else 0)
            OPEN[self.name] = self
        else:
            self.present()
        GLib.idle_add(self.place)
        GLib.timeout_add(350 if SERVER else 600, self.arm)
        if SERVER:
            return
        Gtk.main()
        self.mark_closed()
