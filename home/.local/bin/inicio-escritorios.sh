#!/bin/bash
# Al iniciar sesion: Firefox en el escritorio 1, terminal en el 2 y quedarse en el 3.
# Lo lanza ~/.config/autostart/inicio-escritorios.desktop

# esperar a que el gestor de ventanas este listo
for i in $(seq 60); do wmctrl -d >/dev/null 2>&1 && break; sleep 0.5; done

ES1=0; ES2=1; ES3=2     # wmctrl cuenta desde 0

# el usuario se queda en el 3 desde el principio
wmctrl -s $ES3

# ids de ventanas que ya existian (para reconocer las nuevas)
antes() { xdotool search --class "$1" 2>/dev/null | sort; }

# espera a que aparezcan ventanas nuevas de CLASE y las manda al escritorio N
mover_nuevas() {   # mover_nuevas CLASE ESCRITORIO "ids-previos" segundos
  local clase=$1 esc=$2 prev=$3 t=$4 hecho=0 w
  for i in $(seq $((t * 5))); do
    for w in $(xdotool search --onlyvisible --class "$clase" 2>/dev/null); do
      if ! grep -qx "$w" <<< "$prev"; then
        xdotool set_desktop_for_window "$w" "$esc" 2>/dev/null
        hecho=1
      fi
    done
    # firefox puede abrir varias ventanas al restaurar la sesion: seguir un poco mas
    [ $hecho = 1 ] && [ $i -gt 10 ] && break
    sleep 0.2
  done
}

P=$(antes firefox)
setsid -f firefox >/dev/null 2>&1
mover_nuevas firefox $ES1 "$P" 40 & M1=$!

P=$(antes xfce4-terminal)
setsid -f xfce4-terminal >/dev/null 2>&1
mover_nuevas xfce4-terminal $ES2 "$P" 15 & M2=$!

wait $M1 $M2
wmctrl -s $ES3
