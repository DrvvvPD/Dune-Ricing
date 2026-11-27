#!/usr/bin/env python3
import gi, json, os, re, subprocess, sys, time
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import S, scale_css, draw_glass, BORDE_ORO
import menulib
SERVER = menulib.SERVER   # True si lo ejecuta menud.py (proceso residente)

PID = "/tmp/vol-mixer.pid"
CLOSED = "/tmp/vol-mixer.closed"
GLASS = 0.45   # (sin uso: el fondo lo dibuja menulib.draw_glass)
WIDTH = S(391)
RIGHT_GAP = 300   # distancia del borde derecho de la pantalla
TOP_GAP = 32      # distancia al borde superior (bajo la barra)

if not SERVER:   # en modo servidor el abrir/cerrar lo decide menud.py
    # Si ya está abierto, ciérralo (segundo clic en el icono)
    try:
        pid = int(open(PID).read().strip())
        if "vol-mixer" in open(f"/proc/{pid}/cmdline").read():
            os.kill(pid, 15)
            sys.exit(0)
    except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
        pass
    # Evita reabrirlo si se acaba de cerrar al hacer clic en la barra
    try:
        if time.time() - os.path.getmtime(CLOSED) < 0.4:
            sys.exit(0)
    except OSError:
        pass
    open(PID, "w").write(str(os.getpid()))

CSS = b"""
window, window.background, decoration { background: none; background-color: transparent; box-shadow: none; border: none; }
label { color: #f5f5f7; font-family: "Overpass", "JetBrainsMono Nerd Font"; font-size: 16px; }
.pct { color: #98989d; }
.title { color: #98989d; font-size: 12px; }
.glyph { color: #faac49; font-family: "JetBrainsMono Nerd Font"; font-size: 17px; min-width: 24px; }
button.mute { background: none; border: none; box-shadow: none; color: #faac49;
              padding: 3px 9px; min-height: 0; min-width: 0; border-radius: 8px; }
button.mute label { color: #faac49; font-family: "JetBrainsMono Nerd Font"; font-size: 17px; }
button.mute:hover { background-color: rgba(255,255,255,0.10); }
.muted label, .muted button.mute label { color: #636366; }
scale trough { background-color: rgba(255,255,255,0.18); min-height: 7px; border-radius: 4px; border: none; }
scale trough highlight { background-color: #faac49; border-radius: 4px; border: none; }
.muted scale trough highlight { background-color: #636366; }
scale trough slider { background-color: #ffffff; min-width: 16px; min-height: 16px;
                      border-radius: 8px; margin: -5px; border: none; box-shadow: none; }
separator { background-color: rgba(255,255,255,0.10); min-height: 1px; }
"""

def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout

