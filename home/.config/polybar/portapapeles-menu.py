#!/usr/bin/env python3
"""Portapapeles MANUAL (clic derecho en una zona vacia de la barra). Maqueta portapapeles-manual:
lista a la izquierda (mas usados arriba) + vista previa a la derecha.
 - '+ GUARDAR LO COPIADO': guarda lo que hay ahora en el portapapeles (texto, enlace, color,
   codigo, imagen o archivos). '+ NOTA': escribir un texto a mano.
 - Clic en un elemento = copiarlo y cerrar. Clic derecho o deslizar a un lado = borrarlo.
 - Vista previa del elemento bajo el raton: COPIAR / EDITAR (textos) / BORRAR.
 - Escribir con el panel abierto = buscar."""
import os, sys, math, time
import cairo
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *
import menulib
import dunemenu as DM
import portalib as PL
# menud es residente: si portalib.py ha cambiado desde que se cargo, recargarlo (si no, el panel
# nuevo llamaria a funciones que el modulo viejo no tiene). Se conserva lo que se esta copiando.
_mt = os.path.getmtime(PL.__file__)
if getattr(PL, "_mtime", _mt) != _mt:
    import importlib
    _guardado = (PL._DUENO, PL._ARCHIVOS)
    PL = importlib.reload(PL)
    PL._DUENO, PL._ARCHIVOS = _guardado
PL._mtime = _mt
from gi.repository import Gio, Pango, PangoCairo

single_instance("portapapeles")
ZOOM = 1.2                     # este panel, un 20 % mas grande que los demas desplegables
ANCHO, LISTA_W, FILA, MAX_FILAS = 680, 330, 44, 11
m = DropMenu("portapapeles", ANCHO * ZOOM)
for _m in ("top", "bottom", "start", "end"):
    getattr(m.body, f"set_margin_{_m}")(S(14 * ZOOM))
_S = S
S = lambda v: _S(v * ZOOM)                  # tamaños en px de este panel
_Dibujo = DM.Dibujo
Dibujo = lambda alto, fn, ancho=-1: _Dibujo(alto, fn, ancho, escala=ZOOM)

ORO = (0.980, 0.675, 0.286)
ORO_V = (1.0, 0.80, 0.45)
OSC = (0.11, 0.06, 0.02)
LUPA = 0xe30c

datos = PL.cargar()
estado = {"actual": None, "propuesta": None, "leida": False, "filtro": "", "editando": None, "destello": None}

CSS_P = b"""
#porta-buscar { background: none; background-color: transparent; border: none; box-shadow: none;
    color: #fcf2d9; font-family: "Overpass"; font-size: 12.5px; padding: 0; caret-color: #ffcc73; }
#porta-buscar:focus { background: none; background-color: transparent; box-shadow: none; }
#porta-nota, #porta-nota text { background: none; background-color: transparent; color: #fcf2d9;
    font-family: "Overpass"; font-size: 14px; caret-color: #ffcc73; }
#porta-lista, #porta-lista viewport, #porta-lista undershoot, #porta-lista overshoot,
#porta-derecha, #porta-derecha box, #porta-tv, #porta-tv viewport, #porta-tv undershoot, #porta-tv overshoot,
#porta-buscar text, #porta-buscar image, #porta-buscar placeholder {
    background: none; background-color: transparent; background-image: none; border: none; box-shadow: none; }
#porta-nombre { background: none; background-color: transparent; border: none; box-shadow: none; padding: 0;
    color: #fcf2d9; font-family: "Overpass"; font-weight: 600; font-size: 15px; caret-color: #ffcc73; }
#porta-nombre:focus { background: none; background-color: transparent; box-shadow: none; }
#porta-nota text selection { background-color: rgba(250, 172, 73, 0.35); color: #fcf2d9; }
"""
prov = Gtk.CssProvider()
prov.load_from_data(scale_css(CSS_P.replace(b'12.5px', b'%.1fpx' % (12.5 * ZOOM)).replace(b'14px', b'%.1fpx' % (14 * ZOOM)).replace(b'15px', b'%.1fpx' % (15 * ZOOM))))
m.add_screen_css(prov, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)


