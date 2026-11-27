#!/bin/bash
# Agenda residente: si ya está cargada, mostrar/ocultar al instante con una señal.
PIDF=/tmp/agenda-daemon.pid
if [ -r "$PIDF" ] && pid=$(cat "$PIDF") && grep -qa agenda.py "/proc/$pid/cmdline" 2>/dev/null; then
  exec kill -USR1 "$pid"
fi
exec @HOME@/.config/polybar/agenda.py
