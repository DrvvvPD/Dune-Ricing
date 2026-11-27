#!/usr/bin/env python3
"""Adapta un fondo VERTICAL a la pantalla 2160x1440 sin tocar el color y sin escalar
el centro (1:1 = la misma definicion que el original).
- recorte vertical de ALTO px (desde Y0)
- los lados que faltan se rellenan con el cielo del propio borde: tira de BORDE px
  reflejada y estirada solo en horizontal (el cielo son vetas horizontales), con un
  estiramiento que crece hacia fuera para que no se note el espejo junto a la costura.
Uso: adaptar_fondo.py ORIGEN DESTINO [Y0] [BORDE]"""
import sys
from PIL import Image

SW, SH = 2160, 1440
src, dst = sys.argv[1], sys.argv[2]
Y0 = int(sys.argv[3]) if len(sys.argv) > 3 else 41
BORDE = int(sys.argv[4]) if len(sys.argv) > 4 else 170

im = Image.open(src).convert("RGB")
W, H = im.size
centro = im.crop((0, Y0, W, Y0 + SH))
lado = (SW - W) // 2
resto = SW - W - lado


def relleno(tira, ancho):
    """tira: columnas pegadas al borde, la columna 0 es la que toca la imagen.
    Columna de salida i (0 = junto a la imagen) <- columna de la tira u(i), con u
    creciendo cada vez mas despacio: cerca de la costura casi 1:1, lejos muy estirado."""
    tw = tira.width
    out = Image.new("RGB", (ancho, SH))
    for i in range(ancho):
        t = i / max(1, ancho - 1)
        u = int((t ** 0.55) * (tw - 1))
        out.paste(tira.crop((u, 0, u + 1, SH)), (i, 0))
    return out


# izquierda: la tira 0..BORDE reflejada (col 0 de la tira = col 0 de la imagen)
tira_i = centro.crop((0, 0, BORDE, SH))
izq = relleno(tira_i, lado).transpose(Image.FLIP_LEFT_RIGHT)
# derecha: la tira W-BORDE..W reflejada (col 0 de la tira = ultima columna)
tira_d = centro.crop((W - BORDE, 0, W, SH)).transpose(Image.FLIP_LEFT_RIGHT)
der = relleno(tira_d, resto)

out = Image.new("RGB", (SW, SH))
out.paste(izq, (0, 0))
out.paste(centro, (lado, 0))
out.paste(der, (lado + W, 0))
out.save(dst)
print("ok", dst, "centro en x", lado, "-", lado + W)
