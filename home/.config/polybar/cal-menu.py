#!/usr/bin/env python3
"""Calendario desplegable con el mismo estilo que el resto de menus (menulib)."""
import calendar, datetime, os, sys
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DIAS = ["L", "M", "X", "J", "V", "S", "D"]
SEM = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

CAL_CSS = b"""
.dow { color: #98989d; font-size: 12px; font-weight: 600; }
.day { font-size: 14px; min-width: 34px; min-height: 34px; border-radius: 17px; }
.day.dim { color: #545458; }
.day.wkend { color: #c7c7cc; }
.day.today { background-color: #ff6a00; color: #ffffff; font-weight: 700; }
.nav { color: #ff6a00; font-family: "JetBrainsMono Nerd Font"; font-size: 15px;
       min-width: 30px; min-height: 30px; border-radius: 15px; }
box.navbox.sel .nav { background-color: rgba(255,255,255,0.10); }
.today-btn { color: #ff6a00; font-size: 12px; font-weight: 600; padding: 4px 10px; border-radius: 10px; }
box.navbox.sel .today-btn { background-color: rgba(255,255,255,0.10); }
"""

single_instance("cal-menu")
m = DropMenu("cal-menu", 330)
prov = Gtk.CssProvider()
prov.load_from_data(scale_css(CAL_CSS))
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), prov,
                                         Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)

hoy = datetime.date.today()
state = {"y": hoy.year, "m": hoy.month}

# ---------- cabecera ----------
head = hbox(6)
col = vbox(1)
title = label("", "title", xalign=0)
col.pack_start(title, False, False, 0)
col.pack_start(label(f"Hoy, {SEM[hoy.weekday()]} {hoy.day} de {MESES[hoy.month - 1]}",
                     "sub", xalign=0), False, False, 0)
head.pack_start(col, True, True, 0)


def nav_item(widget, action):
    b = hbox(0)
    b.get_style_context().add_class("navbox")
    widget.set_valign(Gtk.Align.CENTER)
    b.pack_start(widget, False, False, 0)
    ev = m.item(b, action)
    ev.set_valign(Gtk.Align.CENTER)
    return ev


def shift(d):
    mm = state["m"] - 1 + d
    state["y"] += mm // 12
    state["m"] = mm % 12 + 1
    draw()


def go_today():
    state["y"], state["m"] = hoy.year, hoy.month
    draw()


btn_today = label("Hoy", "today-btn")
head.pack_start(nav_item(label("", "nav"), lambda: shift(-1)), False, False, 0)
head.pack_start(nav_item(btn_today, go_today), False, False, 0)
head.pack_start(nav_item(label("", "nav"), lambda: shift(1)), False, False, 0)
m.body.pack_start(head, False, False, 0)
m.body.pack_start(Gtk.Separator(), False, False, S(2))

# ---------- rejilla ----------
grid = Gtk.Grid()
grid.set_column_homogeneous(True)
grid.set_row_spacing(S(2))
m.body.pack_start(grid, False, False, 0)


def draw():
    for c in grid.get_children():
        grid.remove(c)
    y, mo = state["y"], state["m"]
    title.set_text(f"{MESES[mo - 1].capitalize()} {y}")
    for i, d in enumerate(DIAS):
        grid.attach(label(d, "dow"), i, 0, 1, 1)
    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(y, mo)
    while len(weeks) < 6:                      # alto fijo: siempre 6 semanas
        last = weeks[-1][-1]
        weeks.append([last + datetime.timedelta(days=k) for k in range(1, 8)])
    for r, week in enumerate(weeks, start=1):
        for c, day in enumerate(week):
            l = label(str(day.day), "day")
            l.set_halign(Gtk.Align.CENTER)
            ctx = l.get_style_context()
            if day.month != mo:
                ctx.add_class("dim")
            elif day == hoy:
                ctx.add_class("today")
            elif c >= 5:
                ctx.add_class("wkend")
            grid.attach(l, c, r, 1, 1)
    btn_today.set_opacity(0.0 if (y, mo) == (hoy.year, hoy.month) else 1.0)
    grid.show_all()


draw()

# rueda del ratón: cambiar de mes
m.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)


def on_scroll(w, e):
    ok, dx, dy = e.get_scroll_deltas()
    if ok and dy:
        shift(1 if dy > 0 else -1)
    elif e.direction in (Gdk.ScrollDirection.UP, Gdk.ScrollDirection.DOWN):
        shift(-1 if e.direction == Gdk.ScrollDirection.UP else 1)
    return True


m.connect("scroll-event", on_scroll)
m.go()
