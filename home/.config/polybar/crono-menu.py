#!/usr/bin/env python3
"""Desplegable del cronometro y los temporizadores. Mismas piezas que BATERIA/VOLUMEN
(menulib.DropMenu + dunemenu): cabecera, numero grande, separadores, pildoras, botones
redondos. El estado vive en cronolib (horas absolutas): cerrar el menu no para nada.

Clics: pestañas = cambiar de vista. Cronometro: VUELTA / INICIAR-PAUSA / REINICIAR.
Temporizadores: pildora = pasarla arriba, clic derecho = borrar (tambien en la de arriba);
botones actuan sobre el de arriba; RAPIDOS = uno nuevo en marcha; NUEVO = pedir tiempo
y nombre con rofi ("12 pasta", "1:30 te", "1h20", "90s")."""
import os, sys, math, time, subprocess, types
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *
import menulib
import dunemenu as DM
import cronolib as CL

single_instance("crono-menu")
TAM = 1.25                          # mas grande que volumen/bateria (pedido): todo a escala
m = DropMenu("crono-menu", round(390 * TAM))
D = os.path.dirname(os.path.realpath(__file__))

# abierto desde rofi/teclado (puntero fuera de la barra): colgando del reloj, en el centro
_s, _px, _py = Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
if _py >= menulib.BAR_H:
    _mon = Gdk.Display.get_default().get_primary_monitor() or Gdk.Display.get_default().get_monitor(0)
    _g = _mon.get_geometry()
    m.cx = _g.x + _g.width // 2

def Dib(alto, fn):
    return DM.Dibujo(alto, fn, escala=TAM)


IC_PAUSA, IC_PLAY, IC_BANDERA, IC_RESET, IC_MAS = 0xe39e, 0xe3d0, 0xe244, DM.IC["rest"], DM.IC["plus"]
OSCURO = (0.11, 0.06, 0.02)
NV, NT = 5, 6                       # vueltas visibles, temporizadores en la lista
E = CL.cargar()


def accion(fn):
    """recarga el estado (la barra puede haber marcado uno como terminado), aplica y guarda"""
    def f(*a):
        global E
        E = CL.cargar()
        fn(E)
        CL.guardar(E)
        refrescar(forzar=True)
    return f


# ---------------- piezas ----------------
def pestana(i, txt):
    def f(cr, w, h, d):
        act = (E["vista"] == "crono") == (i == 0)
        a = d.a()
        DM.rotulo(cr, txt, w / 2, h / 2, 13, DM.ARENA if act else DM.mezcla(DM.ARENA_SEC, DM.ARENA, a),
                  align="c", espacio=3, alpha=1 if act else .45 + .4 * a)
    return Dib(30, f)


def ir(vista):
    def f(e):
        e["vista"] = vista
    return accion(f)


def pinta_heroe(cr, w, h, d):
    x = DM.PAD
    if E["vista"] == "crono":
        t = CL.crono_t(E)
        ws = DM.numero(cr, CL.hms(t), x, 4, 40)
        DM.rotulo(cr, f",{int(t * 100) % 100:02d}", x + ws + 7, 36)
        v = E["crono"]["vueltas"]
        if CL.crono_corre(E):
            der = f"VUELTA {len(v) + 1} · {CL.hms(t - (v[-1] if v else 0))}" if v else ""
        else:
            der = "EN PAUSA" if t > 0 else ""
        DM.rotulo(cr, der, w - DM.PAD, 36, color=DM.ARENA_SEC, align="r")
        return
    t = CL.principal(E)
    if t is None:
        DM.numero(cr, "00:00", x, 4, 40, alpha=.35)
        DM.rotulo(cr, "SIN TEMPORIZADORES", w - DM.PAD, 36, color=DM.ARENA_SEC, align="r")
        DM.barra_bateria(cr, DM.PAD, w - DM.PAD, 62, 0)
        return
    r = CL.resto(t)
    ws = DM.numero(cr, CL.hms_arriba(r), x, 4, 40, alpha=1 if CL.corre(t) or r <= 0 else .7)
    DM.rotulo(cr, t["nombre"].upper()[:14], x + ws + 7, 36)
    if CL.corre(t):
        der, col = "TERMINA " + time.strftime("%H:%M", time.localtime(t["fin"])), DM.NAR2
    elif r <= 0:
        der, col = "TERMINADO", DM.NAR2
    else:
        der, col = "EN PAUSA", DM.ARENA_SEC
    DM.rotulo(cr, der, w - DM.PAD, 36, color=col, align="r")
    DM.barra_bateria(cr, DM.PAD, w - DM.PAD, 62, r / t["total"] if t["total"] else 0)