# ---------------- utilidades de dibujo ----------------
def parrafo(cr, t, x, y, ancho, alto, size=14, fam=DM.FONT, color=DM.CREMA, alpha=1.0, lh=1.35):
    """Texto en varias lineas (corta por palabras; elipsis si no cabe)."""
    lay = PangoCairo.create_layout(cr)
    PangoCairo.context_set_font_options(lay.get_context(), DM.FOPT)
    fd = Pango.FontDescription(fam)
    fd.set_absolute_size(size * Pango.SCALE)
    lay.set_font_description(fd)
    lay.set_text(t, -1)
    lay.set_width(int(ancho * Pango.SCALE))
    lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    lay.set_height(int(alto * Pango.SCALE))
    lay.set_ellipsize(Pango.EllipsizeMode.END)
    lay.set_spacing(int(size * (lh - 1.2) * Pango.SCALE))
    cr.move_to(x, y)
    cr.set_source_rgba(*color[:3], alpha)
    PangoCairo.show_layout(cr, lay)
    cr.new_path()


def foto(cr, pb, x, y, w, h, r=6, cubrir=True, alpha=1.0):
    if pb is None:
        return 0, 0
    k = (max if cubrir else min)(w / pb.get_width(), h / pb.get_height())
    iw, ih = pb.get_width() * k, pb.get_height() * k
    ox, oy = x + (w - iw) / 2, y + (h - ih) / 2
    cr.save()
    if cubrir:
        DM.redondo(cr, x, y, w, h, r)
    else:
        DM.redondo(cr, ox, oy, iw, ih, r)
    cr.clip()
    cr.translate(ox, oy)
    cr.scale(k, k)
    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
    cr.get_source().set_filter(cairo.FILTER_GOOD)
    cr.paint_with_alpha(alpha)
    cr.restore()
    return iw, ih


_IC = {}


def icono_archivo(e, px):
    rs = PL.rutas(e)
    if not rs:
        return None
    clave = (rs[0], px)
    if clave not in _IC:
        pb = None
        try:
            info = Gio.File.new_for_path(rs[0]).query_info("standard::icon", 0, None)
            ic = info.get_icon()
            tema = Gtk.IconTheme.get_default()
            for n in (ic.get_names() if hasattr(ic, "get_names") else []) + ["text-x-generic"]:
                if tema.has_icon(n):
                    pb = tema.load_icon(n, px, Gtk.IconLookupFlags.FORCE_SIZE)
                    break
        except GLib.Error:
            pass
        _IC[clave] = pb
    return _IC[clave]


def nombre_archivos(e):
    rs = PL.rutas(e)
    if not rs:
        return "?"
    n = os.path.basename(rs[0].rstrip("/")) or rs[0]
    return n if len(rs) == 1 else f"{n} y {len(rs) - 1} más"


def resumen(e):
    """Una linea para la lista."""
    t = e.get("tipo")
    if t == "ENLACE":
        return PL.dominio(e.get("texto", ""))
    if t == "IMAGEN":
        return f"Imagen {e.get('w', '?')} × {e.get('h', '?')}"
    if t == "ARCHIVO":
        return nombre_archivos(e)
    if t == "COLOR":
        return e.get("texto", "").strip().upper()
    return " ".join(e.get("texto", "").split())


def etiqueta(e):
    return e.get("nombre") or resumen(e)


def rombo(cr, x, y, r, lleno=True, color=ORO, alpha=1.0):
    cr.save()
    cr.translate(x, y)
    cr.rotate(math.pi / 4)
    cr.rectangle(-r, -r, 2 * r, 2 * r)
    cr.restore()
    cr.set_source_rgba(*color, alpha)
    if lleno:
        cr.fill()
    else:
        cr.set_line_width(1)
        cr.stroke()


def usos_txt(e):
    u = int(e.get("usos", 0))
    return "SIN USAR" if u == 0 else ("USADO 1 VEZ" if u == 1 else f"USADO {u} VECES")


# ---------------- cabecera + buscador ----------------
def pinta_cab(cr, w, h, d):
    DM.rotulo(cr, "PORTAPAPELES", 2, h / 2, 13, DM.ARENA, espacio=3)
    n = len(datos)
    t = "VACÍO" if n == 0 else (f"{n} GUARDADO" if n == 1 else f"{n} GUARDADOS") + " · MÁS USADOS ARRIBA"
    DM.rotulo(cr, t, w, h / 2, 8.5, DM.ARENA_SEC, "r", espacio=1.6)

m.body.pack_start(Dibujo(30, pinta_cab), False, False, 0)

buscar = Gtk.Entry()
buscar.set_name("porta-buscar")
buscar.set_placeholder_text("Buscar en el portapapeles")
buscar.set_has_frame(False)


