#!/bin/bash
# Copia el ricing de ESTE equipo al repo (para actualizarlo antes de subirlo).
#   ./recoger.sh            -> rellena home/ con lo actual
#   ./recoger.sh && git add -A && git commit -m "actualizar" && git push
# Quita copias de seguridad, maquetas y datos personales, y cambia $HOME por @HOME@
# (install.sh lo vuelve a poner con el $HOME de quien instala).
set -euo pipefail
cd "$(dirname "$0")"
REPO=$PWD
D=$REPO/home
rm -rf "$D"
mkdir -p "$D"

EXCL=(
  --exclude='*.bak*' --exclude='*.cristal-agua' --exclude='*.retirado-*' --exclude='*.rofi'
  --exclude='__pycache__' --exclude='*.pyc' --exclude='guardados' --exclude='*.log'
  --exclude='maqueta*' --exclude='feh_*' --exclude='*.deb' --exclude='*.zip' --exclude='a.png'
  --exclude='acceso/sistema' --exclude='.ultima-copia' --exclude='desactivados-*'
)
copia() {   # copia RUTA-relativa-a-HOME (archivo o carpeta)
  local r=$1; shift
  [ -e "$HOME/$r" ] || [ -L "$HOME/$r" ] || { echo "  (no existe: $r)"; return; }
  mkdir -p "$D/$(dirname "$r")"
  rsync -a "${EXCL[@]}" "$@" "$HOME/$r" "$D/$(dirname "$r")/"
}

echo "== configuracion"
copia .config/polybar
copia .config/picom
copia .config/rofi
copia .config/escritorio
copia .config/touchegg
copia .config/gtk-3.0 --exclude=bookmarks
copia .config/gtk-4.0 --exclude=bookmarks
copia .config/firefox-oro/userChrome.css
copia .config/cairo-dock --exclude=notes --exclude=mail
copia .config/xfce4/helpers.rc
for x in xfwm4 xsettings xfce4-keyboard-shortcuts xfce4-notifyd; do
  copia .config/xfce4/xfconf/xfce-perchannel-xml/$x.xml
done
for a in apagado barra-dobleclic botones-raton Cairo-Dock deskwidgets esquinas-gtk isla \
         "Picom (v12)" picom polybar radial reglas-ventanas selector-escritorios switcher; do
  copia ".config/autostart/$a.desktop"
done

echo "== programas"
copia .config/systemd/user/perfil-dinamico.service   # rendimiento segun carga y temperatura
# avisos: la isla sustituye a xfce4-notifyd (servicio anulado + autoarranque oculto + D-Bus a isla.py)
copia .config/systemd/user/xfce4-notifyd.service
copia .config/autostart/xfce4-notifyd.desktop
copia .local/share/dbus-1/services/org.freedesktop.Notifications.service
copia .local/share/dbus-1/services/org.xfce.xfce4-notifyd.Notifyd.service
for b in duneterm reglas-ventanas.py x-terminal-emulator fuente iconos inicio-escritorios.sh perfil-dinamico.py; do
  copia .local/bin/$b
done
for a in cronometro temporizador duneterm reset-polybar firefox; do
  copia .local/share/applications/$a.desktop
done
# iconos propios de las apps (terminal, Firefox Arrakis, Archivos CHOAM) en todos los tamaños
for i in duneterm firefox-arrakis archivos-choam; do
  for t in "$HOME"/.local/share/icons/hicolor/*/apps/$i.png; do
    [ -e "$t" ] && copia "${t#$HOME/}"
  done
done

echo "== fuentes (solo las de licencia libre: OFL / MIT)"
copia .local/share/fonts/DuneRise
copia .local/share/fonts/DuneBarra.ttf
copia .local/share/fonts/Overpass
copia .local/share/fonts/Phosphor
copia .local/share/fonts/SymbolsNerdFont-Regular.ttf
copia .local/share/fonts/SymbolsNerdFontMono-Regular.ttf
for v in Regular Bold Italic BoldItalic Medium; do
  copia .local/share/fonts/JetBrainsMonoNerdFont-$v.ttf
  copia .local/share/fonts/JetBrainsMonoNerdFontMono-$v.ttf
done

echo "== temas e iconos propios"
copia .themes/Orchis-Oro-Dark
copia .themes/Orchis-Orange-Dark
copia .local/share/themes/Cristal          # tema de las notificaciones de XFCE
copia .local/share/icons/WhiteSur-oscuro --exclude=icon-theme.cache

echo "== fondo"
if [ -f "$REPO/fondos/incluir" ]; then
  mkdir -p "$D/.local/share/backgrounds/dune"
  cp "$HOME/Imágenes/dune wallp/fondo-dune-luna-2160x1440.png" "$D/.local/share/backgrounds/dune/fondo.png"
fi

echo "== limpieza de datos personales"
# el DPI es de esta pantalla: que cada equipo use el suyo
sed -i '/name="DPI"\|name="LastCustomDPI"/d' "$D/.config/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml"
# enlaces absolutos a $HOME -> relativos
find "$D" -type l | while read -r l; do
  t=$(readlink "$l")
  case "$t" in "$HOME"/*)
    rel=$(realpath -m --relative-to="$(dirname "${l#$D/}")" "${t#$HOME/}")
    ln -sfn "$rel" "$l" ;;
  esac
done
# $HOME -> @HOME@ en todos los archivos de texto
grep -rlIZ "$HOME" "$D" | xargs -0 -r sed -i "s#$HOME#@HOME@#g"
# rutas temporales de sesiones de Claude
grep -rlIZ -- "-home-$USER" "$D" | xargs -0 -r sed -i "s#/tmp/claude-[0-9]*/-home-$USER/[^/\"']*/scratchpad#/tmp#g"
# lo que quede con el nombre de usuario se avisa (no deberia haber nada)
if grep -rnIi "$USER" "$D" | grep -v "@HOME@"; then
  echo "!! OJO: quedan apariciones de '$USER' (arriba). Revisalas antes de subir."
fi
du -sh "$D"
echo "listo: $D"
