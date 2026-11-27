#!/bin/sh
# Alt+Tab: avisa al selector residente (switcher.py --daemon) con una señal.
# En shell en vez de Python: ~1 ms en lugar de ~30 ms por pulsacion.
# Uso: alt-tab.sh [next|prev]
P=/tmp/switcher.pid
if { read pid < "$P" || [ -n "$pid" ]; } 2>/dev/null && grep -qa switcher.py "/proc/$pid/cmdline" 2>/dev/null; then
  [ "$1" = prev ] && exec kill -USR2 "$pid"
  exec kill -USR1 "$pid"
fi
exec @HOME@/.config/polybar/switcher.py "${1:-next}"