# Sin Gtk.Overlay: el Entry en una capa encima dejaba un rectangulo sin la pastilla al
# redibujarse (parpadeo del cursor). Aqui la fila pinta la pastilla y el Entry va dentro.
fila_b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
fila_b.set_size_request(-1, S(30))
fila_b.set_app_paintable(True)


def pinta_buscar(w, cr):
    a = w.get_allocation()
    k = menulib.SCALE * ZOOM
    cr.save()
    cr.scale(k, k)
    ww, hh = a.width / k, a.height / k
    DM.redondo(cr, 0, 0, ww, hh, hh / 2)
    cr.set_source_rgba(1, 1, 1, .10 if buscar.has_focus() else .07)
    cr.fill()
    DM.icono(cr, LUPA, 16, hh / 2, 13, DM.ARENA_SEC)
    cr.restore()
    return False                      # luego GTK dibuja el Entry encima

fila_b.connect("draw", pinta_buscar)
buscar.set_margin_start(S(32))
buscar.set_margin_end(S(14))
buscar.set_valign(Gtk.Align.CENTER)
fila_b.pack_start(buscar, True, True, 0)
fila_b.set_margin_top(S(4))
buscar.connect("focus-in-event", lambda *a: fila_b.queue_draw() or False)
buscar.connect("focus-out-event", lambda *a: fila_b.queue_draw() or False)
m.body.pack_start(fila_b, False, False, 0)


# ---------------- fila de guardar ----------------
def pinta_guardar(cr, w, h, d):
    p = estado["propuesta"]
    ya = p is not None and PL.ya_guardado(datos, p)
    activo = p is not None and not ya
    a, pu = d.a(), d.p()
    DM.redondo(cr, 0, 0, w, h, 12)
    cr.set_source_rgba(*ORO, (.10 + .06 * a + .08 * pu) if activo else .04)
    cr.fill()
    DM.redondo(cr, .5, .5, w - 1, h - 1, 11.5)
    cr.set_source_rgba(*ORO, (.45 + .3 * a) if activo else .15)
    cr.set_line_width(1)
    cr.stroke()
    col = ORO_V if activo else DM.ARENA_SEC
    DM.texto(cr, "+" if activo else ("✓" if ya else "·"), 16, h / 2 - 1, 18 if activo else 14, 400, col, "c")
    if not estado["leida"]:
        tit, sub = "GUARDAR LO COPIADO", "Mirando el portapapeles…"
    elif p is None:
        tit, sub = "NADA COPIADO", "Copia algo y vuelve a abrir el panel"
    elif ya:
        tit, sub = "YA GUARDADO", etiqueta(ya)
    else:
        tit = "GUARDAR LO COPIADO · " + p["tipo"]
        if p["tipo"] == "IMAGEN":
            pb = p["pixbuf"]
            sub = f"Imagen {pb.get_width()} × {pb.get_height()}"
        elif p["tipo"] == "ARCHIVO":
            sub = nombre_archivos(p)
        else:
            sub = "«" + " ".join(p["texto"].split()) + "»"
    x = 34
    if activo and p["tipo"] == "IMAGEN":
        foto(cr, p["pixbuf"], x, 8, 36, h - 16, 4)
        x += 44
    DM.rotulo(cr, tit, x, 13, 8, col, espacio=1.8)
    DM.texto(cr, sub, x, 28, 11.5, 400, DM.ARENA, alpha=.85 if activo else .6, ancho=w - x - 14)


def accion_guardar():
    p = estado["propuesta"]
    if p is None or PL.ya_guardado(datos, p):
        return
    e = PL.nuevo(datos, p)
    rehacer_lista(elegir=e)
    guardar_w.queue_draw()


def pinta_nota(cr, w, h, d):
    a, pu = d.a(), d.p()
    ed = estado["editando"] is not None
    DM.redondo(cr, 0, 0, w, h, 12)
    cr.set_source_rgba(1, 1, 1, .07 + .05 * a + .05 * pu + (.05 if ed else 0))
    cr.fill()
    DM.texto(cr, "+", 18, h / 2 - 1, 18, 400, DM.mezcla(DM.ARENA, DM.CREMA, a))
    DM.rotulo(cr, "NOTA", 34, h / 2, 9, DM.mezcla(DM.ARENA, DM.CREMA, a), espacio=2)

