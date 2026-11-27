#!/bin/bash
# Pastillas de escritorios: activo dorado, con ventanas gris, vacio gris tenue.
# Paleta oscura; tinte.sh la pasa a clara cuando toca.
D=@HOME@/.config/polybar
PILL=$(cat $D/pill.txt)
render() {
  . $D/tema-oscuro.sh
  local cur n occ out="" c i
  cur=$(xprop -root _NET_CURRENT_DESKTOP | awk '{print $3}')
  n=$(xprop -root _NET_NUMBER_OF_DESKTOPS | awk '{print $3}')
  occ=" $(wmctrl -l | awk '$2>=0{print $2}' | sort -u | tr '\n' ' ') "
  for ((i=0; i<n; i++)); do
    if [ "$i" = "$cur" ]; then c=$WS_ACT
    elif [[ "$occ" == *" $i "* ]]; then c=$WS_OCC
    else c=$WS_EMPTY; fi
    out+="%{A1:wmctrl -s $i:}%{F$c}%{O5}%{T3}$PILL%{T-}%{O5}%{F-}%{A}"
  done
  prev=$(( (cur + n - 1) % n )); next=$(( (cur + 1) % n ))
  echo "%{A4:wmctrl -s $prev:}%{A5:wmctrl -s $next:}$out%{A}%{A}"
}
render
xprop -root -spy _NET_CURRENT_DESKTOP _NET_CLIENT_LIST _NET_NUMBER_OF_DESKTOPS | while read -r _; do render; done &
P=$!
trap 'kill $P 2>/dev/null' EXIT
while kill -0 $P 2>/dev/null; do wait $P; done
