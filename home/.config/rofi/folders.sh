#!/usr/bin/env bash
SEP="  —  "

# Al elegir una entrada, Rofi pasa el texto mostrado como argumento
if [ -n "$1" ]; then
  path="${1##*"$SEP"}"
  path="${path/#\~/$HOME}"
  coproc ( nautilus "$path" > /dev/null 2>&1 )
  exec 1>&-
  exit 0
fi

# Lista las carpetas como "Nombre  —  ~/ruta" más el icono "folder"
find "$HOME" /media /mnt -maxdepth 8 -type d \
  -not -path '*/.*' -not -path '*/node_modules*' 2>/dev/null |
awk -v home="$HOME" -v sep="$SEP" '
  {
    p = $0
    if (p == home) next
    n = split(p, a, "/")
    name = a[n]
    if (index(p, home) == 1) p = "~" substr(p, length(home) + 1)
    print name sep p "\001icon\002folder"
  }' |
tr '\001\002' '\000\037'
