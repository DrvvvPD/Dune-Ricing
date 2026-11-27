"""Definicion extra de la figura a resolucion de pantalla. Uso: figura_pantalla.py ENTRADA SALIDA [fuerza]"""
import sys
from PIL import Image, ImageChops, ImageFilter
src, dst = sys.argv[1], sys.argv[2]
F = float(sys.argv[3]) if len(sys.argv) > 3 else 1.0
im = Image.open(src).convert("RGB")
caja = (720, 400, 1270, 1440)                       # figura en 2160x1440
sub = im.crop(caja)
m = sub.convert("L").point(lambda v: 255 if v < 95 else 0)
m = m.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(8))
bv = Image.new("L", (1, sub.height))
for y in range(sub.height):
    bv.putpixel((0, y), int(255 * max(0.0, min(1.0, (0.80 - y / sub.height) / 0.3))))
m = ImageChops.multiply(m, bv.resize(sub.size))
limpio = Image.blend(sub, sub.filter(ImageFilter.MedianFilter(3)), 0.4)
a = limpio.filter(ImageFilter.UnsharpMask(radius=0.9, percent=int(80 * F), threshold=4))
a = a.filter(ImageFilter.UnsharpMask(radius=2.5, percent=int(35 * F), threshold=3))
a = a.filter(ImageFilter.UnsharpMask(radius=14, percent=int(18 * F), threshold=1))
im.paste(Image.composite(a, sub, m), caja[:2])
im.save(dst)
print("ok")
