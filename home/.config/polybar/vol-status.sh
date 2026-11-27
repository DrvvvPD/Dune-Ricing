#!/bin/bash
export LC_ALL=C
D="@HOME@/.config/polybar"
PAD="%{O10}"
tema() { . @HOME@/.config/polybar/tema-oscuro.sh; }   # los scripts pintan con la paleta oscura; tinte.sh la cambia
out() { echo "%{A3:$D/vol-mute.sh:}%{A4:$D/vol-step.sh up:}%{A5:$D/vol-step.sh down:}%{O10}$1%{O8}%{A}%{A}%{A}"; }

. @HOME@/.config/polybar/dunebarra.sh   # iconos estilo macOS (fuente DuneBarra, T12)
S_HIGH=$DB_VOL2
S_LOW=$DB_VOL1
S_NONE=$DB_VOL0
S_MUTE=$DB_VOLMUTE
ADV=$DB_ADV_VOL2
# ondas que faltan en gris tenue (DIM) y las que hay encima en FG
layered() { out "%{T12}%{F$DIM}$S_HIGH%{O-$ADV}%{F$FG}$1%{F-}%{T-}"; }

status() {
  tema
  vol=$(pactl get-sink-volume @DEFAULT_SINK@ 2>/dev/null | grep -oP '\d+(?=%)' | head -1)
  vol=${vol:-0}
  if pactl get-sink-mute @DEFAULT_SINK@ 2>/dev/null | grep -qi 'yes'; then
    out "%{F$OFF}%{T12}$S_MUTE%{T-}%{F-}"
  elif [ "$vol" -ge 50 ]; then layered "$S_HIGH"
  elif [ "$vol" -ge 1 ];  then layered "$S_LOW"
  else                         layered "$S_NONE"
  fi
}

if [ "$1" = "once" ]; then status; exit; fi

trap 'pkill -P $$' EXIT
status
pactl subscribe | grep --line-buffered -E "on (sink|server)" | while read -r _; do
  status
done &
P=$!
while kill -0 $P 2>/dev/null; do wait $P; done
