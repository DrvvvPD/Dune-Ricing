#!/bin/bash
# Bateria estilo macOS (sustituye a battery.py): porcentaje en texto (T1) +
# glifo de bateria horizontal (T9 = Phosphor Regular).
# Blanco (FG) descargando, oro = cargando (unico indicador de carga), rojo <= 20 %.
# Proceso fijo sin forks: lee /sys con read; se repinta al avisar upower
# (enchufar/desenchufar, cambio de nivel) y como mucho cada 30 s.
BAT=$(ls -d /sys/class/power_supply/BAT* 2>/dev/null | head -1); BAT=${BAT:-/sys/class/power_supply/BAT0}
. @HOME@/.config/polybar/tema-oscuro.sh
. @HOME@/.config/polybar/dunebarra.sh   # iconos estilo macOS (fuente DuneBarra, T12)
# Phosphor Regular: bateria llena .. vacia
G100=$''; G75=$''; G50=$''; G25=$''; G0=$''

status() {
  local cap=0 st="" color g o
  read -r cap < "$BAT/capacity" 2>/dev/null
  read -r st < "$BAT/status" 2>/dev/null
  cap=${cap:-0}
  if [ "$st" = Charging ] || [ "$st" = Full ] || { [ "$st" = "Not charging" ] && [ "$cap" -ge 95 ]; }; then
    color="#faac49"   # oro Dune (maqueta colores 4)
  elif [ "$cap" -le 20 ]; then
    color="#ff453a"
  else
    color="$FG"       # descargando: blanco (crema, como el resto de iconos)
  fi
  [ "$cap" -gt 100 ] && cap=100
  g="${DB_BATNIV[cap]}%{O-$DB_ADV_BATCONT}%{F#000000}${DB_BATNUM[cap]}"
  o="%{A1:@HOME@/.config/polybar/power-menu.sh:}%{O7}%{T12}%{F$OFF}$DB_BATCONT%{O-$DB_ADV_BATCONT}%{F$color}$g%{F-}%{T-}%{O16}%{A}"
  [ "$o" != "$prev" ] && { prev=$o; echo "$o"; }
}

if [ "$1" = "once" ]; then status; exit; fi

trap 'pkill -P $$' EXIT
abrir() { exec {ev}< <(upower --monitor 2>/dev/null); }
exec {espera}<> <(:)
prev=""
status
abrir
while :; do
  read -t 30 -u "$ev" _; rc=$?
  if [ $rc -eq 0 ]; then
    while read -t 0.25 -u "$ev" _; do :; done
  elif [ $rc -le 128 ]; then                     # upower murio: reabrir sin quemar CPU
    exec {ev}<&-
    read -t 5 -u "$espera" _
    abrir
  fi
  status
done
