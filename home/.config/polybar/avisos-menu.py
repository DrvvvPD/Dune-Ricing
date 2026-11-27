#!/usr/bin/env python3
"""Historial de avisos (campana de la barra): cada aviso es una mini isla, como cuando llego.
Lo guarda la isla (escritorio/isla.py) y se le pide por D-Bus (interfaz org.dune.Isla).
Clic en un aviso = abrirlo (archivo descargado o la aplicacion) y quitarlo de la lista."""
import os, sys, json, math, time, subprocess
import cairo
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *

single_instance("avisos-menu")
m = DropMenu("avisos-menu", 390)

import dunemenu as DM
from gi.repository import Gio, GdkPixbuf

ORO = (0.980, 0.675, 0.286)
VISIBLES = 6
BUS = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def isla(metodo, args=None, tipo=None):
    try:
        r = BUS.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.dune.Isla",
                          metodo, args, GLib.VariantType(tipo) if tipo else None,
                          Gio.DBusCallFlags.NONE, 1500, None)
        return r.unpack() if r is not None else None
    except GLib.Error:
        return None


r = isla("Bajando", None, "(s)")
bajando = json.loads(r[0]) if r else []
r = isla("Historial", None, "(s)")
hist = json.loads(r[0]) if r else []
dnd = bool((isla("Dnd", None, "(b)") or (False,))[0])
isla("Visto")                                   # al abrir, todo pasa a visto (se apaga el punto de la campana)


def hace(t0):
    s = time.time() - t0
    if s < 60:
        return "AHORA"
    if s < 3600:
        return f"{int(s // 60)} MIN"
    if s < 86400 and time.localtime(t0).tm_yday == time.localtime().tm_yday:
        return f"{int(s // 3600)} H"
    if s < 2 * 86400:
        return "AYER"
    return time.strftime("%d/%m", time.localtime(t0))


_PIX = {}


def icono(ruta, px):
    if not ruta:
        return None
    if ruta not in _PIX:
        try:
            _PIX[ruta] = GdkPixbuf.Pixbuf.new_from_file_at_scale(ruta, px, px, True)
        except GLib.Error:
            _PIX[ruta] = None
    return _PIX[ruta]


# ---- cabecera: AVISOS ......... NO MOLESTAR [interruptor]
def on_dnd(on):
    isla("PonerDnd", GLib.Variant("(b)", (bool(on),)))

cab = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
cab.pack_start(DM.Dibujo(30, lambda cr, w, h, d: DM.rotulo(cr, "AVISOS", 2, h / 2, 13, DM.ARENA, espacio=3)), True, True, 0)
cab.pack_start(DM.Dibujo(30, lambda cr, w, h, d: DM.rotulo(cr, "NO MOLESTAR", w, h / 2, 9, DM.ARENA_SEC, "r", espacio=1.8),
                         ancho=110), False, False, 0)
cab.pack_start(DM.Interruptor(dnd, on_dnd), False, False, 0)
m.body.pack_start(cab, False, False, 0)


def tarjeta(h):
    """Mini isla: cristal mas oscuro con filo dorado (mas vivo si no se habia visto)."""
    def f(cr, w, hh, d):
        a, p = d.a(), d.p()
        DM.redondo(cr, 0, 2, w, hh - 4, 22)
        cr.set_source_rgba(0, 0, 0, .35 + .05 * p)
        cr.fill()
        if a > 0.01:
            DM.redondo(cr, 0, 2, w, hh - 4, 22)
            cr.set_source_rgba(1, 1, 1, .06 * a)
            cr.fill()
        DM.redondo(cr, .5, 2.5, w - 1, hh - 5, 21.5)
        cr.set_source_rgba(*ORO, (.22 if h.get("nuevo") else .10) + .15 * a)
        cr.set_line_width(1)
        cr.stroke()
        if h.get("nuevo"):
            cr.arc(10, 18, 2.6, 0, 2 * math.pi)
            cr.set_source_rgba(*ORO, 1)
            cr.fill()
        pb = icono(h.get("icono"), S(30))
        if pb is not None:
            cr.save()
            DM.redondo(cr, 16, 14, 30, 30, 7)
            cr.clip()
            cr.translate(16, 14)
            cr.scale(30 / pb.get_width(), 30 / pb.get_height())
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
            cr.restore()
        else:
            DM.icono(cr, DM.IC["music"], 31, 29, 20, DM.ARENA)
        x = 58
        DM.rotulo(cr, (h.get("app") or "AVISO").upper(), x, 15, 8.5, DM.ARENA_SEC, espacio=2)
        DM.rotulo(cr, hace(h.get("t", time.time())), w - 16, 15, 8.5, DM.ARENA_SEC, "r", espacio=1.8)
        DM.texto(cr, h.get("titulo") or "", x, 33, 13.5, 700, DM.CREMA, ancho=w - x - 16)
        if h.get("cuerpo"):
            DM.texto(cr, h["cuerpo"], x, 50, 12.5, 400, DM.ARENA, alpha=.85, ancho=w - x - 16)
    return DM.Dibujo(66 if h.get("cuerpo") else 52, f)


