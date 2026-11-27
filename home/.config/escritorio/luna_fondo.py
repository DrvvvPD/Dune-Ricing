#!/usr/bin/env python3
"""Retoque del fondo (se aplica al ORIGINAL, antes de etalonar_fondo.py).
Uso: luna_fondo.py ORIGEN DESTINO [resplandor=0.5] [nitidez=1.0]
- resplandor: solo las zonas claras de la luna "florecen" (bloom de camara)
- nitidez: definicion moderada de la figura: limpia ruido fino, enfoca solo bordes
  reales (umbral alto) y un poco de contraste local; se apaga en la bruma de abajo
(version anterior con aro + halo: luna_fondo.py.bak-aro-*)
"""
import sys
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageEnhance

src, dst = sys.argv[1], sys.argv[2]
RESPLANDOR = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
NITIDEZ = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
CX, CY, R = 1920, 808, 658            # luna medida sobre el original 3840x2160
FIGURA = (1380, 600, 2200, 2160)      # caja de la figura en el original

im = Image.open(src).convert("RGB")
W, H = im.size
s = W / 3840
cx, cy, r = CX * s, CY * s, R * s

# 1) resplandor de la luna
if RESPLANDOR > 0:
    dentro = Image.new("L", (W, H), 0)
    ImageDraw.Draw(dentro).ellipse((cx - r + 4 * s, cy - r + 4 * s, cx + r - 4 * s, cy + r - 4 * s), fill=255)
    dentro = dentro.filter(ImageFilter.GaussianBlur(6 * s))
    luz = im.convert("L").point(lambda v: max(0, v - 120) * 2)
    altas = Image.composite(im, Image.new("RGB", (W, H)), ImageChops.multiply(dentro, luz))
    b1 = ImageEnhance.Brightness(altas.filter(ImageFilter.GaussianBlur(14 * s))).enhance(0.7 * RESPLANDOR)
    b2 = ImageEnhance.Brightness(altas.filter(ImageFilter.GaussianBlur(60 * s))).enhance(0.9 * RESPLANDOR)
    im = ImageChops.screen(im, ImageChops.add(b1, b2))

# 2) figura: definicion moderada
if NITIDEZ > 0:
    caja = tuple(int(v * s) for v in FIGURA)
    sub = im.crop(caja)
    # mascara: figura oscura + su contorno, suavizada; se apaga en el 30% inferior (bruma)
    m = sub.convert("L").point(lambda v: 255 if v < 95 else 0)
    m = m.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(14 * s))
    bv = Image.new("L", (1, sub.height))
    for y in range(sub.height):
        bv.putpixel((0, y), int(255 * max(0.0, min(1.0, (0.78 - y / sub.height) / 0.3))))
    m = ImageChops.multiply(m, bv.resize(sub.size))
    m = m.point(lambda v: int(v * min(1.0, 0.85 * NITIDEZ)))
    limpio = Image.blend(sub, sub.filter(ImageFilter.MedianFilter(3)), 0.6)   # quita ruido que el enfoque realzaria
    bordes = limpio.filter(ImageFilter.UnsharpMask(radius=1.4 * s, percent=int(70 * NITIDEZ), threshold=6))
    claridad = bordes.filter(ImageFilter.UnsharpMask(radius=24 * s, percent=int(14 * NITIDEZ), threshold=2))
    im.paste(Image.composite(claridad, sub, m), caja[:2])

im.save(dst)
print("ok", dst)
