#!/bin/bash
# Campana de avisos (fuente DuneBarra, T12): sola = nada nuevo; con punto oro = avisos sin ver;
# tachada gris = no molestar. La isla (escritorio/isla.py) escribe /tmp/isla-estado
# ("nuevos dnd") y despierta este script por la fifo: sin sondeos.
. @HOME@/.config/polybar/tema-oscuro.sh
. @HOME@/.config/polybar/dunebarra.sh
D=@HOME@/.config/polybar
FIFO=/tmp/isla-barra.fifo
[ -p "$FIFO" ] || mkfifo "$FIFO"
exec {f}<>"$FIFO"
prev=""
status() {
  local n=0 dnd=0 ic o
  { read -r n dnd < /tmp/isla-estado; } 2>/dev/null
  n=${n:-0}; dnd=${dnd:-0}
  if [ "$dnd" = 1 ]; then
    ic="%{F$OFF}$DB_CAMPANAOFF"
  elif [ "$n" -gt 0 ] 2>/dev/null; then
    ic="%{F$FG}$DB_CAMPANAHUECO%{O-$DB_ADV_CAMPANA}%{F$WS_ACT}$DB_CAMPANAPUNTO"
  else
    ic="%{F$FG}$DB_CAMPANA"
  fi
  o="%{A1:$D/menu.sh avisos:}%{O8}%{T12}$ic%{F-}%{T-}%{O14}%{A}"
  [ "$o" != "$prev" ] && { prev=$o; echo "$o"; }
}
status
while :; do
  read -t 60 -u "$f" _
  while read -t 0.1 -u "$f" _; do :; done     # rafaga -> un solo repintado
  status
done
