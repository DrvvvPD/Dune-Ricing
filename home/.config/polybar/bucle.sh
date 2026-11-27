#!/bin/bash
# bucle.sh SEGUNDOS NOMBRE SCRIPT...
# Repite SCRIPT cada SEGUNDOS (el color segun el tema lo pone tinte.sh).
n=$1; name=$2; shift 2
while :; do
  "$@"
  sleep "$n" & sp=$!
  wait $sp
done