fila_g = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=S(8))
guardar_w = Dibujo(40, pinta_guardar)
nota_w = Dibujo(40, pinta_nota, ancho=96)
fila_g.pack_start(m.item(guardar_w, accion_guardar), True, True, 0)
fila_g.pack_start(m.item(nota_w, lambda: editar(None)), False, False, 0)
fila_g.set_margin_top(S(10))
fila_g.set_margin_bottom(S(8))
m.body.pack_start(fila_g, False, False, 0)


# ---------------- lista + vista previa ----------------
filas_vis = max(8, min(MAX_FILAS, len(datos)))       # minimo 8 filas de alto: panel mas amplio
LISTA_H = FILA * filas_vis + (9 if any(e.get("fijado") for e in datos) else 0)   # + linea fijados/resto
principal = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
lista_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
scroll = Gtk.ScrolledWindow()
scroll.set_name("porta-lista")
scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
scroll.set_size_request(S(LISTA_W), S(LISTA_H))
scroll.add(lista_box)
principal.pack_start(scroll, False, False, 0)
principal.pack_start(Dibujo(LISTA_H, lambda cr, w, h, d: DM.vertical(cr, w / 2, 4, h - 4), ancho=18),
                     False, False, 0)

derecha = Gtk.Stack()
derecha.set_name("porta-derecha")
derecha.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
derecha.set_transition_duration(120)
principal.pack_start(derecha, True, True, 0)
m.body.pack_start(principal, False, False, 0)
filas_items = {}            # id -> (ev, dibujo)


def pinta_fila(e):
    def f(cr, w, h, d):
        a, pu = d.a(), d.p()
        if estado["actual"] is e:
            a = max(a, .55)
        cr.save()
        cr.translate(0, 2)
        DM.seleccion(cr, w - 8, h - 4, a, pu)
        cr.restore()
        if estado["destello"] is e:                  # recien copiado: destello oro
            DM.redondo(cr, 0, 2, w - 8, h - 4, 10)
            cr.set_source_rgba(*ORO, .28)
            cr.fill()
            DM.redondo(cr, .5, 2.5, w - 9, h - 5, 9.5)
            cr.set_source_rgba(*ORO_V, .9)
            cr.set_line_width(1)
            cr.stroke()
        t = e.get("tipo", "TEXTO")
        xt = 14
        if e.get("fijado"):
            rombo(cr, 17, 14, 2.6)
            xt = 25
        DM.rotulo(cr, t, xt, 14, 7, ORO if a > .5 else DM.ARENA_SEC, espacio=1.4)
        u = int(e.get("usos", 0))
        if u:
            DM.rotulo(cr, f"{u}×", w - 22, 14, 7, DM.ARENA_SEC, "r", alpha=.7, espacio=1)
        x, cy = 14, 30
        if t == "IMAGEN":
            foto(cr, PL.pixbuf(e), x, cy - 7.5, 24, 15, 3)
            x += 30
        elif t == "COLOR":
            DM.redondo(cr, x, cy - 7, 14, 14, 4)
            cr.set_source_rgb(*PL.color_rgb(e.get("texto", "")))
            cr.fill()
            x += 20
        elif t == "ARCHIVO":
            pb = icono_archivo(e, S(16))
            if pb is not None:
                cr.save()
                cr.translate(x, cy - 8)
                cr.scale(16 / pb.get_width(), 16 / pb.get_height())
                Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
                cr.paint()
                cr.restore()
                x += 22
        if e.get("nombre"):                          # con nombre: el nombre y, si cabe, el contenido tenue
            wn = DM.texto(cr, e["nombre"], x, cy, 12.5, 700, DM.CREMA, ancho=w - x - 26)
            resto = w - 26 - (x + wn + 10)
            if resto > 40:
                DM.texto(cr, resumen(e), x + wn + 10, cy, 11, 400, DM.ARENA_SEC, alpha=.75, ancho=resto,
                         fam="SF Mono" if t == "CODIGO" else DM.FONT)
        else:
            DM.texto(cr, resumen(e), x, cy, 12, 400 if t == "CODIGO" else 500, DM.CREMA,
                     fam="SF Mono" if t == "CODIGO" else DM.FONT, ancho=w - x - 26)
    return f


def avisar_copiado(e):
    """Aviso de paso en la isla (transient: no va al historial de la campana)."""
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(   # sincrono: sale aunque el panel se cierre ya
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications", "Notify",
            GLib.Variant("(susssasa{sv}i)", ("Portapapeles", 0, "edit-paste", "Copiado",
                                              etiqueta(e)[:80], [],
                                              {"transient": GLib.Variant("b", True)}, 1500)),
            None, Gio.DBusCallFlags.NONE, 800, None)
    except GLib.Error:
        pass


