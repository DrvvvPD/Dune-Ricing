#!/usr/bin/env python3
import os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *

single_instance("power-menu")
m = DropMenu("power-menu", 390)

import math
import dunemenu as DM
import datos


def hm(minutos):
    return f"{minutos // 60}:{minutos % 60:02d}"

B = {}

def leer(r):
    """Calcula lo que muestra la cabecera a partir del uevent de la bateria."""
    B.clear()
    cap, st = r.get("capacity", ""), r.get("status", "")
    if not cap:
        return
    try:
        en, pw, full = int(r.get("energy_now")), int(r.get("power_now")), int(r.get("energy_full"))
        queda = int(en / pw * 60) if st == "Discharging" else int((full - en) / pw * 60) if st == "Charging" else None
    except (TypeError, ValueError, ZeroDivisionError):
        queda = None
    if st == "Discharging":
        der = f"QUEDAN {hm(queda)}" if queda else "DESCARGANDO"
    elif st == "Charging":
        der = f"LLENA EN {hm(queda)}" if queda else "CARGANDO"
    else:
        der = {"Full": "COMPLETA", "Not charging": "CONECTADA"}.get(st, st.upper())
    B.update(c=int(cap), st=st, der=der, baja=int(cap) <= 15 and st == "Discharging")

leer(datos.CACHE.get("bat") or datos.bateria())     # al instante con lo precargado
cap = B.get("c")
if cap is not None:
    def heroe(cr, w, h, d):
        c, st, der, baja = B["c"], B["st"], B["der"], B["baja"]
        x = DM.PAD
        ws = DM.numero(cr, str(c), x, 4, 40)
        DM.rotulo(cr, "%", x + ws + 7, 36)
        DM.rotulo(cr, der, w - DM.PAD, 36, color=DM.NAR2 if st == "Charging" else (DM.ROJO if baja else DM.ARENA_SEC),
                  align="r")
        DM.barra_bateria(cr, DM.PAD, w - DM.PAD, 62, c / 100, baja)
    cab = DM.Dibujo(70, heroe)
    m.body.pack_start(DM.cabecera("BATERÍA"), False, False, 0)
    m.body.pack_start(cab, False, False, 0)
    m.body.pack_start(DM.separador(), False, False, 0)

    def fresco(r):
        if not m.closing:
            leer(r)
            if B:
                cab.queue_draw()
        return False
    datos.refrescar(datos.bateria, fresco)          # y el dato actual en cuanto el kernel responda

# ---- brillo de la pantalla (logind SetBrightness: sin root ni contraseña) ----
import glob
BL = (sorted(glob.glob("/sys/class/backlight/*")) or ["/sys/class/backlight/intel_backlight"])[0]
def _leer(n):
    try:
        return int(open(f"{BL}/{n}").read())
    except (OSError, ValueError):
        return None
