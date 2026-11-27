#!/usr/bin/env python3
"""Recompone un fondo VERTICAL para la pantalla 2160x1440 sin tocar el color.
1. columna central: la pintura ampliada ESCALA (luna y figura mas grandes; al reducir al
   final siguen por debajo de 1:1 -> no pierden definicion). Abajo se vuelven a fundir las
   bandas oscuras originales de la pintura (en zona oscura, la union no se ve), asi la
   composicion conserva su suelo/horizonte oscuro.
2. lados: color de cada fila prolongado desde el borde (baja frecuencia, desenfoque
   anisotropo) + textura de pincelada (alta frecuencia) hecha con tiras del propio cielo,
   con fundidos largos. Sin estirar: conserva grano y pincelada horizontal.
3. reduccion Lanczos a 2160x1440.
Uso: recomponer_fondo.py ORIGEN DESTINO [ESCALA=1.25] [semilla]"""
import random
import sys
from PIL import Image, ImageChops

SW, SH = 2160, 1440
src, dst = sys.argv[1], sys.argv[2]
ESCALA = float(sys.argv[3]) if len(sys.argv) > 3 else 1.25
random.seed(int(sys.argv[4]) if len(sys.argv) > 4 else 7)

LUNA = (752, 704, 563)          # centro x, y, radio en el original 1500x2192
MARGEN_SUP = 95                 # px (del original) entre el borde superior y la luna
BORDE = 175                     # franja de cielo limpio en cada borde
SUELO = (1640, 1880)            # filas del lienzo donde se funde el suelo oscuro original

im = Image.open(src).convert("RGB")
W, H = im.size
CW = round(H * SW / SH)

# --- 1) columna central
S = ESCALA
cw = round(W * S)
grande = im.resize((cw, round(H * S)), Image.LANCZOS)
cx, cy, r = LUNA
py = round(MARGEN_SUP - (cy - r) * S)                     # borde superior de la luna a MARGEN_SUP
base = im.resize((cw, H), Image.LANCZOS)                  # la pintura original, solo ensanchada
col = base.copy()
col.paste(grande, (0, py))
m = Image.new("L", (1, H))
a, b = SUELO
for y in range(H):
    t = (y - a) / (b - a)
    m.putpixel((0, y), int(255 * (1 - max(0.0, min(1.0, t)))))
col = Image.composite(col, base, m.resize((cw, H)))
X0 = (CW - cw) // 2
CX = X0 + round(cx * S)


# --- 2) lados
def baja(img, kx=60, ky=6):
    w, h = img.size
    return img.resize((max(1, w // kx), max(1, h // ky)), Image.BOX).resize((w, h), Image.BILINEAR)


low = baja(col)
tex = ImageChops.subtract(col, low, 1, 128)
banco = [tex.crop((0, 0, BORDE, H)), tex.crop((cw - BORDE, 0, cw, H))]


def tira(ancho):
    t = random.choice(banco)
    x = random.randint(0, BORDE - ancho)
    t = t.crop((x, 0, x + ancho, H))
    return t.transpose(Image.FLIP_LEFT_RIGHT) if random.random() < 0.5 else t


def textura(ancho, primera):
    FUNDIDO = 50
    out = Image.new("RGB", (ancho + BORDE, H), (128, 128, 128))
    out.paste(primera, (0, 0))
    x = primera.width - FUNDIDO
    mf = Image.linear_gradient("L").rotate(90).resize((FUNDIDO, H)).transpose(Image.FLIP_LEFT_RIGHT)
    while x < ancho:
        w = random.randint(100, BORDE - 2)
        t = tira(w)
        reg = out.crop((x, 0, x + FUNDIDO, H))
        out.paste(Image.composite(t.crop((0, 0, FUNDIDO, H)), reg, mf), (x, 0))
        out.paste(t.crop((FUNDIDO, 0, w, H)), (x + FUNDIDO, 0))
        x += w - FUNDIDO
    return out.crop((0, 0, ancho, H))


anc_i, anc_d = X0, CW - X0 - cw
col_i = low.crop((7, 0, 8, H)).resize((anc_i, H), Image.NEAREST)
col_d = low.crop((cw - 8, 0, cw - 7, H)).resize((anc_d, H), Image.NEAREST)
izq = ImageChops.add(col_i, textura(anc_i, banco[0]), 1, -128).transpose(Image.FLIP_LEFT_RIGHT)
der = ImageChops.add(col_d, textura(anc_d, banco[1].transpose(Image.FLIP_LEFT_RIGHT)), 1, -128)

lienzo = Image.new("RGB", (CW, H))
lienzo.paste(izq, (0, 0))
lienzo.paste(col, (X0, 0))
lienzo.paste(der, (X0 + cw, 0))

# --- 3) a pantalla
lienzo.resize((SW, SH), Image.LANCZOS).save(dst)
k = SH / H
print("ok", dst, "escala neta", round(S * k, 3), "luna: centro", round(CX * k), round((py + cy * S) * k),
      "radio", round(r * S * k))