def copiar(e):
    if e is None or not PL.copiar(datos, e):
        return
    estado["destello"] = e
    par = filas_items.get(e["id"])
    if par:
        par[0].queue_draw()
    avisar_copiado(e)
    GLib.timeout_add(220, lambda: m.close_menu() or False)   # se ve el destello y se cierra


def quitar(e, ev=None):
    if estado["editando"] is e:
        cancelar_edicion()
    PL.borrar(datos, e)
    if estado["actual"] is e:
        estado["actual"] = None
    rehacer_lista()
    guardar_w.queue_draw()


def coincide(e, f):
    if not f:
        return True
    f = f.lower()
    campos = [e.get("nombre", ""), e.get("texto", ""), e.get("tipo", ""), resumen(e)] + PL.rutas(e)
    return any(f in c.lower() for c in campos)


def rehacer_lista(elegir=None):
    for c in lista_box.get_children():
        lista_box.remove(c)
    # las filas viejas salen de los seleccionables del menu (los botones y la fila de guardar se quedan)
    viejos = {id(v[0]) for v in filas_items.values()}
    m.items[:] = [it for it in m.items if id(it[0]) not in viejos]
    filas_items.clear()
    vis = [e for e in PL.ordenados(datos) if coincide(e, estado["filtro"])]
    for k, e in enumerate(vis):
        if k and vis[k - 1].get("fijado") and not e.get("fijado"):
            lista_box.pack_start(Dibujo(9, lambda cr, w, h, d: DM.horizonte(cr, 8, w - 16, 4)), False, False, 0)
        dib = Dibujo(FILA, pinta_fila(e))
        dib.elemento = e
        ev = m.item(dib, lambda e=e: copiar(e), secundaria=lambda ev, e=e: quitar(e),
                    arrastre=lambda ev, e=e: quitar(e))
        filas_items[e["id"]] = (dib, ev)
        lista_box.pack_start(ev, False, False, 0)
    if not vis:
        txt = "SIN RESULTADOS" if estado["filtro"] else "NADA GUARDADO TODAVÍA"
        lista_box.pack_start(Dibujo(FILA * 2, lambda cr, w, h, d: DM.rotulo(
            cr, txt, w / 2, h / 2, 9, DM.ARENA_SEC, "c", alpha=.8, espacio=2)), False, False, 0)
    lista_box.show_all()
    if elegir is not None and elegir in vis:
        estado["actual"] = elegir
    elif estado["actual"] not in vis:
        estado["actual"] = vis[0] if vis else None
    if estado["editando"] is None:
        derecha.set_visible_child_name("ver")
    vista.queue_draw()
    botones_estado()
    cargar_nombre()


