#!/bin/bash
# ─────────────────────────────────────────────────────────────────────────────
#  DUNE · ricing para Linux Mint XFCE (22.x, X11)
#  Instalar con un solo comando:
#    bash <(curl -fsSL https://raw.githubusercontent.com/DrvvvPD/Dune-Ricing/main/install.sh)
#  Opciones:  --sin-paquetes   no instala nada con apt (ni compila picom)
#             --si             responde "si" a todo (nombre/ciudad se piden igual)
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail
REPO_URL="https://github.com/DrvvvPD/Dune-Ricing.git"
DESTINO_REPO="$HOME/.local/share/dune-ricing"
FECHA=$(date +%Y%m%d-%H%M%S)
COPIA="$HOME/.dune-ricing-copia-$FECHA"
PAQUETES=1; SI=0
for a in "$@"; do
  case "$a" in --sin-paquetes) PAQUETES=0 ;; --si) SI=1 ;; esac
done

oro()  { printf '\033[38;5;178m%s\033[0m\n' "$*"; }
paso() { printf '\n\033[1;38;5;178m▸ %s\033[0m\n' "$*"; }
aviso(){ printf '\033[38;5;208m! %s\033[0m\n' "$*"; }
pregunta() {   # pregunta "texto" [s|n] -> 0 si si
  local def=${2:-s} r
  [ $SI = 1 ] && return 0
  read -rp "  $1 [$( [ "$def" = s ] && echo S/n || echo s/N )] " r < /dev/tty || r=""
  r=${r:-$def}; [[ "${r,,}" =~ ^(s|si|sí|y|yes)$ ]]
}

[ "$(id -u)" != 0 ] || { echo "No lo ejecutes como root: el propio script pide sudo cuando hace falta."; exit 1; }
oro "
   ·  D U N E  ·   ricing para Linux Mint XFCE
"

# ── 0. el repo: si se lanzo con curl, se descarga ───────────────────────────
DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true)
if [ -z "$DIR" ] || [ ! -d "$DIR/home" ]; then
  paso "Descargando el repo"
  command -v git >/dev/null || sudo apt-get install -y git
  if [ -d "$DESTINO_REPO/.git" ]; then git -C "$DESTINO_REPO" pull --ff-only
  else git clone --depth 1 "$REPO_URL" "$DESTINO_REPO"; fi
  exec bash "$DESTINO_REPO/install.sh" "$@"
fi
cd "$DIR"

grep -qi xfce <<<"${XDG_CURRENT_DESKTOP:-}${DESKTOP_SESSION:-}" \
  || aviso "No parece una sesion XFCE: esto esta hecho para Linux Mint XFCE en X11."

# ── 1. ajustes personales ───────────────────────────────────────────────────
paso "Tus ajustes (saludo de los widgets y tiempo)"
AJ="$HOME/.config/dune/ajustes.json"
if [ -f "$AJ" ] && ! pregunta "Ya hay ajustes en $AJ. ¿Cambiarlos?" n; then
  echo "  se mantienen."
else
  def=$(getent passwd "$USER" 2>/dev/null | cut -d: -f5 | cut -d, -f1 || true); def=${def:-${USER^}}
  read -rp "  Tu nombre [$def]: " NOMBRE < /dev/tty || true; NOMBRE=${NOMBRE:-$def}
  LAT=40.4168; LON=-3.7038; CIUDAD=Madrid; PAIS=ES
  read -rp "  Tu ciudad (para el tiempo y el sol) [Madrid]: " C < /dev/tty || true
  if [ -n "${C:-}" ]; then
    R=$(curl -fsG "https://geocoding-api.open-meteo.com/v1/search" \
          --data-urlencode "name=$C" -d count=1 -d language=es 2>/dev/null || true)
    if L=$(python3 -c 'import json,sys; r=json.load(sys.stdin)["results"][0]; print(r["name"]); print(r["latitude"]); print(r["longitude"]); print(r.get("country_code","")); print(r.get("admin1",""))' <<<"$R" 2>/dev/null); then
      mapfile -t L <<<"$L"; CIUDAD=${L[0]}; LAT=${L[1]}; LON=${L[2]}; PAIS=${L[3]}
      echo "  → $CIUDAD (${L[4]}, $PAIS)  $LAT, $LON"
    else
      aviso "No encontre \"$C\": uso Madrid. Puedes cambiarlo luego en $AJ"
    fi
  fi
  INE=""
  if [ "$PAIS" = ES ]; then
    echo "  En España el tiempo puede venir de AEMET (mas preciso): necesita el codigo INE"
    echo "  de 5 cifras del municipio (p. ej. Madrid 28079, Valencia 46250). Vacio = Open-Meteo."
    read -rp "  Codigo INE []: " INE < /dev/tty || true
    [[ "$INE" =~ ^[0-9]{5}$ ]] || INE=""
  fi
  mkdir -p "$(dirname "$AJ")"
  python3 - "$AJ" "$NOMBRE" "$CIUDAD" "$INE" "$LAT" "$LON" <<'PY'
