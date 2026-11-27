#!/bin/bash
# script-de-la-barra | tinte.sh NOMBRE
# Los scripts pintan siempre con la paleta oscura (tema-oscuro.sh). Este filtro
# guarda la ultima linea y la recolorea segun /tmp/barra-tema:
#   oscuro = tal cual, claro = paleta clara, 0..100 = mezcla (animacion).
# barfondo.py le manda SIGUSR1 en cada paso del cambio de tema y se repinta
# al instante con la ultima linea, sin volver a consultar wifi/bt/bateria.
#        FG      OFF     DIMC    WS_OCC  WS_EMPTY DIM
OSC=(fcf2d9 6b6b6b 8e8e93 8a8a8a 3a3a3a 48484a)
CLA=(1d1d1f a1a1a6 5e5e63 6e6e73 c7c7cc bcbcc1)
last=""
# todo sin subprocesos (nada de $(...)): asi los iconos van a la par del fondo
mix() {   # mix HEX1 HEX2 T(0..100) -> $R
  local a=$1 b=$2 t=$3 i x y
  R=""
  for i in 0 2 4; do
    x=$((16#${a:i:2})); y=$((16#${b:i:2}))
    printf -v x '%02x' $(( x + (y - x) * t / 100 ))
    R+=$x
  done
}
leer() {  # tema actual -> $T (0..100)
  local m=""
  read -r m < /tmp/barra-tema 2>/dev/null
  case "$m" in claro) T=100 ;; ''|oscuro|*[!0-9]*) T=0 ;; *) T=$m ;; esac
}
pinta() {  # pinta la ultima linea con la mezcla $1
  local o=$last t=$1 i
  if [ "$t" -gt 0 ]; then
    for i in 0 1 2 3 4 5; do
      if [ "$t" -ge 100 ]; then R=${CLA[i]}; else mix ${OSC[i]} ${CLA[i]} $t; fi
      o=${o//\#${OSC[i]}/#$R}
    done
  fi
  printf '%s\n' "$o"
}
busy=0
emit() {
  [ -n "$last" ] || return
  # si el aviso llega mientras ya se esta pintando, solo se anota: el bucle
  # de abajo vuelve a leer el tema (pintar dentro de otro pintado mezclaba
  # valores viejos y nuevos -> destellos)
  if [ "$busy" = 1 ]; then return; fi
  busy=1
  local t
  leer; t=$T
  while :; do
    pinta "$t"
    leer; [ "$T" = "$t" ] && break; t=$T
  done
  busy=0
}
trap emit USR1
while :; do
  if IFS= read -r line; then
    last=$line; emit
  else
    [ $? -gt 128 ] && continue     # read interrumpido por la senal: seguir
    break
  fi
done