def vuelta(k):
    def f(cr, w, h, d):
        lista, mejor = CL.vueltas(E)
        if k >= len(lista):
            return
        n, dur, dif = lista[k]
        cy = h / 2
        es = n == mejor
        DM.icono(cr, IC_BANDERA, DM.PAD + 10, cy, 15, DM.NAR2 if es else DM.ARENA)
        DM.texto(cr, f"Vuelta {n}", DM.PAD + 32, cy, 13, 500, DM.CREMA)
        if es:
            DM.rotulo(cr, "MEJOR", DM.PAD + 112, cy, 9, DM.NAR2, espacio=1.4)
        elif dif is not None:
            s = "+" if dif >= 0 else "−"
            a = abs(dif)
            DM.rotulo(cr, f"{s}{int(a // 60)}:{int(a % 60):02d},{int(a * 100) % 100:02d}", DM.PAD + 112, cy, 9,
                      DM.ARENA_SEC, espacio=1.4)
        DM.numero(cr, CL.hms(dur), w - DM.PAD, cy - 6.5, 13, align="r", brillo=False, color=DM.NAR2 if es else None)
    return Dib(30, f)


def otros():
    p = CL.principal(E)
    return [t for t in E["temps"] if p is None or t["id"] != p["id"]]


def pildora(k):
    """la misma pildora que BRILLO, pintada con el tiempo en vez del %"""
    falsa = types.SimpleNamespace(icono=None, nombre="", valor="", apagado=False)

    def f(cr, w, h, d):
        o = otros()
        if k >= len(o):
            return
        t = o[k]
        r = CL.resto(t)
        falsa.icono = IC_PAUSA if CL.corre(t) else IC_PLAY
        falsa.nombre, falsa.valor = t["nombre"], CL.hms_arriba(r)
        sin_empezar = not CL.corre(t) and r >= t["total"]
        falsa.apagado = not CL.corre(t) and 0 < r < t["total"]          # en pausa a medias: gris
        frac = 0 if sin_empezar or not t["total"] else r / t["total"]
        DM.Deslizador._pildora(falsa, cr, w, h, frac, d.a(), 0)
    return Dib(34, f)


def chip(minutos):
    def f(cr, w, h, d):
        a, p = d.a(), d.p()
        DM.redondo(cr, 1, 2, w - 2, h - 4, (h - 4) / 2)
        cr.set_source_rgba(1, 1, 1, .08 + .04 * a + .06 * p); cr.fill()
        DM.redondo(cr, 1.5, 2.5, w - 3, h - 5, (h - 5) / 2)
        cr.set_source_rgba(*DM.mezcla(DM.ARENA, DM.NAR, a), .14 + .5 * a); cr.set_line_width(1); cr.stroke()
        DM.texto(cr, f"{minutos}′", w / 2, h / 2, 12.5, 600, DM.mezcla(DM.CREMA, DM.NAR2, a), "c")
    return Dib(32, f)