import json, sys
p, nombre, ciudad, ine, lat, lon = sys.argv[1:]
json.dump({"nombre": nombre, "ciudad": ciudad, "ine": ine, "lat": float(lat), "lon": float(lon)},
          open(p, "w"), ensure_ascii=False, indent=2)
PY
  echo "  guardado en $AJ"
fi

# ── 2. paquetes ─────────────────────────────────────────────────────────────
if [ $PAQUETES = 1 ]; then
  paso "Instalando paquetes (pide tu contraseña de sudo)"
  sudo apt-get update
  sudo apt-get install -y $(grep -v '^#' paquetes.txt | tr '\n' ' ')

  if ! picom --version 2>/dev/null | grep -q '^v1[2-9]'; then
    paso "Compilando picom v12 (el de los repos es antiguo; tarda 1-2 min)"
    sudo apt-get install -y $(grep -v '^#' paquetes-picom.txt | tr '\n' ' ')
    T=$(mktemp -d)
    git clone --depth 1 --branch v12 https://github.com/yshui/picom.git "$T/picom"
    (cd "$T/picom" && meson setup --buildtype=release build && ninja -C build && sudo ninja -C build install)
    rm -rf "$T"
  fi
fi

# ── 3. copia de seguridad de lo que se va a pisar ───────────────────────────
paso "Copia de seguridad de tus archivos actuales → $COPIA"
cd home
find . \( -type f -o -type l \) -print0 | while IFS= read -r -d '' f; do
  if [ -e "$HOME/$f" ] || [ -L "$HOME/$f" ]; then
    mkdir -p "$COPIA/$(dirname "$f")"; cp -a "$HOME/$f" "$COPIA/$f"
  fi
done
cd ..
[ -d "$COPIA" ] && echo "  hecha (para deshacer: cp -a $COPIA/. ~/)" || echo "  no habia nada que pisar"

# ── 4. copiar el ricing ─────────────────────────────────────────────────────
paso "Copiando configuracion, scripts, temas y fuentes"
pkill -x xfconfd 2>/dev/null || true          # para que no reescriba los xml de XFCE al copiarlos
cp -a home/. "$HOME/"
cd home
find . -type f -print0 | while IFS= read -r -d '' f; do
  if grep -qI "@HOME@" "$HOME/$f" 2>/dev/null; then sed -i "s#@HOME@#$HOME#g" "$HOME/$f"; fi
