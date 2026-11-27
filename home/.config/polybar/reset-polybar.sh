#!/bin/bash
# Reinicia la barra (polybar + fondo adaptativo + menus) desde rofi: "Reset PolyBar".
# Util cuando la barra sigue pintando pero deja de responder a los clics.
setsid bash @HOME@/.config/polybar/launch.sh >/dev/null 2>&1 < /dev/null &
