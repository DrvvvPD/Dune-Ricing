#!/bin/sh
# LightDM greeter-setup-script (root, con DISPLAY/XAUTHORITY del servidor X del greeter).
# Pinta el fondo del escritorio en la ventana raiz de X *antes* de que arranque el greeter:
#  - al encender, en vez de negro mientras carga web-greeter se ve ya el fondo;
#  - al entrar, LightDM reutiliza este mismo servidor X para la sesion: cuando el greeter se cierra
#    queda a la vista esta raiz (identica a su ultimo cuadro) hasta que xfdesktop pinta lo mismo.
# Nunca debe fallar: si un setup-script devuelve error, LightDM no arranca el greeter.
[ -n "$DISPLAY" ] && timeout 4 /usr/bin/feh --no-fehbg --bg-center \
  /usr/share/web-greeter/themes/dune/img/raiz.png >/dev/null 2>&1
exit 0
