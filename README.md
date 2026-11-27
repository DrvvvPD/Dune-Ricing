# · D U N E ·

Ricing completo para **Linux Mint XFCE** (22.x, X11) inspirado en Dune: negro, arena y oro.

- **Barra** (polybar) con desplegables de cristal propios: wifi, bluetooth, volumen, brillo, batería, calendario, avisos, cronómetro y temporizador, portapapeles.
- **Widgets de escritorio**: reloj Dune, tiempo (AEMET en España / Open-Meteo en el resto del mundo), sol y luna con su ciclo real, notas, póster.
- **Isla** de notificaciones con historial, **menú radial** con clic derecho en el escritorio, **selector de escritorios** en cartas, menú de **apagado**.
- **duneterm**: terminal propia (GTK + VTE).
- picom v12 (desenfoque, esquinas, sombras), rofi como buscador, Cairo-Dock, tema GTK **Orchis-Oro-Dark**, iconos **WhiteSur-oscuro**, cursor macOS.

![Escritorio](capturas/01-escritorio.jpg)

## Capturas

> Hechas en una instalación limpia con `install.sh` (usuaria de ejemplo en Sevilla, datos inventados).

### Barra y desplegables

| Wi-Fi | Bluetooth |
|---|---|
| ![Wi-Fi](capturas/02-wifi.jpg) | ![Bluetooth](capturas/03-bluetooth.jpg) |
| **Volumen por aplicación** | **Batería, brillo y apagado** |
| ![Volumen](capturas/04-volumen.jpg) | ![Batería](capturas/05-bateria.jpg) |
| **Isla de avisos** | **Historial de avisos** |
| ![Isla](capturas/07-isla.jpg) | ![Avisos](capturas/08-avisos.jpg) |
| **Cronómetro y temporizadores** | **Buscador (rofi)** |
| ![Cronómetro](capturas/09-cronometro.jpg) | ![Buscador](capturas/10-buscador.jpg) |

**Calendario y agenda** (clic en la fecha)

![Calendario](capturas/06-calendario.jpg)

### Escritorio

| Menú radial (clic derecho) | Apagado (Alt+F4 en el escritorio) |
|---|---|
| ![Radial](capturas/11-radial.jpg) | ![Apagado](capturas/12-apagado.jpg) |
| **Tiempo** | **La noche: luna, sol y planetas** |
| ![Tiempo](capturas/17-tiempo.jpg) | ![Luna](capturas/18-luna.jpg) |
| **Notas y horario** | **Portapapeles** |
| ![Notas](capturas/19-notas.jpg) | ![Portapapeles](capturas/20-portapapeles.jpg) |

### Ventanas

| duneterm | Archivos |
|---|---|
| ![Terminal](capturas/13-terminal.jpg) | ![Archivos](capturas/14-archivos.jpg) |
| **Alt+Tab** | **Selector de escritorios** |
| ![Alt+Tab](capturas/15-ventanas.jpg) | ![Escritorios](capturas/16-escritorios.jpg) |

## Instalar

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/DrvvvPD/Dune-Ricing/main/install.sh)
```

El instalador:

1. te pide **tu nombre** (saludo de los widgets) y **tu ciudad** (tiempo, amanecer y anochecer);
2. instala los paquetes con `apt` y compila **picom v12** si el tuyo es más antiguo;
3. hace una **copia de seguridad** de todo lo que va a sustituir en `~/.dune-ricing-copia-FECHA/`;
4. copia la configuración, descarga los iconos WhiteSur y el cursor macOS, y aplica tema, iconos y Firefox;
5. te pregunta por los extras opcionales.

Después, **cierra sesión y vuelve a entrar**.

Opciones: `--sin-paquetes` (no usa apt ni compila nada), `--si` (acepta todas las preguntas de sí/no).

### Cambiar tus ajustes después

`~/.config/dune/ajustes.json`:

```json
{ "nombre": "Ana", "ciudad": "Sevilla", "ine": "", "lat": 37.38, "lon": -5.97 }
```

`ine` es el código del municipio para usar AEMET (solo España, 5 cifras). Si lo dejas vacío, se usa Open-Meteo con `lat`/`lon`.

### Deshacer

```bash
cp -a ~/.dune-ricing-copia-FECHA/. ~/
rm ~/.config/autostart/dune-sin-panel-xfce.desktop   # recupera el panel de XFCE
```

## Extras opcionales

- **Pantalla de acceso "sistema solar"** dentro de la sesión (se ofrece al instalar). Es experimental: si no te dejara entrar, pulsa Ctrl+Alt+F3, inicia sesión en la consola y borra el bloque de `~/.xprofile`.
- **Pantalla de inicio de LightDM** con el tema Dune: `pkexec bash ~/.config/escritorio/greeter/instalar.sh` (para deshacerla, `revertir.sh` en la misma carpeta).

## Requisitos y avisos

- Hecho y probado en un portátil con pantalla 2160×1440. En pantallas más pequeñas, los widgets pueden quedar grandes (`Z` y `X0, Y0` al principio de `~/.config/escritorio/widgets.py`).
- Toda la interfaz está en español.
- Solo X11 (no Wayland).

## Créditos y licencias de terceros

| Componente | Autor | Licencia | Cómo se incluye |
|---|---|---|---|
| Orchis (base de Orchis-Oro-Dark) | vinceliuice | GPL-3.0 | incluido (modificado) |
| WhiteSur icon theme | vinceliuice | GPL-3.0 | se descarga al instalar |
| Apple cursor (macOS-Monterey) | ful1e5 | GPL-3.0 | se descarga al instalar |
| picom | yshui y colaboradores | MPL-2.0 / MIT | se compila al instalar |
| Dune Rise | Fontswan | OFL-1.1 | incluida |
| Overpass | Red Hat / Delve | OFL-1.1 | incluida |
| Phosphor Icons | Phosphor | MIT | incluida |
| JetBrains Mono Nerd Font, Symbols Nerd Font | JetBrains / Nerd Fonts | OFL-1.1 / MIT | incluidas |
| web-greeter (extra) | JezerM | GPL-3.0 | se descarga si se instala |

---

### Para el autor: actualizar el repo

```bash
cd ~/dune-ricing && ./recoger.sh && git add -A && git commit -m "actualizar" && git push
```
