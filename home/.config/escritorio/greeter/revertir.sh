#!/bin/bash
# Deshace instalar.sh: vuelve slick-greeter, el inicio automatico y quita web-greeter.
# Uso: pkexec bash ~/.config/escritorio/greeter/revertir.sh   (desde una consola: sudo bash ...)
G=@HOME@/.config/escritorio/greeter
[ "$(id -u)" = 0 ] || { echo "ejecutar con pkexec o sudo"; exit 1; }
rm -f /etc/lightdm/lightdm.conf.d/90-dune-greeter.conf /etc/lightdm/dune-raiz.sh
F=$(cat $G/.ultima-copia 2>/dev/null)
if [ -n "$F" ] && [ -f /etc/lightdm/lightdm.conf.bak-dune-$F ]; then
  cp -a /etc/lightdm/lightdm.conf.bak-dune-$F /etc/lightdm/lightdm.conf
else
  sed -i 's/^#autologin-user=/autologin-user=/; s/^#autologin-user-timeout=/autologin-user-timeout=/' /etc/lightdm/lightdm.conf
fi
apt-get purge -y web-greeter || true
rm -f /etc/xdg/lightdm/lightdm.conf.d/90-greeter-wrapper.conf
echo "Revertido:"; cat /etc/lightdm/lightdm.conf