# ---- descargas en curso (arriba): mini isla con la pildora de oro que avanza
ORO_V = (1.0, 0.80, 0.45)
OSC = (0.11, 0.06, 0.02)
ESTADO = {d["ruta"]: d for d in bajando}


def mb(b):
    if b >= 1e9:
        return f"{b / 1e9:.1f} GB".replace(".", ",")
    if b >= 1e6:
        return f"{b / 1e6:.0f} MB"
    return f"{b / 1e3:.0f} KB"


def icono_tipo(nombre, px):
    ct, _ = Gio.content_type_guess(nombre, None)
    ic = Gio.content_type_get_icon(ct)
    tema = Gtk.IconTheme.get_default()
    for n in (ic.get_names() if hasattr(ic, "get_names") else []) + ["folder-download"]:
        if tema.has_icon(n):
            try:
                return tema.load_icon(n, px, Gtk.IconLookupFlags.FORCE_SIZE)
            except GLib.Error:
                pass
    return None


def tarjeta_bajada(ruta):
    pb = icono_tipo(ESTADO[ruta]["nombre"], S(30))

    def f(cr, w, hh, d):
        e = ESTADO[ruta]
        hecha = e.get("hecha")
        a = d.a()
        DM.redondo(cr, 0, 2, w, hh - 4, 22)
        cr.set_source_rgba(0, 0, 0, .35)
        cr.fill()
        DM.redondo(cr, .5, 2.5, w - 1, hh - 5, 21.5)
        cr.set_source_rgba(*ORO, .30 + .15 * a)
        cr.set_line_width(1)
        cr.stroke()
        if pb is not None:
            cr.save()
            cr.translate(16, 12)
            cr.scale(30 / pb.get_width(), 30 / pb.get_height())
            Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
            cr.paint()
            cr.restore()
        x = 58
        DM.rotulo(cr, "DESCARGANDO" if not hecha else "COMPLETADA", x, 15, 8.5, ORO if not hecha else DM.ARENA_SEC,
                  espacio=2)
        DM.texto(cr, e["nombre"], x, 32, 13.5, 700, DM.CREMA, ancho=w - x - 16)
        # pildora: sin total conocido -> franja de oro que recorre
        px, py, pw, ph = x, 44, w - x - 16, 18
        DM.redondo(cr, px, py, pw, ph, ph / 2)
        cr.set_source_rgba(1, 1, 1, .08)
        cr.fill()
        cr.save()
        DM.redondo(cr, px, py, pw, ph, ph / 2)
        cr.clip()
        if hecha:
            g = cairo.LinearGradient(0, py, 0, py + ph)
            g.add_color_stop_rgb(0, *ORO_V)
            g.add_color_stop_rgb(1, *ORO)
            cr.rectangle(px, py, pw, ph)
            cr.set_source(g)
            cr.fill()
        else:
            t = (time.monotonic() * .55) % 1.0
            c = px - pw * .35 + pw * 1.7 * t
            g = cairo.LinearGradient(c - pw * .3, 0, c + pw * .3, 0)
            g.add_color_stop_rgba(0, *ORO, 0)
            g.add_color_stop_rgba(.5, *ORO_V, .55)
            g.add_color_stop_rgba(1, *ORO, 0)
            cr.rectangle(px, py, pw, ph)
            cr.set_source(g)
            cr.fill()
        cr.restore()
        txt = "LISTA" if hecha else mb(e["tam"]) + ("  ·  " + mb(e["vel"]) + "/s" if e["vel"] > 1024 else "")
        DM.texto(cr, txt, px + pw - 10, py + ph / 2, 10.5, 600, OSC if hecha else DM.CREMA, "r")
    return DM.Dibujo(68, f)


