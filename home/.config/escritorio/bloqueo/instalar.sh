#!/bin/bash
# Pantalla de inicio/bloqueo minima (opcion B) + precarga del escritorio.
#   - lightdm-gtk-greeter: solo fondo desenfocado, el nombre y una pastilla para la contrasena
#   - inicio automatico + bloqueo inmediato (~/.xprofile): el escritorio carga mientras escribes
# Uso: pkexec bash ~/.config/escritorio/bloqueo/instalar.sh     Deshacer: pkexec bash .../desinstalar.sh
set -e
U=$(id -nu "${PKEXEC_UID:-${SUDO_UID:-1000}}")   # usuario que lo lanza
B=@HOME@/.config/escritorio/bloqueo
[ "$(id -u)" = 0 ] || { echo "ejecutar con pkexec o sudo"; exit 1; }
apt-get install -y lightdm-gtk-greeter
# fuente y fondo legibles por el usuario lightdm
install -d /usr/local/share/fonts/Overpass
install -m644 @HOME@/.local/share/fonts/Overpass/overpass-{regular,semibold}.otf /usr/local/share/fonts/Overpass/
fc-cache -f /usr/local/share/fonts >/dev/null
install -Dm644 $B/fondo-bloqueo.jpg /usr/share/backgrounds/dune/fondo-bloqueo.jpg
# configuracion (99_zz: se lee despues de 99_linuxmint.conf y la pisa)
install -m644 $B/lightdm-gtk-greeter.conf /etc/lightdm/lightdm-gtk-greeter.conf.d/99_zz-dune.conf
# estilo: CSS de usuario del greeter (prioridad sobre el CSS interno de lightdm-gtk-greeter)
H=$(getent passwd lightdm | cut -d: -f6)
install -d -o lightdm -g lightdm "$H/.config" "$H/.config/gtk-3.0"
install -m644 -o lightdm -g lightdm $B/gtk-3.0/gtk.css "$H/.config/gtk-3.0/gtk.css"
printf '[Seat:*]\ngreeter-session=lightdm-gtk-greeter\n' > /etc/lightdm/lightdm.conf.d/90-bloqueo.conf
# precarga: inicio automatico sin espera (el bloqueo lo hace ~/.xprofile al entrar)
[ -f /etc/lightdm/lightdm.conf.bak-precarga ] || cp -a /etc/lightdm/lightdm.conf /etc/lightdm/lightdm.conf.bak-precarga
sed -i "s/^#\?autologin-user=.*/autologin-user=$U/; s/^#\?autologin-user-timeout=.*/autologin-user-timeout=0/" /etc/lightdm/lightdm.conf
echo "Instalado."; cat /etc/lightdm/lightdm.conf /etc/lightdm/lightdm.conf.d/90-bloqueo.conf
