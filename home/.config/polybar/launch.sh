#!/bin/bash
killall -q polybar
pkill -f wifi-status.sh
pkill -f vol-status.sh
pkill -f polybar/tinte.sh
pkill -f polybar/bucle.sh
pkill -f polybar/ws.sh
pkill -f polybar/fecha.sh
pkill -f polybar/bt-status.sh
pkill -f polybar/bateria.sh
pkill -f polybar/crono-status.py
export LC_TIME=es_ES.UTF-8
# Fondo adaptativo (barfondo.py): va DEBAJO de polybar, por eso se lanza antes
if [ -r /tmp/barfondo.pid ] && grep -qa barfondo.py "/proc/$(cat /tmp/barfondo.pid)/cmdline" 2>/dev/null; then
  kill "$(cat /tmp/barfondo.pid)"
fi
setsid @HOME@/.config/polybar/barfondo.py >/dev/null 2>&1 &
for i in 1 2 3 4 5 6 7 8 9 10; do xdotool search --classname barfondo >/dev/null 2>&1 && break; sleep 0.1; done
echo oscuro > /tmp/barra-tema   # barfondo.py lo cambia a claro/oscuro y avisa a los scripts

polybar main &
# Agenda precargada y oculta (se abre al instante desde la fecha)
PIDF=/tmp/agenda-daemon.pid
if ! { [ -r "$PIDF" ] && grep -qa agenda.py "/proc/$(cat $PIDF)/cmdline" 2>/dev/null; }; then
  setsid @HOME@/.config/polybar/agenda.py --hidden >/dev/null 2>&1 &
fi
# Servidor de desplegables precargado (wifi, bt, bateria, volumen)
if ! { [ -r /tmp/menud.pid ] && grep -qa menud.py "/proc/$(cat /tmp/menud.pid)/cmdline" 2>/dev/null; }; then
  setsid @HOME@/.config/polybar/menud.py >/tmp/menud.log 2>&1 &
fi
