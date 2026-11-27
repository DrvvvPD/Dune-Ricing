#!/bin/sh
# Alt+F4: cierra la ventana activa. Sobre el escritorio (o sin ventana activa) abre el menu de apagado:
# señal al residente apagado.py --daemon (~60 ms); si no esta, lo abre en un proceso nuevo (~0.6 s).
# Nunca cierra xfdesktop (cerraria la sesion) ni barras/docks.
menu() {
  pid=$(cat /tmp/apagado.pid 2>/dev/null)
  [ -n "$pid" ] && kill -USR1 "$pid" 2>/dev/null && exit 0
  exec setsid python3 @HOME@/.config/escritorio/apagado.py >>"$HOME/.cache/apagado.log" 2>&1
}
id=${1:-$(xdotool getactivewindow 2>/dev/null)}
[ -z "$id" ] && menu
tipo=$(xprop -id "$id" _NET_WM_WINDOW_TYPE 2>/dev/null)
clase=$(xprop -id "$id" WM_CLASS 2>/dev/null)
case "$tipo" in *DESKTOP*) menu;; *DOCK*) exit 0;; esac
case "$clase" in *xfdesktop*|*Xfdesktop*) menu;; esac
exec wmctrl -i -c "$id"
