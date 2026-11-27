#!/usr/bin/env python3
"""Agenda desplegable: mes + notas por dia, con la estetica de los menus (menulib).

Notas en ~/.local/share/agenda/notas.json:
    {"2026-11-08": ["10:30 Dentista", {"t": "Comprar pan", "d": true}]}
    (texto = pendiente; {"t", "d": true} = hecha)

Teclado: flechas = mover dia (izq/der solo con el campo vacio), RePag/AvPag = mes,
Inicio = hoy, Intro = anadir nota, Ctrl+F = buscar, Esc = vaciar / salir de busqueda / cerrar.
Raton: clic = elegir dia, rueda sobre el mes = cambiar de mes, circulo = hecha,
doble clic en una nota = editarla, x = borrarla."""
import calendar, datetime, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *

ZOOM = 1.2                # tamano de toda la agenda (1.0 = original 1275x820)


def z(v):
    """Escala una medida en px por ZOOM."""
    return round(v * ZOOM)


def zcss(css):
    """Multiplica por ZOOM todos los 'Npx' del CSS (los de 1px se quedan)."""
    return re.sub(rb"(\d+(?:\.\d+)?)px",
                  lambda m: b"%dpx" % z(float(m.group(1))) if float(m.group(1)) > 1 else m.group(0), css)


W, H = z(1275), z(820)    # ~ triple de area que el buscador, +20%
TOP = 40                  # misma altura que el buscador (rofi y-offset)
SIDE = z(470)             # ancho del panel derecho
DATA = os.path.expanduser("~/.local/share/agenda/notas.json")

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
SEM = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
TIME_RE = re.compile(r"^\s*(\d{1,2})[:.](\d{2})\s+(.*)$")
ORANGE = "#faac49"

CSS_AG = b"""
scrolledwindow, viewport, scrolledwindow undershoot, scrolledwindow overshoot {
    background: none; background-color: transparent; border: none; }
entry.add, entry.search { background: none; background-color: transparent; border: none; box-shadow: none;
    color: #fcf2d9; caret-color: #faac49; font-family: "Overpass"; font-size: 16px;
    padding: 8px 2px; min-height: 0; border-radius: 0; }
entry.add:focus, entry.search:focus { background-color: transparent; box-shadow: none; }
entry.add selection, entry.search selection { background-color: #6b3410; color: #fefaf0; }
"""


# ---------- datos ----------
def norm(x):
    if isinstance(x, dict):
        return {"t": str(x.get("t", "")), "d": bool(x.get("d"))}
    return {"t": str(x), "d": False}


def load():
    try:
        with open(DATA) as f:
            d = json.load(f)
        return {k: [norm(x) for x in v] for k, v in d.items() if v}
    except (OSError, ValueError):
        return {}


def save(d):
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    out = {k: [n["t"] if not n["d"] else {"t": n["t"], "d": True} for n in v]
           for k, v in sorted(d.items()) if v}
    tmp = DATA + ".tmp"
    with open(tmp, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATA)


def split_time(t):
    m = TIME_RE.match(t)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return f"{int(m.group(1)):02d}:{m.group(2)}", m.group(3)
    return None, t.strip()


def fold(s):
    """minusculas y sin tildes, para buscar."""
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def esc(s):
    return GLib.markup_escape_text(s)


def hover(ev, target, cls="hov"):
    ev.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
    ctx = target.get_style_context()
    ev.connect("enter-notify-event", lambda *a: ctx.add_class(cls))
    ev.connect("leave-notify-event", lambda *a: ctx.remove_class(cls))


def clickable(child, on_click, on_double=None):
    ev = Gtk.EventBox()
    ev.set_visible_window(False)
    ev.set_above_child(True)
    ev.add(child)
    ev.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)

    def press(w, e):
        if e.button != 1:
            return False
        if e.type == Gdk.EventType._2BUTTON_PRESS:
            if on_double:
                on_double()
        elif e.type == Gdk.EventType.BUTTON_PRESS:
            on_click()
        return True
    ev.connect("button-press-event", press)
    return ev