def guardado(k):
    """chip de un temporizador guardado: nombre + tiempo (como los RAPIDOS, mas ancho)"""
    def f(cr, w, h, d):
        g = E.get("guardados", [])
        if k >= len(g):
            return
        x = g[k]
        a, p = d.a(), d.p()
        DM.redondo(cr, 1, 2, w - 2, h - 4, (h - 4) / 2)
        cr.set_source_rgba(1, 1, 1, .08 + .04 * a + .06 * p); cr.fill()
        DM.redondo(cr, 1.5, 2.5, w - 3, h - 5, (h - 5) / 2)
        cr.set_source_rgba(*DM.mezcla(DM.ARENA, DM.NAR, a), .14 + .5 * a); cr.set_line_width(1); cr.stroke()
        t = CL.corto(x["total"])
        if x.get("nombre"):
            wt = DM.texto(cr, t, w - 12, h / 2, 12, 600, DM.mezcla(DM.NAR2, DM.CREMA, a), "r")
            DM.texto(cr, x["nombre"], 12, h / 2, 12.5, 600, DM.mezcla(DM.CREMA, DM.NAR2, a), ancho=w - 30 - wt)
        else:
            DM.texto(cr, t, w / 2, h / 2, 12.5, 600, DM.mezcla(DM.CREMA, DM.NAR2, a), "c")
    return Dib(32, f)


def boton(fn_estado):
    """boton redondo del menu de BATERIA. fn_estado() -> (icono, rotulo, principal, activo)"""
    def f(cr, w, h, d):
        cp, txt, oro, activo = fn_estado()
        a, p = d.a() if activo else 0.0, d.p() if activo else 0.0
        cx, cy = w / 2, 30
        r = 24 - 1.5 * p
        lum = 1.0 if oro and activo else a
        if lum > 0.01:
            DM.halo(cr, cx, cy, r * .55, DM.NAR, .30 * lum + .15 * p)
        if p > 0.01:
            cr.arc(cx, cy, r - .5, 0, 2 * math.pi); cr.set_source_rgba(*DM.NAR, .22 * p); cr.fill()
        cr.arc(cx, cy, r - .5, 0, 2 * math.pi)
        cr.set_source_rgba(*DM.mezcla(DM.ARENA, DM.NAR, lum), (.22 + .68 * lum) * (1 if activo else .5))
        cr.set_line_width(1 + .2 * lum); cr.stroke()
        DM.icono(cr, cp, cx, cy, 20 - 1.2 * p, DM.mezcla(DM.ARENA, DM.NAR2, lum), alpha=1 if activo else .35)
        DM.rotulo(cr, txt, cx, 70, 8.5, DM.mezcla(DM.ARENA_SEC, DM.CREMA, lum), align="c", espacio=1.4,
                  alpha=1 if activo else .4)
    return Dib(82, f)


def seccion(t):
    return Dib(22, lambda cr, w, h, d: DM.rotulo(cr, t, DM.PAD, h / 2, 9, DM.ARENA_SEC, espacio=2.4))


def fila_botones(defs):
    row = hbox(2)
    row.set_homogeneous(True)
    for est, act in defs:
        row.pack_start(m.item(boton(est), act), True, True, 0)
    return row


# ---------------- acciones ----------------
def _crono_marcha(e):
    CL.crono_alternar(e)


def _crono_vuelta(e):
    CL.crono_vuelta(e)


def _crono_reset(e):
    CL.crono_reiniciar(e)


def _sobre_principal(fn):
    def f(e):
        t = CL.principal(e)
        if t:
            fn(e, t)
    return f


def _elegir(k):
    def f(e):
        o = [t for t in e["temps"] if CL.principal(e) is None or t["id"] != CL.principal(e)["id"]]
        if k < len(o):
            e["sel"] = o[k]["id"]
    return f


def _borrar_otro(k):
    def f(e):
        p = CL.principal(e)
        o = [t for t in e["temps"] if p is None or t["id"] != p["id"]]
        if k < len(o):
            CL.borrar(e, o[k]["id"])
    return f


def _lanzar_guardado(k):
    def f(e):
        g = e.get("guardados", [])
        if k < len(g):
            CL.nuevo(e, g[k]["total"], g[k].get("nombre"))
            CL.recordar(e, g[k]["total"], g[k].get("nombre"))      # sube al principio
    return f


def _olvidar(k):
    def f(e):
        CL.olvidar(e, k)
    return f


def _rapido(minutos):
    def f(e):
        CL.nuevo(e, minutos * 60)
    return f


