#!/bin/bash
# Arranque de la barra al entrar en sesion.
# Antes: `xfce4-panel -q` a ciegas -> si el panel no estaba, se colgaba ~20 s (D-Bus) y polybar llegaba tarde.
# Ahora: polybar sale ya, y durante 20 s se cierra el panel de XFCE si aparece.
~/.config/polybar/launch.sh
for _i in $(seq 40); do
    if pgrep -x xfce4-panel >/dev/null; then
        timeout 3 xfce4-panel -q || pkill -x xfce4-panel
    fi
    sleep 0.5
done
