#!/usr/bin/env python3
"""Bateria estilo macOS para polybar: porcentaje en texto (T1) + un unico
glifo de bateria horizontal (T9 = Phosphor Regular). Sin superposiciones.
Blanco normal, naranja = cargando (unico indicador de carga), rojo <= 20%."""

import glob
BAT = (sorted(glob.glob("/sys/class/power_supply/BAT*")) or ["/sys/class/power_supply/BAT0"])[0]

# paleta oscura siempre; tinte.sh la cambia a clara si hace falta
import re
T = {"FG": "#fcf2d9"}
try:
    T.update(re.findall(r'^(\w+)="([^"]*)"', open("@HOME@/.config/polybar/tema-%s.sh" % "oscuro").read(), re.M))
except OSError:
    pass
FG = T["FG"]

# Phosphor Regular: bateria llena .. vacia
LEVELS = [(88, "\ue0c0"), (63, "\ue0c2"), (38, "\ue0c6"), (13, "\ue0c4"), (0, "\ue0be")]


def read(name):
    try:
        with open(f"{BAT}/{name}") as f:
            return f.read().strip()
    except OSError:
        return ""


cap = int(read("capacity") or 0)
status = read("status")
charging = status in ("Charging", "Full") or (status == "Not charging" and cap >= 95)

if charging:
    color = "#ff6a00"
elif cap <= 20:
    color = "#ff453a"
else:
    color = FG

glyph = next(g for lim, g in LEVELS if cap >= lim)

print("%{A1:@HOME@/.config/polybar/power-menu.sh:}"
      f"%{{O12}}%{{T1}}%{{F{FG}}}{cap}%%{{F-}}%{{T-}}"
      f"%{{O5}}%{{T9}}%{{F{color}}}{glyph}%{{F-}}%{{T-}}%{{O16}}%{{A}}")