# ---- vista previa
def pinta_vista(cr, w, h, d):
    e = estado["actual"]
    x0 = 4
    if e is None:
        DM.rotulo(cr, "GUARDA ALGO CON", w / 2, h / 2 - 10, 9, DM.ARENA_SEC, "c", alpha=.8, espacio=2)
        DM.rotulo(cr, "+ GUARDAR LO COPIADO O + NOTA", w / 2, h / 2 + 8, 9, DM.ARENA_SEC, "c", alpha=.8, espacio=2)
        return
    t = e.get("tipo")
    texto = e.get("texto", "")
    if t in ("TEXTO", "CODIGO", "ENLACE", "COLOR"):
        info = f"{t} · {len(texto)} CARACTERES · {usos_txt(e)}"
    elif t == "IMAGEN":
        info = f"IMAGEN · {e.get('w')} × {e.get('h')} · {usos_txt(e)}"
    else:
        n = len(e.get("uris", []))
        info = f"{'ARCHIVO' if n == 1 else f'{n} ARCHIVOS'} · {usos_txt(e)}"
    DM.rotulo(cr, info, x0, 10, 8, ORO, espacio=1.6)
    y = 30
    if t == "TEXTO":
        parrafo(cr, texto, x0, y, w - x0 - 6, h - y - 6, 14)
    elif t == "CODIGO":
        DM.redondo(cr, x0 - 2, y - 4, w - x0, h - y, 8)
        cr.set_source_rgba(0, 0, 0, .25)
        cr.fill()
        parrafo(cr, texto, x0 + 8, y + 4, w - x0 - 22, h - y - 16, 12, fam="SF Mono", color=DM.ARENA)
    elif t == "ENLACE":
        DM.texto(cr, PL.dominio(texto), x0, y + 12, 18, 600, DM.CREMA, ancho=w - x0 - 6)
        parrafo(cr, texto, x0, y + 34, w - x0 - 6, h - y - 40, 12, color=ORO_V, alpha=.85)
    elif t == "COLOR":
        rgb = PL.color_rgb(texto)
        DM.redondo(cr, x0, y, w - x0 - 6, 90, 12)
        cr.set_source_rgb(*rgb)
        cr.fill()
        DM.texto(cr, texto.strip().upper(), x0, y + 116, 18, 600, DM.CREMA)
        DM.texto(cr, "RGB  " + "  ".join(str(round(c * 255)) for c in rgb), x0, y + 142, 12, 400, DM.ARENA_SEC)
    elif t == "IMAGEN":
        foto(cr, PL.pixbuf(e), x0, y, w - x0 - 6, h - y - 6, 8, cubrir=False)
    elif t == "ARCHIVO":
        rs = PL.rutas(e)
        yy = y
        for r in rs[:6]:
            pb = icono_archivo({"uris": ["file://" + r]}, S(28))
            if pb is not None:
                cr.save()
                cr.translate(x0, yy)
                cr.scale(28 / pb.get_width(), 28 / pb.get_height())
                Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
                cr.paint()
                cr.restore()
            DM.texto(cr, os.path.basename(r.rstrip("/")) or r, x0 + 38, yy + 8, 13, 600, DM.CREMA, ancho=w - x0 - 50)
            DM.texto(cr, os.path.dirname(r).replace(os.path.expanduser("~"), "~"), x0 + 38, yy + 24, 11, 400,
                     DM.ARENA_SEC, ancho=w - x0 - 50)
            if not os.path.exists(r):
                DM.rotulo(cr, "YA NO EXISTE", w - 8, yy + 8, 7, (1.0, .45, .4), "r", espacio=1.4)
            yy += 40
        if len(rs) > 6:
            DM.rotulo(cr, f"Y {len(rs) - 6} MÁS", x0, yy + 6, 8, DM.ARENA_SEC, espacio=1.6)


BOT_H = 40
CAB_H = 34
ver = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

# nombre (opcional) + FIJAR, encima de la vista previa
cab_v = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=S(8))
cab_v.set_size_request(-1, S(CAB_H))
nombre_e = Gtk.Entry()
nombre_e.set_name("porta-nombre")
nombre_e.set_has_frame(False)
nombre_e.set_placeholder_text("Ponle un nombre…")
nombre_e.set_valign(Gtk.Align.CENTER)
nombre_e.set_margin_start(S(4))
caja_nombre = Gtk.Box()
caja_nombre.set_app_paintable(True)
caja_nombre.pack_start(nombre_e, True, True, 0)


def pinta_caja_nombre(w, cr):
    a = w.get_allocation()
    k = menulib.SCALE * ZOOM
    cr.save()
    cr.scale(k, k)
    ww, hh = a.width / k, a.height / k
    foco = nombre_e.has_focus()
    cr.rectangle(4, hh - 5, ww - 8, 1)               # linea fina: aqui se escribe
    cr.set_source_rgba(*ORO, .70 if foco else .14)
    cr.fill()
    cr.restore()
    return False

caja_nombre.connect("draw", pinta_caja_nombre)
cab_v.pack_start(caja_nombre, True, True, 0)
_cargando = [False]


def cargar_nombre():
    e = estado["actual"]
    _cargando[0] = True
    nombre_e.set_text((e or {}).get("nombre", ""))
    _cargando[0] = False
    nombre_e.set_sensitive(e is not None)
    d_fijar.queue_draw()


def guardar_nombre(*a):
    e = estado["actual"]
    if e is None or _cargando[0]:
        return False
    nuevo_n = nombre_e.get_text()
    if nuevo_n.strip() != e.get("nombre", ""):
        PL.nombrar(datos, e, nuevo_n)
        par = filas_items.get(e["id"])
        if par:
            par[0].queue_draw()
    return False


def nombre_listo(*a):
    guardar_nombre()
    m.set_focus(None)
    caja_nombre.queue_draw()

nombre_e.connect("activate", nombre_listo)
nombre_e.connect("focus-out-event", lambda *a: (guardar_nombre(), caja_nombre.queue_draw()) and False)
nombre_e.connect("focus-in-event", lambda *a: caja_nombre.queue_draw() or False)


