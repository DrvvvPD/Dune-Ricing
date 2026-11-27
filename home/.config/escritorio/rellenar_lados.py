#!/usr/bin/env python3
"""Rellena los lados de un fondo recreando la pintura (G'MIC inpaint_matchpatch).
El cielo cambia mucho de brillo de una zona a otra, asi que se separa en:
  - COLOR: muy desenfocado (>~100 px); en los lados se prolonga desde el borde.
  - TEXTURA: pincelada, grano y manchas (lo demas). Esta es estacionaria y es la que se
    rellena por contenido, tomando material de TODO el cielo de la pintura (luna y figura
    se enmascaran para que no sirvan de origen).
Uso: rellenar_lados.py BASE SALIDA X0 X1 LCX LCY LR
  BASE   2160x1440 con la pintura entre X0 y X1 (lados pre-rellenos como guia)
  LCX,LCY,LR  luna en BASE (centro, radio) -> excluida como origen, junto con la figura"""
import subprocess
import sys
import tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

base_p, out_p = sys.argv[1], sys.argv[2]
X0, X1, LCX, LCY, LR = map(int, sys.argv[3:8])
SOLAPE = 20

img = Image.open(base_p).convert("RGB")
W, H = img.size
base = np.asarray(img).astype(np.float32)


def muy_baja(im, kx=100, ky=24):
    w, h = im.size
    return np.asarray(im.resize((max(1, w // kx), max(1, h // ky)), Image.BOX)
                      .resize((w, h), Image.BICUBIC)).astype(np.float32)


low = muy_baja(img)
tex = np.clip(base - low + 128, 0, 255).astype(np.uint8)

# mascara: lados (a rellenar) + luna + figura (para que no sean origen)
m = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(m)
d.rectangle((0, 0, X0 + SOLAPE, H), fill=255)
d.rectangle((X1 - SOLAPE, 0, W, H), fill=255)
d.ellipse((LCX - LR - 25, LCY - LR - 25, LCX + LR + 25, LCY + LR + 25), fill=255)
lum = img.convert("L").point(lambda v: 255 if v < 70 else 0).filter(ImageFilter.MaxFilter(15))
caja = Image.new("L", (W, H), 0)
ImageDraw.Draw(caja).rectangle((X0 + 120, int(H * 0.25), X1 - 120, int(H * 0.86)), fill=255)
m.paste(255, (0, 0), Image.fromarray(np.minimum(np.asarray(lum), np.asarray(caja))))

with tempfile.TemporaryDirectory() as td:
    Image.fromarray(tex).save(f"{td}/t.png")
    m.save(f"{td}/m.png")
    subprocess.run(["gmic", "-v", "0", f"{td}/t.png", f"{td}/m.png",
                    "inpaint_matchpatch[0]", "[1],0,11,14,7,1,1", "o[0]", f"{td}/r.png"], check=True)
    tex_r = np.asarray(Image.open(f"{td}/r.png").convert("RGB")).astype(np.float32)

# color de los lados: prolongado desde la columna del borde de la pintura
low_l = np.repeat(low[:, X0 + 6:X0 + 7], X0 + SOLAPE, axis=1)
low_r = np.repeat(low[:, X1 - 7:X1 - 6], W - (X1 - SOLAPE), axis=1)
out = base.copy()
out[:, :X0 + SOLAPE] = low_l + tex_r[:, :X0 + SOLAPE] - 128
out[:, X1 - SOLAPE:] = low_r + tex_r[:, X1 - SOLAPE:] - 128
# costura suave
for i in range(SOLAPE):
    a = (i + 0.5) / SOLAPE
    xl, xr = X0 + i, X1 - SOLAPE + i
    out[:, xl] = out[:, xl] * (1 - a) + base[:, xl] * a
    out[:, xr] = out[:, xr] * a + base[:, xr] * (1 - a)
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(out_p)
print("ok", out_p)
