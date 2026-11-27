#!/bin/bash
# Instala web-greeter + tema "dune" como pantalla de inicio y de bloqueo, y quita el inicio automatico.
# Uso: pkexec bash ~/.config/escritorio/greeter/instalar.sh      Deshacer: revertir.sh
set -e
U=$(id -nu "${PKEXEC_UID:-${SUDO_UID:-1000}}")   # usuario que lo lanza
G=@HOME@/.config/escritorio/greeter
F=$(date +%Y%m%d-%H%M)
[ "$(id -u)" = 0 ] || { echo "ejecutar con pkexec"; exit 1; }

# 1) copia de seguridad de la configuracion de LightDM
cp -a /etc/lightdm/lightdm.conf /etc/lightdm/lightdm.conf.bak-dune-$F
echo "$F" > $G/.ultima-copia

# 2) web-greeter
DEB="$G/web-greeter-4.0.0-ubuntu.deb"
[ -f "$DEB" ] || curl -fL -o "$DEB" https://github.com/JezerM/web-greeter/releases/download/4.0.0/web-greeter-4.0.0-ubuntu.deb
apt-get install -y "$DEB"

# 3) tema (datos/ escribible por el usuario: ahi deja el tiempo widgets.py)
rm -rf /usr/share/web-greeter/themes/dune
cp -r $G/dune /usr/share/web-greeter/themes/dune
chown -R root:root /usr/share/web-greeter/themes/dune
chmod -R a+rX /usr/share/web-greeter/themes/dune
chown -R "$U:$U" /usr/share/web-greeter/themes/dune/datos

# 4) ajustes de web-greeter: tema, bateria, teclado español
T=/etc/lightdm/web-greeter.toml
cp -a $T $T.bak-dune-$F
sed -i 's/^theme = .*/theme = "dune"/' $T
sed -i '/^\[features.battery\]/,/^\[/ s/^enabled = false/enabled = true/' $T
python3 - "$T" <<'P'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r"layouts = \[.*?\]", 'layouts = [\n  "es",\n]', s, count=1, flags=re.S)
s = s.replace('# time_language = "en-us"', 'time_language = "es-ES"')
open(p, "w").write(s)
P

# 5) usar web-greeter (slick-greeter queda instalado)
install -m 755 -o root -g root $G/raiz.sh /etc/lightdm/dune-raiz.sh   # fondo en la raiz de X (sin negro)
cat > /etc/lightdm/lightdm.conf.d/90-dune-greeter.conf <<'C'
# Pantalla de inicio/bloqueo "dune" (web-greeter). Deshacer: ~/.config/escritorio/greeter/revertir.sh
[Seat:*]
greeter-session=web-greeter
greeter-setup-script=/etc/lightdm/dune-raiz.sh
C

# 6) sin inicio automatico: al encender y al cerrar sesion se queda en la pantalla de acceso
sed -i 's/^autologin-user=/#autologin-user=/; s/^autologin-user-timeout=/#autologin-user-timeout=/' /etc/lightdm/lightdm.conf

echo
echo "LISTO. Copia: /etc/lightdm/lightdm.conf.bak-dune-$F"
grep -n "theme =\|^enabled\|time_language" $T
cat /etc/lightdm/lightdm.conf