# ---------------- selector de tiempo (NUEVO) ----------------
# Se escribe directamente: cifras = tiempo, letras = nombre. Tolera "12" (12 min), "130" (1:30),
# "1:30", "1h20", "25m", "90s", "12 pasta"... La rueda sobre horas/min/seg ajusta cada campo.
IC_X, IC_BORRAR = 0xe4f8, 0xe0ae
P = {"activo": False, "crudo": "", "nombre": "", "en_nombre": False, "rueda": False}
_COLS = {}                       # campo -> (x0, x1) en coordenadas logicas del dibujo


def segundos():
    import re
    c = P["crudo"].lower().replace(",", ".")
    if not c:
        return 0
    if re.search(r"[hms]", c):
        tot, ult = 0.0, None
        for num, uni in re.findall(r"(\d+(?:\.\d+)?)([hms]?)", c):
            v = float(num)
            uni = uni or {"h": "m", "m": "s"}.get(ult, "m")
            tot += v * {"h": 3600, "m": 60, "s": 1}[uni]
            ult = uni
        return int(tot)
    if ":" in c:
        a = [int(float(x)) if x else 0 for x in c.split(":")][-3:]
        a = [0] * (3 - len(a)) + a if len(a) == 3 else [0] + a
        return a[0] * 3600 + a[1] * 60 + a[2]
    d = c.replace(".", "")
    if len(d) <= 2:
        return int(d) * 60                       # "5", "25" = minutos
    d = d[-6:].rjust(6, "0")                     # "130" = 1:30, "1230" = 12:30, "13000" = 1:30:00
    return int(d[:2]) * 3600 + int(d[2:4]) * 60 + int(d[4:])


def poner_segundos(x):
    x = max(0, min(99 * 3600 + 59 * 60 + 59, int(x)))
    P["crudo"] = f"{x // 3600}:{x % 3600 // 60:02d}:{x % 60:02d}"
    P["rueda"] = True


def pinta_selector(cr, w, h, d):
    x = segundos()
    campos = (x // 3600, x % 3600 // 60, x % 60)
    H = 46
    ancho_c = DM.ancho_num("00", H)
    ancho_p = DM.ancho_num(":", H)
    total = 3 * ancho_c + 2 * ancho_p + 2 * 10
    x0 = (w - total) / 2
    vivo = False
    for i, (v, nom) in enumerate(zip(campos, ("HORAS", "MIN", "SEG"))):
        vivo = vivo or v > 0
        cx = x0 + ancho_c / 2
        _COLS[i] = (x0 - 5, x0 + ancho_c + 5)
        DM.numero(cr, f"{v:02d}", cx, 2, H, align="c", alpha=1 if vivo or (x > 0 and i == 2) else .30)
        DM.rotulo(cr, nom, cx, H + 16, 8.5, DM.ARENA_SEC, align="c", espacio=1.8, alpha=.8)
        x0 += ancho_c + 10
        if i < 2:
            DM.numero(cr, ":", x0 + ancho_p / 2, 2, H, align="c", alpha=.45)
            x0 += ancho_p + 10


def pinta_nombre(cr, w, h, d):
    """campo de cristal como el fondo de las pildoras (vacio, sin oro)"""
    DM.redondo(cr, 0, 0, w, h, h / 2); cr.set_source_rgba(1, 1, 1, .08); cr.fill()
    escribe = P["en_nombre"]
    DM.redondo(cr, .5, .5, w - 1, h - 1, h / 2 - .5)
    cr.set_source_rgba(*(DM.NAR if escribe else DM.ARENA), .60 if escribe else .14); cr.set_line_width(1); cr.stroke()
    DM.icono(cr, 0xe2b2, h * .58, h / 2, h * .46, DM.NAR2 if escribe else DM.ARENA)
    if P["nombre"]:
        lay_w = DM.texto(cr, P["nombre"], h * 1.05, h / 2, 13.5, 600, DM.CREMA)
        if escribe and int(time.time() * 2) % 2 == 0:            # cursor
            cr.rectangle(h * 1.05 + lay_w + 2, h / 2 - 8, 1.5, 16); cr.set_source_rgb(*DM.NAR2); cr.fill()
    else:
        DM.texto(cr, "Nombre (opcional) · escríbelo detrás del tiempo", h * 1.05, h / 2, 12.5, 500, DM.ARENA_SEC, alpha=.7)


def pinta_ayuda(cr, w, h, d):
    DM.rotulo(cr, "TECLEA  25  ·  1:30  ·  1H20  ·  12 PASTA", w / 2, 8, 8.5, DM.ARENA_SEC, align="c", espacio=1.6, alpha=.75)
    DM.rotulo(cr, "RUEDA SOBRE LAS CIFRAS PARA AJUSTAR", w / 2, 24, 8.5, DM.ARENA_SEC, align="c", espacio=1.6, alpha=.55)


selector = Dib(78, pinta_selector)
selector.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)


