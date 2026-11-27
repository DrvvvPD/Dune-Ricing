#!/bin/bash
# Pantalla de inicio/bloqueo minima: slick-greeter (sistema) con el fondo desenfocado y solo la contrasena.
# Quita el greeter "dune" (web-greeter). Uso: pkexec bash ~/.config/escritorio/greeter/sistema.sh
G=@HOME@/.config/escritorio/greeter
[ "$(id -u)" = 0 ] || { echo "ejecutar con pkexec o sudo"; exit 1; }
set -e
rm -f /etc/lightdm/lightdm.conf.d/90-dune-greeter.conf /etc/lightdm/dune-raiz.sh
rm -f /etc/xdg/lightdm/lightdm.conf.d/90-greeter-wrapper.conf
apt-get purge -y web-greeter || true
rm -rf /usr/share/web-greeter/themes/dune

install -Dm644 $G/fondo-bloqueo.jpg /usr/share/backgrounds/dune/fondo-bloqueo.jpg
[ -f /etc/lightdm/slick-greeter.conf.bak-sistema ] || cp -a /etc/lightdm/slick-greeter.conf /etc/lightdm/slick-greeter.conf.bak-sistema
cat > /etc/lightdm/slick-greeter.conf <<'EOF'
[Greeter]
background=/usr/share/backgrounds/dune/fondo-bloqueo.jpg
background-color=#1a0a06
draw-user-backgrounds=false
draw-grid=false
logo=
other-monitors-logo=
theme-name=Mint-Y-Dark-Orange
icon-theme-name=ePapirus-Dark
cursor-theme-size=32
content-align=center
show-hostname=false
show-clock=false
show-power=false
show-quit=false
show-a11y=false
show-keyboard=false
EOF
echo "Listo:"; cat /etc/lightdm/slick-greeter.conf; ls /etc/lightdm/lightdm.conf.d/