# ---------- lienzos (estilo B · CARTEL, piezas de dunemenu) ----------
import dunemenu as DM
from dunemenu import (texto, rotulo, cifra, horizonte, redondo, icono, caja_dorada, vertical,
                      CREMA, ARENA, ARENA_SEC, NAR, NAR2, ORO)

INI = ["LUN", "MAR", "MIÉ", "JUE", "VIE", "SÁB", "DOM"]
LUPA = 0xe30c


def rot(cr, s, x, cy, size=10.5, color=ARENA_SEC, align="l", alpha=1.0, espacio=1.6):
    """rotulo en mayusculas; las tildes no lo desplazan (se centra como si no las hubiera)."""
    if any(c in "ÁÉÍÓÚ" for c in s):
        cy -= size * 0.2
    return rotulo(cr, s, x, cy, size, color, align, alpha, espacio)


def seleccion(cr, x, y, w, h):
    redondo(cr, x, y, w, h, 12)
    cr.set_source_rgba(*ARENA, .075)
    cr.fill()
    cr.rectangle(x, y + 14, 2, max(2, h - 28))
    cr.set_source_rgba(*NAR, .9)
    cr.fill()


class Lienzo(Gtk.DrawingArea):
    """Zona pintada a mano en unidades logicas (x ZOOM). fn(cr, w, h, lienzo).
    Con eventos: guarda la posicion del raton (self.raton) y llama a clic(x, y, doble)."""
    def __init__(self, fn, alto=None, ancho=None, clic=None, hover=False):
        super().__init__()
        self.fn, self.clic = fn, clic
        self.raton = None
        self.set_size_request(z(ancho) if ancho else -1, z(alto) if alto else -1)
        self.connect("draw", self._draw)
        self.connect("size-allocate", self._clip)
        if clic or hover:
            self.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
                            | Gdk.EventMask.BUTTON_PRESS_MASK)
            self.connect("motion-notify-event", self._mov)
            self.connect("leave-notify-event", self._fuera)
            self.connect("button-press-event", self._pulsa)

    def _clip(self, w, a):
        r = Gdk.Rectangle()
        r.x, r.y, r.width, r.height = a.x - z(30), a.y - z(30), a.width + z(60), a.height + z(60)
        self.set_clip(r)

    def _draw(self, w, cr):
        cr.scale(ZOOM, ZOOM)
        self.fn(cr, self.get_allocated_width() / ZOOM, self.get_allocated_height() / ZOOM, self)
        return False

    def _mov(self, w, e):
        p = (e.x / ZOOM, e.y / ZOOM)
        if p != self.raton:
            self.raton = p
            self.queue_draw()
        return False

    def _fuera(self, w, e):
        self.raton = None
        self.queue_draw()
        return False

    def _pulsa(self, w, e):
        if e.button != 1 or not self.clic:
            return False
        if e.type == Gdk.EventType._2BUTTON_PRESS:
            self.clic(e.x / ZOOM, e.y / ZOOM, True)
        elif e.type == Gdk.EventType.BUTTON_PRESS:
            self.clic(e.x / ZOOM, e.y / ZOOM, False)
        return True

    def encima(self, x0, x1, y0=None, y1=None):
        if not self.raton:
            return False
        x, y = self.raton
        return x0 <= x < x1 and (y0 is None or y0 <= y < y1)