def run(*a):
    subprocess.Popen(a, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def get_apps():
    try:
        return json.loads(sh("pactl", "-f", "json", "list", "sink-inputs") or "[]")
    except ValueError:
        return []

def pct(o):
    vals = []
    for ch in o.get("volume", {}).values():
        try:
            vals.append(int(str(ch.get("value_percent", "0%")).strip("%")))
        except ValueError:
            pass
    return max(vals) if vals else 0

def get_master():
    m = re.search(r"(\d+)%", sh("pactl", "get-sink-volume", "@DEFAULT_SINK@"))
    mute = "yes" in sh("pactl", "get-sink-mute", "@DEFAULT_SINK@")
    return (int(m.group(1)) if m else 0), mute

def app_info(o):
    p = o.get("properties", {})
    name = p.get("application.name") or p.get("media.name") or "App"
    icon = p.get("application.icon_name") or p.get("application.process.binary") or name.lower()
    return name, icon


import dunemenu as DM
import datos


def salida():
    """ALTAVOCES / AURICULARES segun el puerto activo de la salida por defecto."""
    try:
        dflt = sh("pactl", "get-default-sink").strip()
        for k in json.loads(sh("pactl", "-f", "json", "list", "sinks") or "[]"):
            if k.get("name") == dflt:
                port = (k.get("active_port") or "").lower()
                if "headphone" in port or "headset" in port:
                    return "AURICULARES"
                if "hdmi" in port:
                    return "HDMI"
    except ValueError:
        pass
    return "ALTAVOCES"


class Row:
    """Volumen general (master: numero Dune grande + regla) o de una aplicacion
    (icono, nombre, numero Dune pequeño + deslizador fino). Clic en el altavoz /
    en el icono de la app = silenciar."""
    def __init__(self, mixer, title, icon, vol, mute, idx=None):
        self.mixer, self.idx, self.title = mixer, idx, title
        self.vol, self.mute = vol, mute
        self.touched = 0
        self.master = idx is None
        self.pix = None
        if not self.master:
            theme = Gtk.IconTheme.get_default()
            try:
                if icon and theme.has_icon(icon):
                    self.pix = theme.load_icon(icon, S(20), Gtk.IconLookupFlags.FORCE_SIZE)
            except GLib.Error:
                pass
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.dest = mixer.dest if self.master else ""
        # pildora iOS (como el brillo): icono, nombre y numero dentro; clic en el icono = silenciar
        if self.master:
            self.scale = DM.Deslizador(vol, self.on_change, "pildora", alto=34,
                                       icono=lambda: DM.IC["spkx" if self.mute else "spk"],
                                       nombre=lambda: "Silencio" if self.mute else self.dest.capitalize(),
                                       on_icono=self.on_mute)
        else:
            self.scale = DM.Deslizador(vol, self.on_change, "pildora", alto=28,
                                       icono=self.pix if self.pix is not None else DM.IC["music"],
                                       nombre=title, on_icono=self.on_mute)
        self.top = self.scale
        self.box.pack_start(self.scale, False, False, 0)
        self.update(vol, mute, force=True)

    # ---- dibujo ----
    def pinta_master(self, cr, w, h, d):
        x = DM.PAD
        if self.mute:
            DM.numero(cr, str(self.vol), x, 6, 40, alpha=.35, brillo=False)
            ws = DM.ancho_num(str(self.vol), 40)
            DM.rotulo(cr, "SILENCIO", x + ws + 9, 38, color=DM.ARENA_SEC)
        else:
            ws = DM.numero(cr, str(self.vol), x, 6, 40)
            DM.rotulo(cr, "%  " + self.dest, x + ws + 8, 38)
        DM.icono(cr, DM.IC["spkx" if self.mute else "spk"], w - DM.PAD - 10, 30, 20,
                 DM.ARENA_SEC if self.mute else DM.NAR2)

    def pinta_app(self, cr, w, h, d):
        cy = h / 2
        if self.pix is not None:
            cr.save()
            cr.translate(DM.PAD + 1, cy - 10)
            cr.scale(1 / DM.SCALE, 1 / DM.SCALE)
            Gdk.cairo_set_source_pixbuf(cr, self.pix, 0, 0)
            cr.paint_with_alpha(.4 if self.mute else 1)
            cr.restore()
        else:
            DM.icono(cr, DM.IC["music"], DM.PAD + 10, cy, 15, DM.ARENA, alpha=.4 if self.mute else .9)
        DM.texto(cr, self.title, DM.PAD + 32, cy, 13, 500, DM.CREMA, alpha=.5 if self.mute else 1, ancho=w - 110)
        if self.mute:
            DM.rotulo(cr, "SILENCIO", w - DM.PAD, cy, 9.5, align="r")
        else:
            DM.numero(cr, str(self.vol), w - DM.PAD, cy - 6.5, 13, align="r", brillo=False)

    # ---- eventos ----
    def on_click(self, w, e):
        if e.button != 1:
            return True
        ancho = w.get_allocated_width() / DM.SCALE
        x = e.x / DM.SCALE
        if (self.master and x > ancho - 50) or (not self.master and x < DM.PAD + 26):
            self.on_mute()
        return True

    def update(self, vol, mute, force=False):
        if force or (not self.scale.arrastrando and time.monotonic() - self.touched > 1.2):
            self.vol = vol
            self.scale.set_value(vol)
        if mute != self.mute or force:
            self.mute = mute
            self.scale.apagado = mute
            self.scale.queue_draw()
        self.top.queue_draw()

    def on_change(self, v):
        self.touched = time.monotonic()
        self.vol = v
        self.top.queue_draw()
        self.mixer.queue(self, v)

    def on_mute(self, *a):
        if self.idx is None:
            run("pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle")
        else:
            run("pactl", "set-sink-input-mute", str(self.idx), "toggle")
        GLib.timeout_add(150, lambda: self.mixer.refresh() and False)


class Mixer(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        _scr, _px, _py = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
        self.cx = _px
        GLib.set_prgname("volmix")
        self.set_wmclass("volmix", "volmix")
        self.set_title("volmix")
        self.set_decorated(False)
        vis = Gdk.Screen.get_default().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_keep_above(True)
        self.stick()
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_size_request(WIDTH, -1)

        prov = Gtk.CssProvider()
        prov.load_from_data(scale_css(CSS))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        self.prov = prov
        self.name = "vol-mixer"
        self.closing = False

        self.pending, self.scheduled = {}, False
        self.rows = {}

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=S(8))
        root.set_margin_top(S(14)); root.set_margin_bottom(S(16))
        root.set_margin_start(S(14)); root.set_margin_end(S(14))
        self.add(root)

        estado = datos.CACHE.get("vol") or datos.vol()    # precargado por menud: sin esperar a pactl
        vol, mute, self.dest = estado["vol"], estado["mute"], estado["dest"]
        self.pidiendo = False
        root.pack_start(DM.cabecera("VOLUMEN"), False, False, 0)
        self.master = Row(self, "Volumen general", "master", vol, mute)
        root.pack_start(self.master.box, False, False, 0)
        root.pack_start(DM.separador(), False, False, 0)
        root.pack_start(DM.Dibujo(14, lambda cr, w, h, d: DM.rotulo(cr, "APLICACIONES", DM.PAD, h / 2, 9.5, espacio=2.2)),
                        False, False, 0)

        self.apps_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=S(10))
        root.pack_start(self.apps_box, False, False, 0)
        self.empty = DM.Dibujo(30, lambda cr, w, h, d: DM.rotulo(cr, "NINGUNA APLICACIÓN SUENA AHORA", w / 2, h / 2,
                                                                 10, align="c", alpha=.8, espacio=1.8))
        self.empty.set_no_show_all(True)
        root.pack_start(self.empty, False, False, 0)

        self.aplicar(estado)
        self.refresh()
        GLib.timeout_add(1000, self.refresh)

        self.armed = False
        GLib.timeout_add(600, self.arm)
        self.connect("focus-out-event", self.on_focus_out)
        self.connect("key-press-event", self.on_key)
        self.connect("destroy", lambda *a: None if SERVER else Gtk.main_quit())
        self.set_app_paintable(True)
        self.connect("draw", self.on_draw)

        self.place()
        menulib.pastilla("vol-mixer")
        self.show_all()
        self.empty.set_visible(not self.rows)
        self.place()
        GLib.idle_add(self.place)
        if SERVER:
            from gi.repository import GdkX11
            win = self.get_window()
            self.present_with_time(GdkX11.x11_get_server_time(win) if win else 0)
        else:
            self.present()

    def on_draw(self, widget, cr):
        return draw_glass(widget, cr, borde=BORDE_ORO)

    def place(self):
        d = Gdk.Display.get_default()
        mon = d.get_primary_monitor() or d.get_monitor(0)
        g = mon.get_geometry()
        self.move(min(max(g.x + 10, self.cx - WIDTH // 2), g.x + g.width - WIDTH - 10), g.y + TOP_GAP)
        return False

    def arm(self):
        self.armed = True
        return False

    def on_focus_out(self, *a):
        if self.armed:
            self.close_mixer()
        return False

    def on_key(self, w, e):
        if e.keyval == Gdk.KEY_Escape:
            self.close_mixer()

    def close_mixer(self):
        if self.closing:
            return
        self.closing = True
        menulib.pastilla("vol-mixer", False)
        try:
            open(CLOSED, "w").write(str(time.time()))
        except OSError:
            pass
        if SERVER:
            menulib.LAST_CLOSED[self.name] = time.time()
            if menulib.OPEN.get(self.name) is self:
                menulib.OPEN.pop(self.name, None)
            Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), self.prov)
            self.destroy()
        else:
            Gtk.main_quit()

    # nombre comun con DropMenu para que menud.py pueda cerrarlo
    def close_menu(self):
        self.close_mixer()

    def queue(self, row, v):
        self.pending[id(row)] = (row, v)
        if not self.scheduled:
            self.scheduled = True
            GLib.timeout_add(50, self.flush)

    def flush(self):
        for row, v in self.pending.values():
            if row.idx is None:
                run("pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{v}%")
            else:
                run("pactl", "set-sink-input-volume", str(row.idx), f"{v}%")
        self.pending.clear()
        self.scheduled = False
        return False

    def refresh(self):
        """Sondeo cada segundo: pactl en un hilo, la interfaz no se para nunca."""
        if self.closing:
            return False
        if not self.pidiendo:
            self.pidiendo = True
            datos.refrescar(datos.vol, self.aplicar)
        return True

    def aplicar(self, r):
        self.pidiendo = False
        if self.closing:
            return False
        self.master.update(r["vol"], r["mute"])
        if r["dest"] != self.master.dest:
            self.master.dest = r["dest"]
            self.master.top.queue_draw()
        apps = r["apps"]
        ids = [a[0] for a in apps]
        if ids != list(self.rows.keys()):
            for row in self.rows.values():
                self.apps_box.remove(row.box)
            self.rows = {}
            for idx, name, icon, v, mute in apps:
                row = Row(self, name, icon, v, mute, idx)
                self.rows[idx] = row
                self.apps_box.pack_start(row.box, False, False, 0)
            self.apps_box.show_all()
            self.empty.set_visible(not apps)
            self.resize(WIDTH, 1)
        else:
            for idx, name, icon, v, mute in apps:
                self.rows[idx].update(v, mute)
        return False


mixer = Mixer()
if SERVER:
    menulib.OPEN["vol-mixer"] = mixer
else:
    Gtk.main()
    try:
        os.remove(PID)
    except OSError:
        pass
