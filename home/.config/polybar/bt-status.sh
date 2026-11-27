#!/bin/bash
# Bluetooth (Phosphor Regular, T9): apagado = tachado gris, encendido = blanco,
# dispositivo conectado = icono "conectado" en naranja.
# Proceso fijo: solo consulta bluetoothctl cuando BlueZ avisa de un cambio
# (encendido, conexion, adaptador que aparece/desaparece) y, por si acaso, cada 60 s.
. @HOME@/.config/polybar/tema-oscuro.sh
D="@HOME@/.config/polybar"
. @HOME@/.config/polybar/dunebarra.sh   # iconos estilo macOS (fuente DuneBarra, T12)
BT=$DB_BT; BT_CON=$DB_BT; BT_OFF=$DB_BT

status() {
  local I C o
  if bluetoothctl show 2>/dev/null | grep -q "Powered: yes"; then
    if bluetoothctl devices Connected 2>/dev/null | grep -q Device; then I=$BT_CON; C="$ACCENT"; else I=$BT; C="$FG"; fi
  else
    I=$BT_OFF; C="$OFF"
  fi
  o="%{A1:$D/bt-menu.sh:}%{O10}%{F$C}%{T12}$I%{T-}%{F-}%{O8}%{A}"
  [ "$o" != "$prev" ] && { prev=$o; echo "$o"; }
}

if [ "$1" = "once" ]; then status; exit; fi

trap 'pkill -P $$' EXIT
abrir() {
  exec {ev}< <(gdbus monitor --system --dest org.bluez 2>/dev/null \
    | grep --line-buffered -E "Powered|Connected|InterfacesAdded|InterfacesRemoved|owned|owner")
}
exec {espera}<> <(:)
prev=""
status
abrir
while :; do
  read -t 60 -u "$ev" _; rc=$?
  if [ $rc -eq 0 ]; then
    while read -t 0.25 -u "$ev" _; do :; done   # rafaga de avisos -> un solo repintado
  elif [ $rc -le 128 ]; then                     # el monitor murio: reabrir sin quemar CPU
    exec {ev}<&-
    read -t 5 -u "$espera" _
    abrir
  fi
  status
done
