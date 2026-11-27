#!/bin/bash
# Vuelve a slick-greeter minimo y quita la precarga. Uso: pkexec bash ~/.config/escritorio/bloqueo/desinstalar.sh
[ "$(id -u)" = 0 ] || { echo "ejecutar con pkexec o sudo"; exit 1; }
rm -f /etc/lightdm/lightdm.conf.d/90-bloqueo.conf /etc/lightdm/lightdm-gtk-greeter.conf.d/99_zz-dune.conf
sed -i 's/^autologin-user=/#autologin-user=/; s/^autologin-user-timeout=/#autologin-user-timeout=/' /etc/lightdm/lightdm.conf
sed -i '/precarga\/bloquear.sh/d' @HOME@/.xprofile
echo "Desinstalado (slick-greeter vuelve a ser el greeter)."