def pinta_fijar(cr, w, h, d):
    e = estado["actual"]
    if e is None:
        return
    a, pu = d.a(), d.p()
    fij = bool(e.get("fijado"))
    DM.redondo(cr, 0, 6, w, h - 12, (h - 12) / 2)
    cr.set_source_rgba(*(ORO if fij else (1, 1, 1)), (.16 if fij else .06) + .06 * a + .06 * pu)
    cr.fill()
    rombo(cr, 16, h / 2, 3.2, lleno=fij, color=ORO if fij else DM.mezcla(DM.ARENA, DM.CREMA, a))
    DM.rotulo(cr, "FIJADO" if fij else "FIJAR", 27, h / 2, 8.5,
              ORO_V if fij else DM.mezcla(DM.ARENA, DM.CREMA, a), espacio=1.8)


def accion_fijar():
    e = estado["actual"]
    if e is None:
        return
    PL.fijar(datos, e, not e.get("fijado"))
    rehacer_lista(elegir=e)

d_fijar = Dibujo(CAB_H, pinta_fijar, ancho=84)
cab_v.pack_start(m.item(d_fijar, accion_fijar), False, False, 0)
ver.pack_start(cab_v, False, False, 0)

vista = Dibujo(LISTA_H - BOT_H - CAB_H, pinta_vista)
ver.pack_start(vista, True, True, 0)
botones = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=S(8))
ver.pack_start(botones, False, False, 0)
derecha.add_named(ver, "ver")


def boton(texto, principal, accion, ancho=100, activo=lambda: True):
    def f(cr, w, h, d):
        a, pu = d.a(), d.p()
        on = activo()
        DM.redondo(cr, 0, 5, w, 30, 15)
        if principal and on:
            cr.set_source_rgba(*DM.mezcla(ORO, ORO_V, a * .6), .9 + .1 * pu)
            cr.fill()
            DM.rotulo(cr, texto, w / 2, 20, 9, OSC, "c", espacio=1.8)
        else:
            cr.set_source_rgba(1, 1, 1, (.08 + .06 * a + .06 * pu) if on else .04)
            cr.fill()
            DM.rotulo(cr, texto, w / 2, 20, 9, DM.mezcla(DM.ARENA, DM.CREMA, a) if on else DM.ARENA_SEC, "c",
                      alpha=1 if on else .45, espacio=1.8)
    dib = Dibujo(BOT_H, f, ancho=ancho)

    def act():
        if activo():
            accion()
    return m.item(dib, act), dib

es_texto = lambda: estado["actual"] is not None and estado["actual"].get("tipo") in ("TEXTO", "CODIGO", "ENLACE", "COLOR")
hay = lambda: estado["actual"] is not None
b_copiar, d_copiar = boton("COPIAR", True, lambda: copiar(estado["actual"]), activo=hay)
b_editar, d_editar = boton("EDITAR", False, lambda: editar(estado["actual"]), 90, es_texto)
b_borrar, d_borrar = boton("BORRAR", False, lambda: quitar(estado["actual"]), 90, hay)
for b in (b_copiar, b_editar, b_borrar):
    botones.pack_start(b, False, False, 0)


def botones_estado():
    for dd in (d_copiar, d_editar, d_borrar):
        dd.queue_draw()


# ---- editor de notas
editor = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
tit_ed = Dibujo(20, lambda cr, w, h, d: DM.rotulo(
    cr, "NOTA NUEVA" if estado["editando"] == "nueva" else "EDITAR", 4, h / 2, 8, ORO, espacio=1.8))
editor.pack_start(tit_ed, False, False, 0)
caja_tv = Gtk.Box()          # sin Overlay (mismo fallo que el buscador)
caja_tv.set_app_paintable(True)


def pinta_caja(cr, w, h, d):
    DM.redondo(cr, 0, 0, w, h, 10)
    cr.set_source_rgba(1, 1, 1, .06)
    cr.fill()
    DM.redondo(cr, .5, .5, w - 1, h - 1, 9.5)
    cr.set_source_rgba(*ORO, .35)
    cr.set_line_width(1)
    cr.stroke()

caja_tv.set_size_request(-1, S(LISTA_H - BOT_H - 24))


def pinta_caja_tv(w, cr):
    a = w.get_allocation()
    k = menulib.SCALE * ZOOM
    cr.save()
    cr.scale(k, k)
    pinta_caja(cr, a.width / k, a.height / k, None)
    cr.restore()
    return False

