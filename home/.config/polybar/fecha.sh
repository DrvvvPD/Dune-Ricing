#!/bin/bash
# Fecha de la barra. Proceso fijo que se repinta justo al cambiar el minuto,
# sin lanzar ningun proceso (date/sleep -> printf %()T y read -t, integrados).
# Espera como mucho 10 s seguidos: tras suspender, la hora se corrige en <=10 s.
dias=(dom lun mar mié jue vie sáb)
meses=(ene feb mar abr may jun jul ago sep oct nov dic)
. @HOME@/.config/polybar/tema-oscuro.sh

pinta() {
  local t
  printf -v t '%(%w %d %m %H:%M)T' "$1"
  t=($t)
  echo "%{F$FG}%{T5}${dias[t[0]]} $((10#${t[1]})) ${meses[$((10#${t[2]}-1))]}   ${t[3]}%{T-}%{F-}"
}

if [ "$1" = "once" ]; then pinta -1; exit; fi

exec {espera}<> <(:)      # tuberia que nunca trae datos: read -t = dormir sin fork
prev=""
while :; do
  us=${EPOCHREALTIME/[.,]/}
  min=$(( us / 60000000 ))
  if [ "$min" != "$prev" ]; then
    prev=$min
    pinta $(( us / 1000000 ))
  fi
  falta=$(( 60000000 - us % 60000000 + 30000 ))   # +30 ms: despertar ya en el minuto nuevo
  (( falta > 10000000 )) && falta=10000000
  printf -v s '%d.%06d' $(( falta / 1000000 )) $(( falta % 1000000 ))
  read -t "$s" -u "$espera" _
done
