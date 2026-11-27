#!/bin/bash
if command -v flameshot > /dev/null; then
  exec flameshot gui
elif command -v maim > /dev/null; then
  mkdir -p "$HOME/Imágenes/Capturas"
  f="$HOME/Imágenes/Capturas/captura-$(date +%Y%m%d-%H%M%S).png"
  maim -s "$f" && xclip -selection clipboard -t image/png < "$f" \
    && notify-send "Captura" "Guardada y copiada al portapapeles"
else
  notify-send "Captura" "Instala flameshot: sudo apt install flameshot"
fi
