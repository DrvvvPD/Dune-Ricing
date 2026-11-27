#!/bin/bash
export LC_ALL=C
D="@HOME@/.config/polybar"
PAD="%{O10}"
. @HOME@/.config/polybar/dunebarra.sh   # iconos estilo macOS (fuente DuneBarra, T12)
tema() { . @HOME@/.config/polybar/tema-oscuro.sh; }   # los scripts pintan con la paleta oscura; tinte.sh la cambia

# Phosphor Regular (T9, pixelsize 20 -> avance 20 px)
W_HIGH=$DB_WIFI3
W_MED=$DB_WIFI2
W_LOW=$DB_WIFI1
W_NONE=$DB_WIFI1
ICON_RADIO_OFF=$DB_WIFIOFF
ICON_OFFLINE=$DB_WIFI3
ADV=$DB_ADV_WIFI3

out() { echo "%{A1:$D/wifi-menu.sh:}%{O10}$1%{O6}%{A}"; }

# arcos que faltan en gris tenue (DIM) + los que hay encima en FG, como macOS
layered() { echo "%{T12}%{F$DIM}$W_HIGH%{O-$ADV}%{F$FG}$1%{F-}%{T-}"; }

signal() {
  local q
  q=$(awk 'NR>2 && $1 ~ /:$/ {gsub(/\./,"",$3); print int($3*100/70); exit}' /proc/net/wireless 2>/dev/null)
  if [ -z "$q" ] || [ "$q" -le 0 ]; then
    q=$(nmcli -t -f IN-USE,SIGNAL dev wifi list --rescan no 2>/dev/null | awk -F: '$1=="*"{print $2; exit}')
  fi
  q=${q:-0}
  [ "$q" -gt 100 ] && q=100
  echo "$q"
}

status() {
  tema
  if [ "$(nmcli radio wifi 2>/dev/null)" != "enabled" ]; then
    out "%{F$OFF}%{T12}$ICON_RADIO_OFF%{T-}%{F-}"
  elif nmcli -t -f TYPE,STATE device 2>/dev/null | grep -q '^wifi:connected$'; then
    sig=$(signal)
    if   [ "$sig" -ge 67 ]; then ic=$W_HIGH
    elif [ "$sig" -ge 40 ]; then ic=$W_MED
    elif [ "$sig" -ge 15 ]; then ic=$W_LOW
    else ic=$W_NONE; fi
    out "$(layered "$ic")"
  else
    out "%{F$DIMC}%{T12}$ICON_OFFLINE%{T-}%{F-}"
  fi
}

if [ "$1" = "once" ]; then status; exit; fi

trap 'pkill -P $$' EXIT
status
( while sleep 5; do status; done ) &
nmcli monitor 2>/dev/null | while read -r _; do status; done &
P=$!
while kill -0 $P 2>/dev/null; do wait $P; done