caja_tv.connect("draw", pinta_caja_tv)
tv = Gtk.TextView()
tv.set_name("porta-nota")
tv.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
tv.set_left_margin(S(10))
tv.set_right_margin(S(10))
tv.set_top_margin(S(10))
tv.set_bottom_margin(S(10))
sc_tv = Gtk.ScrolledWindow()
sc_tv.set_name("porta-tv")
sc_tv.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
sc_tv.add(tv)
caja_tv.pack_start(sc_tv, True, True, 0)
caja_tv.set_margin_top(S(4))
editor.pack_start(caja_tv, False, False, 0)
botones_ed = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=S(8))
editor.pack_start(botones_ed, False, False, 0)
derecha.add_named(editor, "editar")


def editar(e):
    estado["editando"] = "nueva" if e is None else e
    buf = tv.get_buffer()
    buf.set_text("" if e is None else e.get("texto", ""))
    derecha.set_visible_child_name("editar")
    tit_ed.queue_draw()
    nota_w.queue_draw()
    tv.grab_focus()
    buf.place_cursor(buf.get_end_iter())


def guardar_edicion():
    buf = tv.get_buffer()
    t = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
    ed = estado["editando"]
    estado["editando"] = None
    if t.strip():
        e = PL.nota(datos, t, None if ed == "nueva" else ed)
        rehacer_lista(elegir=e)
    derecha.set_visible_child_name("ver")
    nota_w.queue_draw()
    guardar_w.queue_draw()


def cancelar_edicion():
    estado["editando"] = None
    derecha.set_visible_child_name("ver")
    nota_w.queue_draw()
    return True

b_g, _ = boton("GUARDAR", True, guardar_edicion, 110)
b_c, _ = boton("CANCELAR", False, cancelar_edicion, 110)
botones_ed.pack_start(b_g, False, False, 0)
botones_ed.pack_start(b_c, False, False, 0)


# ---------------- la vista previa sigue al raton / teclado ----------------
_set_sel = m.set_sel


def set_sel(i):
    _set_sel(i)
    if 0 <= i < len(m.items):
        b = m.items[i][0]
        e = getattr(b, "elemento", None)
        if e is not None and e is not estado["actual"] and estado["editando"] is None \
                and not nombre_e.has_focus():
            ant = estado["actual"]
            estado["actual"] = e
            vista.queue_draw()
            botones_estado()
            cargar_nombre()
            for dib, _ev in filas_items.values():
                if getattr(dib, "elemento", None) in (ant, e):
                    dib.queue_draw()
    return False

m.set_sel = set_sel


# ---------------- teclado: escribir = buscar; Esc sale de la edicion ----------------
def on_buscar(*a):
    estado["filtro"] = buscar.get_text().strip()
    rehacer_lista()

buscar.connect("changed", on_buscar)


def esc():
    if nombre_e.has_focus():
        cargar_nombre()
        m.set_focus(None)
        caja_nombre.queue_draw()
        return True
    if estado["editando"] is not None:
        return cancelar_edicion()
    if buscar.get_text():
        buscar.set_text("")
        return True
    return False

m.esc_hook = esc
m.disconnect_by_func(m.on_key)


def tecla(w, e):
    foco = m.get_focus()
    if e.keyval == Gdk.KEY_Escape:
        return m.on_key(w, e)
    if foco is nombre_e:
        return False                                 # el campo del nombre recibe todo (Intro = listo)
    if foco is tv:
        if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and e.state & Gdk.ModifierType.CONTROL_MASK:
            guardar_edicion()
            return True
        return False                                 # el editor recibe todo
    if foco is buscar:
        if e.keyval in (Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            vis = [v for v in filas_items.values()]
            if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and estado["actual"] is not None:
                copiar(estado["actual"])
                return True
            m.set_focus(None)
            return m.on_key(w, e)
        return False
    ch = Gdk.keyval_to_unicode(e.keyval)
    if ch and chr(ch).isprintable() and not e.state & (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK):
        buscar.grab_focus()
        buscar.set_text(buscar.get_text() + chr(ch))
        buscar.set_position(-1)
        return True
    return m.on_key(w, e)

m.connect("key-press-event", tecla)

# ---------------- arrancar ----------------
rehacer_lista()


def leida(p):
    estado["propuesta"] = p
    estado["leida"] = True
    guardar_w.queue_draw()

PL.leer_actual(leida)
m.go()
GLib.timeout_add(60, lambda: m.set_focus(None) or False)   # sin cursor en el buscador: se ve la ayuda
