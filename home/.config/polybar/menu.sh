#!/bin/bash
# Abre/cierra un desplegable: wifi | bt | power | vol
# Rapido: se lo pide al servidor residente (menud.py). Si no esta, arranca el script suelto.
D=@HOME@/.config/polybar
PIDF=/tmp/menud.pid; FIFO=/tmp/menud.fifo
if [ -p "$FIFO" ] && [ -r "$PIDF" ] && grep -qa menud.py "/proc/$(cat $PIDF)/cmdline" 2>/dev/null; then
  echo "$1" > "$FIFO"; exit 0
fi
case "$1" in
  wifi) exec $D/wifi-menu.py ;; bt) exec $D/bt-menu.py ;;
  power) exec $D/power-menu.py ;; vol) exec $D/vol-mixer.py ;; avisos) exec $D/avisos-menu.py ;;
  portapapeles) exec $D/portapapeles-menu.py ;; crono) exec $D/crono-menu.py ;;
esac