def _rueda(w, e):
    k = DM.SCALE * TAM
    x = e.x / k
    col = next((i for i, (a, b) in _COLS.items() if a <= x <= b), None)
    if col is None:
        return True
    if e.direction == Gdk.ScrollDirection.SMOOTH:
        _ok, _dx, dy = e.get_scroll_deltas()
        paso = -1 if dy > 0 else 1 if dy < 0 else 0
    else:
        paso = 1 if e.direction == Gdk.ScrollDirection.UP else -1 if e.direction == Gdk.ScrollDirection.DOWN else 0
    if paso:
        poner_segundos(segundos() + paso * (3600, 60, 1)[col])
        selector.queue_draw()
        m.queue_draw()
    return True


selector.connect("scroll-event", _rueda)


def abrir_selector():
    P.update(activo=True, crudo="", nombre="", en_nombre=False, rueda=False)
    refrescar(forzar=True)


def cerrar_selector():
    P["activo"] = False
    refrescar(forzar=True)
    return True


def iniciar_nuevo():
    x = segundos()
    if x <= 0:
        return
    e = CL.cargar()
    nombre = P["nombre"].strip()[:20] or None
    CL.nuevo(e, x, nombre)
    CL.recordar(e, x, nombre)
    e["vista"] = "temp"
    CL.guardar(e)
    P["activo"] = False
    refrescar()


def tecla(w, e):
    """con el selector abierto, el teclado escribe; si no, la navegacion normal del menu"""
    if not P["activo"]:
        return m.on_key(w, e)
    k = e.keyval
    if k == Gdk.KEY_Escape:
        return cerrar_selector()
    if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
        iniciar_nuevo()
        return True
    if k == Gdk.KEY_BackSpace:
        if P["en_nombre"] and P["nombre"]:
            P["nombre"] = P["nombre"][:-1]
        elif P["en_nombre"]:
            P["en_nombre"] = False
        else:
            P["crudo"] = "" if P["rueda"] else P["crudo"][:-1]
            P["rueda"] = False
        m.queue_draw()
        return True
    if k in (Gdk.KEY_Up, Gdk.KEY_Down):
        poner_segundos(segundos() + (60 if k == Gdk.KEY_Up else -60))
        m.queue_draw()
        return True
    u = Gdk.keyval_to_unicode(k)
    if not u:
        return True
    c = chr(u)
    if P["en_nombre"]:
        if len(P["nombre"]) < 20 and (c.isprintable()):
            P["nombre"] += c
    elif c.isdigit() or c in ":.,":
        if P["rueda"]:                      # tras la rueda, escribir empieza de nuevo
            P["crudo"], P["rueda"] = "", False
        if len(P["crudo"]) < 10:
            P["crudo"] += c
    elif c.lower() in "hms" and P["crudo"][-1:].isdigit():
        P["crudo"] += c.lower()             # unidad pegada a la cifra: 1h20, 25m, 90s
    elif c == " ":
        if P["crudo"]:
            P["en_nombre"] = True
    elif c.isprintable():
        P["en_nombre"] = True
        P["nombre"] += c
    m.queue_draw()
    return True


m.disconnect_by_func(m.on_key)                 # el teclado pasa primero por el selector
m.connect("key-press-event", tecla)


# ---------------- montaje ----------------
def raya():
    return Dib(9, lambda cr, w, h, d: DM.horizonte(cr, 0, w, 4))