BMAX = _leer("max_brightness")
if BMAX:
    import time
    from gi.repository import GLib
    BR = {"v": round((_leer("brightness") or 0) * 100 / BMAX), "pend": None, "t": 0.0}
    def pinta_brillo(cr, w, h, d):
        cy = h / 2
        DM.icono(cr, DM.IC["sol"], DM.PAD + 10, cy, 15, DM.NAR2)
        DM.texto(cr, "Brillo", DM.PAD + 32, cy, 13, 500, DM.CREMA)
        DM.numero(cr, str(BR["v"]), w - DM.PAD, cy - 6.5, 13, align="r", brillo=False)

    def aplicar():
        v = BR["pend"]; BR["pend"] = None
        if v is not None:
            raw = max(BMAX // 50, round(v * BMAX / 100))      # nunca a negro del todo (2 %)
            subprocess.Popen(["busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
                              "org.freedesktop.login1.Session", "SetBrightness", "ssu", "backlight",
                              os.path.basename(BL), str(raw)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        BR["t"] = 0
        return False
    def cambio(v):
        BR["v"] = v
        fila.queue_draw()
        if BR["pend"] is None and not BR["t"]:
            BR["t"] = 1
            GLib.timeout_add(30, aplicar)                    # como mucho ~30 cambios/s
        BR["pend"] = v
    desl = DM.Deslizador(BR["v"], cambio, "pildora", alto=34, icono=DM.IC["sol"], nombre="Brillo")
    fila = desl                                              # la pildora ya lleva icono, nombre y numero
    desl.set_margin_top(DM.S(4)); desl.set_margin_bottom(DM.S(4))
    m.body.pack_start(desl, False, False, 0)

    def seguir():
        """Teclas de brillo con el menu abierto: el deslizador se mueve solo."""
        if m.closing:
            return False
        if desl.arrastrando or BR["pend"] is not None or BR["t"]:
            return True
        raw = _leer("brightness")
        if raw is not None:
            v = round(raw * 100 / BMAX)
            if abs(v - BR["v"]) > 1:              # (lo que pone el propio deslizador redondea +-1)
                BR["v"] = v
                desl.set_value(v)
        return True
    GLib.timeout_add(300, seguir)
    m.body.pack_start(DM.separador(), False, False, 0)

opts = [
    # bloquear: un solo clic (no hay nada que perder); sin bloqueador propio -> pantalla de LightDM
    (DM.IC["lock"],  "BLOQUEAR",  ["sh", "-c", "xflock4 || dm-tool lock"]),
    (DM.IC["moon"],  "SUSPENDER", ["systemctl", "suspend"]),
    (DM.IC["out"],   "SALIR",     ["xfce4-session-logout", "--logout"]),
    (DM.IC["rest"],  "REINICIAR", ["systemctl", "reboot"]),
    (DM.IC["power"], "APAGAR",    ["systemctl", "poweroff"]),
]

def boton(cp, txt):
    """Anillo fino arena. Raton encima: se enciende en naranja con brillo (animado).
    Al apretar: el anillo se llena y encoge un poco. Primer clic: queda ARMADO, el arco
    naranja se va vaciando (tiempo para el segundo clic) y el rotulo dice OTRA VEZ."""
    def f(cr, w, h, d):
        a, p, arm = d.a(), d.p(), d.arm()
        cx, cy = w / 2, 30
        r = 24 - 1.5 * p
        if a > 0.01:
            DM.halo(cr, cx, cy, r * .55, DM.NAR, .30 * a + .15 * p)
        if p > 0.01:
            cr.arc(cx, cy, r - .5, 0, 2 * math.pi)
            cr.set_source_rgba(*DM.NAR, .22 * p)
            cr.fill()
        cr.arc(cx, cy, r - .5, 0, 2 * math.pi)
        cr.set_source_rgba(*DM.mezcla(DM.ARENA, DM.NAR, a), .22 + .68 * a)
        cr.set_line_width(1 + .2 * a)
        cr.stroke()
        if arm > 0.005:                               # cuenta atras del doble clic
            cr.arc(cx, cy, r + 3.5, -math.pi / 2, -math.pi / 2 + 2 * math.pi * arm)
            cr.set_source_rgba(*DM.NAR2, .95)
            cr.set_line_width(2)
            cr.set_line_cap(1)
            cr.stroke()
        DM.icono(cr, cp, cx, cy, 20 - 1.2 * p, DM.mezcla(DM.ARENA, DM.NAR2, max(a, arm)))
        if arm > 0.005:
            DM.rotulo(cr, "OTRA VEZ", cx, 70, 8.5, DM.NAR2, align="c", espacio=1.4)
        else:
            DM.rotulo(cr, txt, cx, 70, 8.5, DM.mezcla(DM.ARENA_SEC, DM.CREMA, a), align="c", espacio=1.4)
    return DM.Dibujo(82, f)

row = hbox(2)
row.set_homogeneous(True)
for cp, txt, cmd in opts:
    row.pack_start(m.item(boton(cp, txt), lambda cmd=cmd: m.finish_with(lambda: subprocess.run(cmd)),
                          double=txt != "BLOQUEAR"), True, True, 0)
m.body.pack_start(row, False, False, 0)

m.go()