# ---------- ventana ----------
class Agenda(DropMenu):
    CAB_MES = 34          # fila de los dias de la semana dentro del lienzo del mes

    def on_draw(self, widget, cr):
        # mismo cristal que los demas menus, con borde dorado 30 % (#faac49, igual que rofi)
        return draw_glass(widget, cr, borde=BORDE_ORO)

    def __init__(self):
        super().__init__("agenda", 100)
        self.width = W
        self.set_size_request(W, H)
        prov = Gtk.CssProvider()
        prov.load_from_data(zcss(CSS_AG))
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
        for mg in ("top", "bottom", "start", "end"):
            getattr(self.body, f"set_margin_{mg}")(z(22))

        self.data = load()
        self.today = datetime.date.today()
        self.sel = self.today
        self.view = (self.today.year, self.today.month)
        self.searching = False

        main = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=z(22))
        self.body.pack_start(main, True, True, 0)

        # ----- izquierda: mes -----
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=z(10))
        main.pack_start(left, True, True, 0)
        self.cab = Lienzo(self.pinta_cabecera, alto=40, clic=self.clic_cabecera, hover=True)
        left.pack_start(self.cab, False, False, 0)
        self.mes = Lienzo(self.pinta_mes, clic=self.clic_mes, hover=True)
        self.mes.set_vexpand(True)
        self.mes.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
        self.mes.connect("scroll-event", self.on_scroll)
        left.pack_start(self.mes, True, True, 0)

        main.pack_start(Lienzo(lambda cr, w, h, l: vertical(cr, 0, 0, h, .4), ancho=1), False, False, 0)

        # ----- derecha -----
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=z(10))
        right.set_size_request(SIDE, -1)
        right.set_hexpand(False)
        main.pack_start(right, False, False, 0)

        self.headstack = Gtk.Stack()
        self.headstack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.headstack.set_transition_duration(120)
        right.pack_start(self.headstack, False, False, 0)

        self.cabdia = Lienzo(self.pinta_dia, alto=104)
        self.headstack.add_named(self.cabdia, "day")

        sh = Gtk.Box(spacing=z(8))
        sh.set_valign(Gtk.Align.CENTER)
        sb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.sentry = Gtk.Entry()
        self.sentry.get_style_context().add_class("search")
        self.sentry.set_placeholder_text("Buscar en todas las notas…")
        self.sentry.connect("changed", lambda *a: self.draw_search())
        self.sentry.connect("activate", self.search_first)
        sb.pack_start(Lienzo(lambda cr, w, h, l: rot(cr, "BUSCAR", 2, h / 2, 10, espacio=2.4), alto=20), False, False, 0)
        sb.pack_start(self.sentry, False, False, 0)
        sb.pack_start(Lienzo(lambda cr, w, h, l: horizonte(cr, 0, w, 2, .55), alto=6), False, False, 0)
        sh.pack_start(sb, True, True, 0)
        cancelar = Lienzo(lambda cr, w, h, l: rot(cr, "CANCELAR", w / 2, h / 2, 10.5, CREMA if l.raton else NAR2,
                                                  align="c", espacio=2), alto=40, ancho=104,
                          clic=lambda x, y, d: self.stop_search())
        cancelar.set_valign(Gtk.Align.CENTER)
        sh.pack_start(cancelar, False, False, 0)
        self.headstack.add_named(sh, "search")

        right.pack_start(Lienzo(lambda cr, w, h, l: horizonte(cr, 0, w, 4, .45), alto=9), False, False, 0)

        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.notes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        sw.add(self.notes)
        right.pack_start(sw, True, True, 0)

        self.foot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.entry = Gtk.Entry()
        self.entry.get_style_context().add_class("add")
        self.entry.set_placeholder_text("")
        self.entry.connect("activate", self.add_note)
        self.foot.pack_start(Lienzo(lambda cr, w, h, l: rot(cr, "AÑADIR NOTA  ·  09:00 TEXTO", 2, h / 2, 9.5,
                                                            alpha=.7, espacio=2.2), alto=18), False, False, 0)
        self.foot.pack_start(self.entry, False, False, 0)
        self.foot.pack_start(Lienzo(lambda cr, w, h, l: horizonte(cr, 0, w, 2, .55), alto=8), False, False, 0)
        self.foot.pack_start(Lienzo(lambda cr, w, h, l: rot(
            cr, "INTRO AÑADE  ·  DOBLE CLIC EDITA  ·  FLECHAS CAMBIAN DE DÍA  ·  CTRL+F BUSCA",
            0, h / 2, 8, alpha=.45, espacio=1.3), alto=22), False, False, 0)
        right.pack_start(self.foot, False, False, 0)

        self.esc_hook = self.on_esc
        self.draw_month()
        self.draw_day()

    # ----- posicion: centrada, a la altura del buscador -----
    def place(self):
        d = Gdk.Display.get_default()
        mon = d.get_primary_monitor() or d.get_monitor(0)
        g = mon.get_geometry()
        self.move(g.x + (g.width - W) // 2, g.y + TOP)
        return False

    # ----- cabecera del mes -----
    def zonas_cabecera(self, w):
        return [(w - 140, w - 112, lambda: self.shift(-1)), (w - 112, w - 68, self.go_today),
                (w - 68, w - 40, lambda: self.shift(1)), (w - 34, w - 4, self.start_search)]

    def pinta_cabecera(self, cr, w, h, l):
        y, mo = self.view
        cy = h / 2
        wm = rot(cr, MESES[mo - 1].upper(), 2, cy, 17, ARENA, espacio=5)
        cifra(cr, str(y), wm + 18, cy - 7.5, 16.5, 300, brillo=False, color=ARENA_SEC)
        zs = self.zonas_cabecera(w)
        for k, (x0, x1, _) in enumerate(zs):
            on = l.encima(x0, x1)
            if on:
                redondo(cr, x0, cy - 15, x1 - x0, 30, 15)
                cr.set_source_rgba(*ARENA, .08)
                cr.fill()
            cx = (x0 + x1) / 2
            col = CREMA if on else NAR2
            if k == 0:
                texto(cr, "‹", cx, cy - 1, 22, 400, col, align="c")
            elif k == 1:
                rot(cr, "HOY", cx, cy, 11, col, align="c", espacio=2.4)
            elif k == 2:
                texto(cr, "›", cx, cy - 1, 22, 400, col, align="c")
            else:
                icono(cr, LUPA, cx, cy, 17, CREMA if on else ARENA_SEC)

    def clic_cabecera(self, x, y, doble):
        for x0, x1, fn in self.zonas_cabecera(self.cab.get_allocated_width() / ZOOM):
            if x0 <= x < x1:
                fn()
                return

    # ----- mes -----
    def semanas(self):
        y, mo = self.view
        weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(y, mo)
        while len(weeks) < 6:
            last = weeks[-1][-1]
            weeks.append([last + datetime.timedelta(days=k) for k in range(1, 8)])
        return weeks

    def celda(self, w, h, x, y):
        """(fila, columna) bajo (x, y) o None."""
        if y < self.CAB_MES:
            return None
        cw, rh = w / 7, (h - self.CAB_MES) / 6
        c, r = int(x // cw), int((y - self.CAB_MES) // rh)
        return (r, c) if 0 <= c < 7 and 0 <= r < 6 else None

    def pinta_mes(self, cr, w, h, l):
        y0 = self.CAB_MES
        cw, rh = w / 7, (h - y0) / 6
        _, mo = self.view
        for i, t in enumerate(INI):
            rot(cr, t, cw * i + 14, 12, 9.5, ARENA_SEC, alpha=.55 if i >= 5 else .9, espacio=2)
        horizonte(cr, 0, w, 28, .35)
        hov = self.celda(w, h, *l.raton) if l.raton else None
        for r, wk in enumerate(self.semanas()):
            y = y0 + r * rh
            if r:
                horizonte(cr, 0, w, y - 2, .16)
            for c, d in enumerate(wk):
                x = c * cw
                otro = d.month != mo
                if (r, c) == hov and d != self.sel:
                    redondo(cr, x + 3, y + 3, cw - 6, rh - 8, 12)
                    cr.set_source_rgba(*ARENA, .04)
                    cr.fill()
                if d == self.today:
                    caja_dorada(cr, x + 3, y + 3, cw - 6, rh - 8, x + 24, y + 24)
                if d == self.sel:
                    seleccion(cr, x + 3, y + 3, cw - 6, rh - 8)
                s = str(d.day)
                if d == self.today:
                    cifra(cr, s, x + 14, y + 15, 19, 700, color=ORO)
                    rot(cr, "HOY", x + cw - 12, y + 24, 8.5, ORO, align="r", espacio=1.8)
                elif otro:
                    cifra(cr, s, x + 14, y + 15, 17, 400, brillo=False, color=ARENA_SEC, alpha=.28)
                elif d == self.sel:
                    cifra(cr, s, x + 14, y + 15, 17, 600)
                else:
                    cifra(cr, s, x + 14, y + 15, 17, 500, brillo=False,
                          color=ARENA_SEC if c >= 5 else CREMA, alpha=.7 if c >= 5 else .92)
                if otro:
                    continue
                ns = self.ordered(self.data.get(d.isoformat(), []))
                yy = y + 54
                maxl = max(1, int((rh - 62) // 18))
                for _, n in ns[:maxl]:
                    t, body = split_time(n["t"])
                    a = .4 if n["d"] else .85
                    xx = x + 14
                    if t:
                        xx += rot(cr, t.lstrip("0") if t[0] == "0" and t[1] != ":" else t, xx, yy, 9,
                                  NAR2, alpha=.5 if n["d"] else 1, espacio=.4) + 5
                    else:
                        cr.arc(xx + 2.5, yy, 2.2, 0, 2 * math.pi)
                        cr.set_source_rgba(*ARENA, .7 * a)
                        cr.fill()
                        xx += 9
                    texto(cr, body, xx, yy, 10.5, 500, CREMA, alpha=a, ancho=x + cw - xx - 8)
                    yy += 18
                if len(ns) > maxl:
                    rot(cr, f"+{len(ns) - maxl} MÁS", x + 14, yy, 8.5, ARENA_SEC, espacio=1.4)

    def clic_mes(self, x, y, doble):
        w, h = self.mes.get_allocated_width() / ZOOM, self.mes.get_allocated_height() / ZOOM
        rc = self.celda(w, h, x, y)
        if rc:
            self.select(self.semanas()[rc[0]][rc[1]])
            if doble:
                self.entry.grab_focus()

    def draw_month(self):
        self.cab.queue_draw()
        self.mes.queue_draw()

    # ----- dia -----
    @staticmethod
    def ordered(notes):
        """[(indice, nota)]: con hora primero (por hora), luego las de todo el dia (orden de alta)."""
        idx = list(enumerate(notes))
        timed = sorted([(i, n) for i, n in idx if split_time(n["t"])[0]],
                       key=lambda p: split_time(p[1]["t"])[0])
        untimed = [(i, n) for i, n in idx if split_time(n["t"])[0] is None]
        return timed + untimed

    def clear_notes(self):
        for c in self.notes.get_children():
            self.notes.remove(c)

    def pinta_dia(self, cr, w, h, l):
        d = self.sel
        hoy = d == self.today
        wn = cifra(cr, str(d.day), 2, 12, 78, 300, color=ORO if hoy else None)
        xt = wn + 28
        rot(cr, SEM[d.weekday()].upper(), xt, 32, 19, ORO if hoy else ARENA, espacio=5)
        delta = (d - self.today).days
        rel = {0: "HOY", 1: "MAÑANA", -1: "AYER"}.get(delta)
        if rel is None:
            rel = f"DENTRO DE {delta} DÍAS" if delta > 0 else f"HACE {-delta} DÍAS"
        rot(cr, f"{MESES[d.month - 1].upper()} {d.year}  ·  {rel}", xt, 66, 10.5, ARENA_SEC, espacio=1.8)

    def draw_day(self):
        if self.searching:
            return self.draw_search()
        self.cabdia.queue_draw()
        self.clear_notes()
        d = self.sel
        notes = self.data.get(d.isoformat(), [])
        self.notes.pack_start(self.section("NOTAS"), False, False, 0)
        if notes:
            compact = len(notes) > 5
            for i, n in self.ordered(notes):
                self.notes.pack_start(self.card(i, n, compact), False, False, 0)
        else:
            self.notes.pack_start(Lienzo(lambda cr, w, h, l: (
                rot(cr, "SIN NOTAS ESTE DÍA", w / 2, 30, 11, align="c", alpha=.8, espacio=2.4),
                rot(cr, "ESCRIBE ABAJO PARA AÑADIR UNA", w / 2, 52, 8.5, align="c", alpha=.5, espacio=1.6)),
                alto=84), False, False, 0)
        prox = sorted(k for k in self.data if k > d.isoformat())[:5]
        if prox:
            s = self.section("PRÓXIMOS")
            s.set_margin_top(z(22))
            self.notes.pack_start(s, False, False, 0)
            for k in prox:
                self.notes.pack_start(self.proximo(datetime.date.fromisoformat(k)), False, False, 0)
        self.notes.show_all()

    def section(self, txt):
        return Lienzo(lambda cr, w, h, l: rot(cr, txt, 2, h / 2, 10, espacio=2.4), alto=26)

    def card(self, i, n, compact):
        """Nota: hora (naranja) o punto, texto, y al pasar el raton x (borrar) + circulo (hecha).
        Doble clic en el texto = editar."""
        t, body = split_time(n["t"])
        if not t:
            body = n["t"]
        rh = 44 if compact else 56

        def pinta(cr, w, h, l):
            cy = h / 2
            sel = l.raton is not None
            if sel:
                seleccion(cr, 0, 2, w, h - 4)
            if t:
                hh = t[1:] if t[0] == "0" else t
                cifra(cr, hh, 14, cy - 8, 17, 600, color=NAR2 if not n["d"] else ARENA_SEC,
                      brillo=not n["d"], alpha=1 if not n["d"] else .6)
            else:
                cr.arc(20, cy, 3, 0, 2 * math.pi)
                cr.set_source_rgba(*ARENA, .8 if not n["d"] else .35)
                cr.fill()
            tw = texto(cr, body, 80, cy, 16 if not compact else 14.5, 500, CREMA,
                       alpha=1 if not n["d"] else .42, ancho=w - 80 - 76)
            if n["d"]:
                cr.rectangle(80, cy + 1, min(tw, w - 156), 1.2)
                cr.set_source_rgba(*CREMA, .42)
                cr.fill()
            if sel:
                on = l.encima(w - 70, w - 40)
                texto(cr, "×", w - 55, cy - 1, 20, 400, (1, .36, .3) if on else ARENA_SEC, align="c")
            cx = w - 22
            on = l.encima(w - 36, w)
            if n["d"]:
                cr.arc(cx, cy, 9, 0, 2 * math.pi)
                cr.set_source_rgba(*NAR, .9)
                cr.fill()
                cr.move_to(cx - 4, cy); cr.line_to(cx - 1, cy + 3); cr.line_to(cx + 4.5, cy - 3.5)
                cr.set_source_rgb(*CREMA); cr.set_line_width(1.6); cr.stroke()
            else:
                cr.arc(cx, cy, 9, 0, 2 * math.pi)
                cr.set_source_rgba(*(NAR if on or sel else ARENA), .9 if on or sel else .28)
                cr.set_line_width(1.2)
                cr.stroke()
            horizonte(cr, 0, w, h - 1, .14)

        def clic(x, y, doble):
            w = lz.get_allocated_width() / ZOOM
            if x >= w - 36:
                if not doble:
                    self.toggle_done(i)
            elif w - 70 <= x < w - 40:
                if not doble:
                    self.delete(i)
            elif doble:
                self.edit(i)

        lz = Lienzo(pinta, alto=rh, clic=clic, hover=True)
        return lz

    def proximo(self, d):
        notes = self.ordered(self.data.get(d.isoformat(), []))
        pend = [n for _, n in notes if not n["d"]] or [n for _, n in notes]
        n = pend[0]
        t, body = split_time(n["t"])
        if not t:
            body = n["t"]
        mas = len(notes) - 1

        def pinta(cr, w, h, l):
            cy = h / 2
            if l.raton:
                seleccion(cr, 0, 2, w, h - 4)
            cifra(cr, str(d.day), 40, cy - 10, 21, 300, align="r", brillo=False, color=CREMA, alpha=.95)
            rot(cr, MESES[d.month - 1][:3].upper(), 50, cy - 6, 8.5, ARENA, espacio=1.4)
            rot(cr, INI[d.weekday()], 50, cy + 7, 8, ARENA_SEC, alpha=.6, espacio=1.4)
            xx = 96
            if t:
                xx += rot(cr, t[1:] if t[0] == "0" else t, xx, cy, 10, NAR2, espacio=.6) + 9
            fin = w - (40 if mas else 8)
            texto(cr, body, xx, cy, 13.5, 500, ARENA, alpha=.45 if n["d"] else 1, ancho=fin - xx)
            if mas:
                rot(cr, f"+{mas}", w - 8, cy, 9, ARENA_SEC, align="r")

        return Lienzo(pinta, alto=44, clic=lambda x, y, dbl: self.select(d), hover=True)

    # ----- busqueda -----
    def start_search(self):
        self.searching = True
        self.headstack.set_visible_child_name("search")
        self.foot.hide()
        self.sentry.set_text("")
        self.draw_search()
        self.sentry.grab_focus()

    def stop_search(self):
        self.searching = False
        self.headstack.set_visible_child_name("day")
        self.foot.show_all()
        self.draw_day()
        self.entry.grab_focus()

    def results(self):
        q = fold(self.sentry.get_text().strip())
        if not q:
            return []
        out = []
        for k in sorted(self.data):
            for n in self.data[k]:
                if q in fold(n["t"]):
                    out.append((datetime.date.fromisoformat(k), n))
        fut = [r for r in out if r[0] >= self.today]
        past = sorted([r for r in out if r[0] < self.today], key=lambda r: r[0], reverse=True)
        return fut + past

    def draw_search(self):
        self.clear_notes()
        q = self.sentry.get_text().strip()
        res = self.results()
        if not q or not res:
            msg = "ESCRIBE PARA BUSCAR" if not q else "SIN RESULTADOS"
            self.notes.pack_start(Lienzo(lambda cr, w, h, l: rot(cr, msg, w / 2, 40, 11, align="c", alpha=.8,
                                                                 espacio=2.4), alto=84), False, False, 0)
            self.notes.show_all()
            return
        self.notes.pack_start(self.section(f"{len(res)} RESULTADO{'S' if len(res) != 1 else ''}"), False, False, 0)
        for d, n in res[:60]:
            self.notes.pack_start(self.resultado(d, n), False, False, 0)
        self.notes.show_all()

    def resultado(self, d, n):
        when = f"{SEM[d.weekday()][:3]} {d.day} {MESES[d.month - 1][:3]} {d.year}".upper()
        if d == self.today:
            when += "  ·  HOY"

        def pinta(cr, w, h, l):
            if l.raton:
                seleccion(cr, 0, 2, w, h - 4)
            rot(cr, when, 14, 18, 9.5, ORO if d == self.today else NAR2, espacio=1.6)
            texto(cr, n["t"], 14, 38, 14.5, 500, CREMA, alpha=.42 if n["d"] else 1, ancho=w - 28)
            horizonte(cr, 0, w, h - 1, .14)
        return Lienzo(pinta, alto=56, clic=lambda x, y, dbl: self.jump(d), hover=True)

    def search_first(self, *a):
        res = self.results()
        if res:
            self.jump(res[0][0])

    def jump(self, d):
        self.searching = False
        self.headstack.set_visible_child_name("day")
        self.foot.show_all()
        self.select(d)

    # ----- acciones -----
    def select(self, d):
        self.sel = d
        self.view = (d.year, d.month)
        self.draw_month()
        self.draw_day()
        if not self.searching:
            self.entry.grab_focus()

    def shift(self, k):
        y, mo = self.view
        mm = mo - 1 + k
        y, mo = y + mm // 12, mm % 12 + 1
        self.view = (y, mo)
        last = calendar.monthrange(y, mo)[1]
        self.sel = datetime.date(y, mo, min(self.sel.day, last))
        self.draw_month()
        self.draw_day()

    def go_today(self):
        if self.searching:
            self.jump(self.today)
        else:
            self.select(self.today)

    def changed(self):
        save(self.data)
        self.draw_month()
        self.draw_day()

    def add_note(self, *a):
        txt = self.entry.get_text().strip()
        if not txt:
            return
        self.data.setdefault(self.sel.isoformat(), []).append({"t": txt, "d": False})
        self.entry.set_text("")
        self.changed()

    def toggle_done(self, i):
        lst = self.data.get(self.sel.isoformat(), [])
        if 0 <= i < len(lst):
            lst[i]["d"] = not lst[i]["d"]
            self.changed()

    def delete(self, i):
        k = self.sel.isoformat()
        lst = self.data.get(k, [])
        if 0 <= i < len(lst):
            lst.pop(i)
            if not lst:
                self.data.pop(k, None)
            self.changed()

    def edit(self, i):
        k = self.sel.isoformat()
        lst = self.data.get(k, [])
        if 0 <= i < len(lst):
            n = lst.pop(i)
            if not lst:
                self.data.pop(k, None)
            self.entry.set_text(n["t"])
            self.entry.grab_focus()
            self.entry.set_position(-1)
            self.changed()

    def on_esc(self):
        if self.searching:
            self.stop_search()
            return True
        if self.entry.get_text():
            self.entry.set_text("")
            return True
        return False

    def on_scroll(self, w, e):
        ok, dx, dy = e.get_scroll_deltas()
        if ok and dy:
            self.shift(1 if dy > 0 else -1)
        elif e.direction == Gdk.ScrollDirection.UP:
            self.shift(-1)
        elif e.direction == Gdk.ScrollDirection.DOWN:
            self.shift(1)
        return True

    def on_key(self, w, e):
        k = e.keyval
        ctrl = e.state & Gdk.ModifierType.CONTROL_MASK
        if k == Gdk.KEY_Escape:
            if not self.on_esc():
                self.close_menu()
            return True
        if ctrl and k in (Gdk.KEY_f, Gdk.KEY_F):
            self.start_search()
            return True
        if self.searching:
            return False
        empty = not self.entry.get_text()
        step = {Gdk.KEY_Up: -7, Gdk.KEY_Down: 7}
        if empty:
            step.update({Gdk.KEY_Left: -1, Gdk.KEY_Right: 1})
        if k in step:
            self.select(self.sel + datetime.timedelta(days=step[k]))
            return True
        if k == Gdk.KEY_Page_Up:
            self.shift(-1); return True
        if k == Gdk.KEY_Page_Down:
            self.shift(1); return True
        if k == Gdk.KEY_Home and empty:
            self.go_today(); return True
        return False


# ---------- modo residente ----------
# La agenda se queda cargada y oculta; calendar.sh le manda SIGUSR1 para
# mostrarla/ocultarla al instante (sin arrancar Python ni GTK cada vez).
import signal, time
from gi.repository import GdkX11

PIDF = "/tmp/agenda-daemon.pid"


class Resident(Agenda):
    def __init__(self):
        super().__init__()
        self.rev.set_transition_type(Gtk.RevealerTransitionType.NONE)   # sin estirar la ventana: anima picom
        self.rev.set_transition_duration(0)
        self.shown = False
        self.closed_at = 0.0
        self.connect("delete-event", lambda *a: self.close_menu() or True)
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR1, self.toggle)

    def toggle(self):
        if self.shown:
            self.close_menu()
        elif time.time() - self.closed_at > 0.4:   # el clic en la barra que la cerró
            self.open()
        return True

    def open(self):
        self.data = load()
        self.today = datetime.date.today()
        self.sel = self.today
        self.view = (self.today.year, self.today.month)
        self.entry.set_text("")
        self.searching = False
        self.headstack.set_visible_child_name("day")
        self.draw_month()
        self.draw_day()
        self.closing, self.armed, self.shown = False, False, True
        pastilla("agenda")
        self.rev.set_reveal_child(True)
        self.place()
        self.show_all()
        win = self.get_window()
        self.present_with_time(GdkX11.x11_get_server_time(win) if win else 0)
        GLib.idle_add(self.place)
        GLib.timeout_add(350, self.arm)
        self.entry.grab_focus()

    def close_menu(self):
        if not self.shown:
            return
        self.shown, self.armed = False, False
        self.closed_at = time.time()
        pastilla("agenda", False)
        self.hide()


def daemon_alive():
    try:
        pid = int(open(PIDF).read())
        with open(f"/proc/{pid}/cmdline") as f:
            return pid if "agenda.py" in f.read() else None
    except (OSError, ValueError):
        return None


if __name__ == "__main__":
    pid = daemon_alive()
    if pid:                                   # ya cargada: solo mostrar/ocultar
        os.kill(pid, signal.SIGUSR1)
        sys.exit(0)
    open(PIDF, "w").write(str(os.getpid()))
    a = Resident()
    a.realize()
    if "--hidden" not in sys.argv:
        GLib.idle_add(a.open)
    try:
        Gtk.main()
    finally:
        if daemon_alive() == os.getpid():
            os.remove(PIDF)
