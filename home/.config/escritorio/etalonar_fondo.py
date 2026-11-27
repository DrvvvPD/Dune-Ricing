#!/usr/bin/env python3
"""Etalonaje 'cartel de Dune' para el fondo (se hace UNA vez; coste cero en uso):
contraste suave en S, negros algo levantados y calidos, viñeta y grano fino.
Uso: etalonar_fondo.py ORIGEN DESTINO [ancho_pantalla alto_pantalla]
La viñeta se centra en la parte VISIBLE con el modo 'zoom' de xfdesktop."""
import sys
from PIL import Image, ImageChops

src, dst = sys.argv[1], sys.argv[2]
SW, SH = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (2160, 1440)
im = Image.open(src).convert("RGB")
W, H = im.size


def curva(v):
    t = v / 255
    t = t * t * (3 - 2 * t) * 0.35 + t * 0.65            # S suave
    return int(min(255, max(0, (0.06 + 0.92 * t) * 255)))  # negros algo levantados


im = im.point(curva)
r, g, b = im.split()
im = Image.merge("RGB", (r, g, b.point(lambda v: int(v * 0.94 + 4))))   # sombras calidas

# viñeta sobre la zona visible (zoom: la imagen se escala para cubrir la pantalla)
k = max(SW / W, SH / H)
vw, vh = int(SW / k), int(SH / k)
vin = Image.radial_gradient("L").resize((vw, vh)).point(lambda v: 255 - int(max(0, v - 110) * 0.75))
lienzo = Image.new("L", (W, H), vin.getpixel((0, vh // 2)))
lienzo.paste(vin, ((W - vw) // 2, (H - vh) // 2))
im = ImageChops.multiply(im, Image.merge("RGB", [lienzo] * 3))

gn = Image.effect_noise((W, H), 28).point(lambda v: 116 + v * 24 // 255)
im = ImageChops.overlay(im, Image.merge("RGB", [gn] * 3))
im.save(dst, optimize=False)
print("ok", dst)
