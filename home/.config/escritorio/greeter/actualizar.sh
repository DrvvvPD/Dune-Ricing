#!/bin/bash
# Copia el tema "dune" ya editado y el script de fondo de la raiz. No toca nada mas.
# Uso: pkexec bash ~/.config/escritorio/greeter/actualizar.sh
set -e
U=$(id -nu "${PKEXEC_UID:-${SUDO_UID:-1000}}")   # usuario que lo lanza
G=@HOME@/.config/escritorio/greeter
T=/usr/share/web-greeter/themes/dune
[ "$(id -u)" = 0 ] || { echo "ejecutar con pkexec"; exit 1; }
TMP=$(mktemp -d)
cp -a $T/datos/. $TMP/ 2>/dev/null || true             # conserva el tiempo que va dejando widgets.py
rm -rf $T; cp -r $G/dune $T
cp -a $TMP/. $T/datos/; rm -rf $TMP
chown -R root:root $T; chmod -R a+rX $T; chown -R "$U:$U" $T/datos
install -m 755 -o root -g root $G/raiz.sh /etc/lightdm/dune-raiz.sh
cat > /etc/lightdm/lightdm.conf.d/90-dune-greeter.conf <<'C'
# Pantalla de inicio/bloqueo "dune" (web-greeter). Deshacer: ~/.config/escritorio/greeter/revertir.sh
[Seat:*]
greeter-session=web-greeter
greeter-setup-script=/etc/lightdm/dune-raiz.sh
C
echo "LISTO"; ls $T $T/img; cat /etc/lightdm/lightdm.conf.d/90-dune-greeter.conf