done
cd ..
chmod +x "$HOME"/.config/polybar/*.sh "$HOME"/.config/polybar/*.py "$HOME"/.config/escritorio/*.py \
         "$HOME"/.config/escritorio/*.sh "$HOME"/.local/bin/* 2>/dev/null || true
fc-cache -f >/dev/null

# sin SF Mono (fuente de Apple, no se puede repartir) -> JetBrains Mono
if ! fc-list | grep -q "SF Mono"; then
  sed -i 's/^FUENTE = "SF Mono 13"/FUENTE = "JetBrainsMono Nerd Font Mono 12"/' "$HOME/.config/escritorio/terminal/duneterm.py"
  sed -i 's/value="SF Mono 13"/value="JetBrainsMono Nerd Font Mono 12"/' \
    "$HOME/.config/xfce4/xfconf/xfce-perchannel-xml/xsettings.xml"
fi

# ── 5. iconos y cursor (se descargan de sus autores) ────────────────────────
paso "Iconos WhiteSur (naranja) y cursor macOS"
if [ ! -d "$HOME/.local/share/icons/WhiteSur-orange-dark" ]; then
  T=$(mktemp -d)
  git clone --depth 1 https://github.com/vinceliuice/WhiteSur-icon-theme.git "$T/ws"
  (cd "$T/ws" && ./install.sh -t orange -d "$HOME/.local/share/icons" >/dev/null)
  rm -rf "$T"
fi
if [ ! -d "$HOME/.icons/macOS-Monterey" ]; then
  mkdir -p "$HOME/.icons"
  curl -fsSL https://github.com/ful1e5/apple_cursor/releases/download/v2.0.0/macOS-Monterey.tar.gz \
    | tar -xz -C "$HOME/.icons"
fi
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/WhiteSur-oscuro" >/dev/null 2>&1 || true
gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
# perfil de energia dinamico (balanced <-> performance segun carga)
if command -v powerprofilesctl >/dev/null; then
  systemctl --user daemon-reload 2>/dev/null || true
  systemctl --user enable --now perfil-dinamico.service >/dev/null 2>&1 || true
fi

# ── 6. ajustes de XFCE / GNOME / Firefox ────────────────────────────────────
paso "Aplicando tema, iconos y fondo"
gsettings set org.gnome.desktop.interface gtk-theme 'Orchis-Oro-Dark' 2>/dev/null || true
gsettings set org.gnome.desktop.interface icon-theme 'WhiteSur-oscuro' 2>/dev/null || true
gsettings set org.gnome.desktop.interface cursor-theme 'macOS-Monterey' 2>/dev/null || true
gsettings set org.gnome.desktop.interface color-scheme 'prefer-dark' 2>/dev/null || true
F="$HOME/.local/share/backgrounds/dune/fondo.png"
if [ -f "$F" ]; then
  PROPS=$(xfconf-query -c xfce4-desktop -l 2>/dev/null | grep last-image || true)
  if [ -z "$PROPS" ]; then     # escritorio sin fondo guardado aun: uno por pantalla y escritorio
    for m in $(xrandr --listmonitors 2>/dev/null | awk 'NR>1{print $NF}'); do
      for w in 0 1 2 3; do PROPS+=" /backdrop/screen0/monitor$m/workspace$w/last-image"; done
    done
  fi
  for p in $PROPS; do
    xfconf-query -c xfce4-desktop -p "$p" -n -t string -s "$F" 2>/dev/null \
      || xfconf-query -c xfce4-desktop -p "$p" -s "$F" || true
    xfconf-query -c xfce4-desktop -p "${p%last-image}image-style" -n -t int -s 5 2>/dev/null \
      || xfconf-query -c xfce4-desktop -p "${p%last-image}image-style" -s 5 || true
  done
fi
# Firefox: bordes y acentos dorados (userChrome.css) en todos los perfiles
for prof in "$HOME"/.mozilla/firefox/*.default*; do
  [ -d "$prof" ] || continue
  mkdir -p "$prof/chrome"
  [ -f "$prof/chrome/userChrome.css" ] && cp -a "$prof/chrome/userChrome.css" "$prof/chrome/userChrome.css.antes-dune-$FECHA"
  cp "$HOME/.config/firefox-oro/userChrome.css" "$prof/chrome/userChrome.css"
  grep -qs legacyUserProfileCustomizations "$prof/user.js" \
    || echo 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);' >> "$prof/user.js"
done

# El panel de XFCE se sustituye por polybar
cat > "$HOME/.config/autostart/dune-sin-panel-xfce.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Dune: quitar panel de XFCE
Comment=La barra es polybar; borra este archivo para recuperar el panel de XFCE
Exec=sh -c 'for i in $(seq 60); do gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.NameHasOwner org.xfce.Panel 2>/dev/null | grep -q true && { xfce4-panel --quit; exit 0; }; sleep 0.5; done'
X-GNOME-Autostart-enabled=true
EOF

# ── 7. extras opcionales ────────────────────────────────────────────────────
paso "Extras"
echo "  Pantalla de acceso \"sistema solar\" al iniciar sesion: tapa el escritorio hasta que"
echo "  escribes tu contraseña (comprobada con PAM). Pensada para usarse con inicio automatico."
echo "  EXPERIMENTAL: si fallara, Ctrl+Alt+F3, entrar y borrar el bloque de ~/.xprofile."
if pregunta "¿Activarla?" n; then
  grep -qs "acceso/acceso.py" "$HOME/.xprofile" || cat "$DIR/extras/xprofile-acceso" >> "$HOME/.xprofile"
  echo "  activada (se ve en el proximo inicio de sesion)"
fi
echo "  Pantalla de inicio de LightDM con el tema Dune (web-greeter), opcional:"
echo "    pkexec bash ~/.config/escritorio/greeter/instalar.sh"

# ── 8. arrancar ─────────────────────────────────────────────────────────────
paso "Listo"
oro "  Cierra sesion y vuelve a entrar para verlo todo en marcha."
echo "  Ajustes personales:  $AJ"
echo "  Copia de lo anterior: $COPIA"
echo "  Actualizar mas tarde: bash $DESTINO_REPO/install.sh   (o vuelve a lanzar el comando de curl)"