B = m.body
B.set_spacing(S(10))
tabs = hbox(0)
tabs.set_homogeneous(True)
tabs.pack_start(m.item(pestana(0, "CRONÓMETRO"), ir("crono")), True, True, 0)
tabs.pack_start(m.item(pestana(1, "TEMPORIZADORES"), ir("temp")), True, True, 0)
B.pack_start(tabs, False, False, 0)
B.pack_start(raya(), False, False, 0)

heroe_c = Dib(56, pinta_heroe)              # cronometro: sin barra
heroe_t = Dib(74, pinta_heroe)

VC = vbox(12)
VC.pack_start(heroe_c, False, False, 0)
sec_v, sep_v = seccion("VUELTAS"), raya()
VC.pack_start(raya(), False, False, 0)
VC.pack_start(sec_v, False, False, 0)
filas_v = [vuelta(k) for k in range(NV)]
for f in filas_v:
    VC.pack_start(f, False, False, 0)
VC.pack_start(sep_v, False, False, 0)
VC.pack_start(fila_botones([
    (lambda: (IC_BANDERA, "VUELTA", False, CL.crono_corre(E)), accion(_crono_vuelta)),
    (lambda: (IC_PAUSA, "PAUSA", True, True) if CL.crono_corre(E) else
             (IC_PLAY, "SEGUIR" if CL.crono_t(E) > 0 else "INICIAR", True, True), accion(_crono_marcha)),
    (lambda: (IC_RESET, "REINICIAR", False, CL.crono_t(E) > 0), accion(_crono_reset)),
]), False, False, 0)

VT = vbox(12)
VT.pack_start(m.item(heroe_t, accion(_sobre_principal(lambda e, t: CL.alternar(t))),
                     secundaria=lambda *a: accion(_sobre_principal(lambda e, t: CL.borrar(e, t["id"])))()),
              False, False, 0)
VT.pack_start(raya(), False, False, 0)
sec_t, sep_t = seccion("EN LA LISTA"), raya()
VT.pack_start(sec_t, False, False, 0)
filas_t = []
for k in range(NT):
    it = m.item(pildora(k), accion(_elegir(k)), secundaria=lambda *a, k=k: accion(_borrar_otro(k))())
    filas_t.append(it)
    VT.pack_start(it, False, False, 0)
VT.pack_start(sep_t, False, False, 0)
sec_g = seccion("GUARDADOS")
VT.pack_start(sec_g, False, False, 0)
filas_g, chips_g = [], []
for fila in range(2):
    hb = hbox(8)
    hb.set_homogeneous(True)
    for c in range(3):
        k = fila * 3 + c
        it = m.item(guardado(k), accion(_lanzar_guardado(k)), secundaria=lambda *a, k=k: accion(_olvidar(k))())
        chips_g.append(it)
        hb.pack_start(it, True, True, 0)
    filas_g.append(hb)
    VT.pack_start(hb, False, False, 0)
VT.pack_start(seccion("RÁPIDOS"), False, False, 0)
chips = hbox(8)
chips.set_homogeneous(True)
for mins in CL.RAPIDOS:
    chips.pack_start(m.item(chip(mins), accion(_rapido(mins))), True, True, 0)
VT.pack_start(chips, False, False, 0)
VT.pack_start(raya(), False, False, 0)


def _est_marcha():
    t = CL.principal(E)
    if t is None:
        return IC_PLAY, "INICIAR", True, False
    if CL.corre(t):
        return IC_PAUSA, "PAUSA", True, True
    return IC_PLAY, "SEGUIR" if 0 < CL.resto(t) < t["total"] else "INICIAR", True, True


VT.pack_start(fila_botones([
    (lambda: (IC_RESET, "REINICIAR", False, (lambda t: t is not None and (CL.corre(t) or CL.resto(t) < t["total"]))(CL.principal(E))),
     accion(_sobre_principal(lambda e, t: CL.reiniciar(t)))),
    (_est_marcha, accion(_sobre_principal(lambda e, t: CL.alternar(t)))),
    (lambda: (IC_MAS, "NUEVO", False, True), abrir_selector),
]), False, False, 0)