vivas = []
if bajando:
    caja_b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=S(6))
    for d in bajando:
        t = tarjeta_bajada(d["ruta"])
        vivas.append(t)
        carpeta = os.path.dirname(d["ruta"])
        caja_b.pack_start(m.item(t, lambda c=carpeta: m.finish_with(lambda: subprocess.run(["nautilus", c]))),
                          False, False, 0)
    m.body.pack_start(caja_b, False, False, 0)

    def refrescar():
        if m.closing:
            return False
        r = isla("Bajando", None, "(s)")
        ahora = {d["ruta"]: d for d in json.loads(r[0])} if r else {}
        for ruta, e in ESTADO.items():
            if ruta in ahora:
                e.update(ahora[ruta])
            else:
                e["hecha"] = True
        return True
    GLib.timeout_add(1000, refrescar)

    def animar():
        if m.closing:
            return False
        for t in vivas:
            t.queue_draw()
        return True
    GLib.timeout_add(40, animar)


def abrir(h):
    m.finish_with(lambda: isla("Abrir", GLib.Variant("(s)", (h["hid"],))))


lista = list(reversed(hist))
if not lista and not bajando:
    m.body.pack_start(DM.Dibujo(54, lambda cr, w, h, d: DM.rotulo(cr, "SIN AVISOS", w / 2, h / 2, 10, DM.ARENA_SEC,
                                                                  "c", alpha=.8, espacio=2.2)), False, False, 0)
elif lista:
    caja = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=S(6))
    extras = []                                  # separador, "Y N MAS" y "BORRAR TODO"

    def borrar(ev, h):
        """Clic derecho: la tarjeta se borra del historial y desaparece del panel."""
        isla("Quitar", GLib.Variant("(s)", (h["hid"],)))
        lista.remove(h)
        ev.destroy()
        if not lista:
            for w in extras:
                w.destroy()
            if not bajando:
                vacio = DM.Dibujo(54, lambda cr, w, hh, d: DM.rotulo(cr, "SIN AVISOS", w / 2, hh / 2, 10,
                                                                     DM.ARENA_SEC, "c", alpha=.8, espacio=2.2))
                m.body.pack_start(vacio, False, False, 0)
                vacio.show()
        m.resize(1, 1)
        GLib.idle_add(m.place)

    for h in lista[:VISIBLES]:
        caja.pack_start(m.item(tarjeta(h), lambda h=h: abrir(h), secundaria=lambda ev, h=h: borrar(ev, h),
                               arrastre=lambda ev, h=h: borrar(ev, h)),
                        False, False, 0)
    m.body.pack_start(caja, False, False, 0)
    if len(lista) > VISIBLES:
        n = len(lista) - VISIBLES
        mas = DM.Dibujo(18, lambda cr, w, h, d: DM.rotulo(cr, f"Y {n} MÁS ANTERIORES", w / 2, h / 2, 8.5,
                                                          DM.ARENA_SEC, "c", alpha=.7, espacio=1.8))
        m.body.pack_start(mas, False, False, 0)
        extras.append(mas)
    sep = DM.separador()
    m.body.pack_start(sep, False, False, 0)
    extras.append(sep)

    def pie(cr, w, h, d):
        DM.rotulo(cr, "BORRAR TODO", w / 2, h / 2, 9.5, DM.mezcla(ORO, DM.CREMA, d.a() * .5), "c", espacio=2.2)
    todo = m.item(DM.Dibujo(30, pie), lambda: m.finish_with(lambda: isla("Borrar")))
    m.body.pack_start(todo, False, False, 0)
    extras.append(todo)

m.go()
