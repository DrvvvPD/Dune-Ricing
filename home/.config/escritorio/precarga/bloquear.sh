#!/bin/sh
# Precarga: LightDM entra solo (autologin) y aqui se bloquea AL INSTANTE.
# El escritorio (xfce, polybar, widgets...) sigue cargando detras mientras escribes la contrasena.
# Lo llama ~/.xprofile. Deshacer: pkexec bash ~/.config/escritorio/bloqueo/desinstalar.sh
LOG=/tmp/precarga.log
# Solo la primera sesion de cada arranque (la del inicio automatico); al entrar a mano no se vuelve a bloquear
MARCA=/tmp/precarga-$(cat /proc/sys/kernel/random/boot_id)
[ -e "$MARCA" ] && exit 0
: > "$MARCA"
[ -n "$XDG_SEAT_PATH" ] && dm-tool lock >>$LOG 2>&1 && { echo "$(date +%T) bloqueado con dm-tool" >>$LOG; exit 0; }
# Respaldo: si dm-tool fallo, esperar a light-locker y bloquear con el (nunca dejar la sesion abierta)
( for i in $(seq 1 100); do
    light-locker-command -l >>$LOG 2>&1 && { echo "$(date +%T) bloqueado con light-locker" >>$LOG; exit 0; }
    sleep 0.2
  done; xflock4 ) &