VN = vbox(12)
VN.pack_start(seccion("NUEVO TEMPORIZADOR"), False, False, 0)
VN.pack_start(selector, False, False, 0)
VN.pack_start(Dib(40, pinta_nombre), False, False, 0)
VN.pack_start(Dib(32, pinta_ayuda), False, False, 0)
VN.pack_start(raya(), False, False, 0)
VN.pack_start(fila_botones([
    (lambda: (IC_X, "CANCELAR", False, True), cerrar_selector),
    (lambda: (IC_PLAY, "INICIAR", True, segundos() > 0), iniciar_nuevo),
    (lambda: (IC_BORRAR, "BORRAR", False, bool(P["crudo"] or P["nombre"])),
     lambda: (P.update(crudo="", nombre="", en_nombre=False, rueda=False), m.queue_draw())),
]), False, False, 0)

for v in (VC, VT, VN):
    v.set_no_show_all(True)
    B.pack_start(v, False, False, 0)

_forma = [None]


def refrescar(forzar=False):
    """cada tic: repinta lo que cuenta; si cambia la forma (vista, vueltas, cuantos temporizadores,
    selector) enseña/oculta filas y ajusta el alto de la ventana"""
    global E
    if m.closing:
        return False
    if not forzar:
        E = CL.cargar()
    nv = min(NV, len(E["crono"]["vueltas"]))
    nt = min(NT, len(otros()))
    vista = "crono" if E["vista"] == "crono" else ("nuevo" if P["activo"] else "temp")
    ng = min(CL.MAX_GUARDADOS, len(E.get("guardados", [])))
    forma = (vista, nv, nt, ng)
    if forma != _forma[0]:
        _forma[0] = forma
        ver = {"crono": VC, "temp": VT, "nuevo": VN}[vista]
        for v in (VC, VT, VN):
            if v is not ver:
                v.hide()
        ver.set_no_show_all(False)                 # show_all no entra en una caja no_show_all
        ver.show_all()
        ver.set_no_show_all(True)                  # y que el show_all de go() no la toque
        for k, f in enumerate(filas_v):
            f.set_visible(k < nv)
        sec_v.set_visible(nv > 0)
        sep_v.set_visible(nv > 0)
        for k, f in enumerate(filas_t):
            f.set_visible(k < nt)
        sec_t.set_visible(nt > 0)
        sec_g.set_visible(ng > 0)
        for k, it in enumerate(chips_g):
            it.set_visible(True)                   # hueco fijo: la fila se reparte en 3 aunque haya menos
            it.set_opacity(1 if k < ng else 0)
            it.set_sensitive(k < ng)
        for i, hb in enumerate(filas_g):
            hb.set_visible(ng > i * 3)
        sep_t.set_visible(nt > 0)
        m.set_sel(-1)                              # sin seleccion heredada de otra vista
        m.resize(m.width, 1)
    m.queue_draw()
    return True


_vivo = [True]
m.connect("destroy", lambda *a: _vivo.__setitem__(0, False))


def tic():
    if not _vivo[0] or m.closing:
        return False
    refrescar()
    _prog()
    return False


def _prog():
    """centesimas mientras corre el cronometro a la vista; si no, 4 veces por segundo"""
    rapido = E["vista"] == "crono" and CL.crono_corre(E)
    GLib.timeout_add(40 if rapido else 250, tic)


if os.environ.get("CRONO_SELECTOR"):           # pruebas: abrir ya con el selector y algo tecleado
    P.update(activo=True, crudo=os.environ["CRONO_SELECTOR"].split("|")[0],
             nombre=(os.environ["CRONO_SELECTOR"].split("|") + [""])[1],
             en_nombre=len(os.environ["CRONO_SELECTOR"].split("|")) > 1)
if E.get("nuevo"):                             # rofi "Temporizador": directo al selector
    P["activo"] = True
    E["nuevo"] = False
    CL.guardar(E)
refrescar(forzar=True)
_prog()
m.go()
