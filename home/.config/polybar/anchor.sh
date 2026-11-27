#!/bin/bash
# Uso: anchor.sh ANCHO_DEL_MENU  -> imprime la X (relativa al monitor) donde centrarlo
W=${1:-300}
DX=0          # ajuste fino en píxeles (positivo = más a la derecha)
MARGEN=10

geo=$(xrandr --current | grep -oP '(primary|connected) \K[0-9]+x[0-9]+\+[0-9]+\+[0-9]+' | head -1)
mw=${geo%%x*}
rest=${geo#*+}
ox=${rest%%+*}

eval "$(xdotool getmouselocation --shell)"
cx=$(( X - ox + DX ))

min=$(( W / 2 + MARGEN ))
max=$(( mw - W / 2 - MARGEN ))
[ "$cx" -lt "$min" ] && cx=$min
[ "$cx" -gt "$max" ] && cx=$max
echo "$cx"
