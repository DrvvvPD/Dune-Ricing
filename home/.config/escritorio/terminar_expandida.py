#!/usr/bin/env python3
"""Termina una imagen expandida con IA (Evoto/Firefly...):
1. corrige el color: aprende la transformacion  expandida -> original  en la zona donde
   coinciden (LUT por canal + matriz 3x3 para la saturacion) y la aplica a TODA la imagen,
   asi los lados generados quedan con el tratamiento del original.
2. el centro vuelve a ser la pintura original (definicion y color exactos), con costura suave.
3. ajusta a 2160x1440 (sin recortar: si sobra alto se reduce y los pocos px que faltan a los
   lados se completan reflejando el borde generado).
Uso: terminar_expandida.py EXPANDIDA ORIGINAL SALIDA X Y W H   (pintura dentro de EXPANDIDA)"""
import sys
import numpy as np
from PIL import Image, ImageFilter

exp_p, ori_p, out_p = sys.argv[1:4]
PX, PY, PW, PH = map(int, sys.argv[4:8])
SW, SH = 2160, 1440

E = Image.open(exp_p).convert("RGB")
O = Image.open(ori_p).convert("RGB")
e = np.asarray(E).astype(np.float32)
o_reg = np.asarray(O.resize((PW, PH), Image.LANCZOS)).astype(np.float32)
e_reg = e[PY:PY + PH, PX:PX + PW]

# --- 1) correccion de color
M = 20                                               # sin los bordes de la costura
a = e_reg[M:-M, M:-M].reshape(-1, 3)
b = o_reg[M:-M, M:-M].reshape(-1, 3)
# suavizar ambos (comparar color, no grano/compresion)
a_s = np.asarray(Image.fromarray(e_reg.astype(np.uint8)).filter(ImageFilter.GaussianBlur(2)))[M:-M, M:-M].reshape(-1, 3).astype(np.float32)
b_s = np.asarray(Image.fromarray(o_reg.astype(np.uint8)).filter(ImageFilter.GaussianBlur(2)))[M:-M, M:-M].reshape(-1, 3).astype(np.float32)

luts = []
for c in range(3):                                   # LUT por canal: mediana del original por nivel
    lut = np.zeros(256, np.float32)
    idx = np.clip(a_s[:, c], 0, 255).astype(int)
    tiene = np.zeros(256, bool)
    for v in range(256):
        sel = b_s[idx == v, c]
        if len(sel) > 30:
            lut[v] = np.median(sel)
            tiene[v] = True
    xs = np.nonzero(tiene)[0]
    lut = np.interp(np.arange(256), xs, lut[xs])
    lut = np.maximum.accumulate(lut)                 # monotona
    k = np.ones(9) / 9                               # suavizar la curva
    lut = np.convolve(np.pad(lut, 4, mode="edge"), k, mode="valid")
    luts.append(lut)


def aplicar_lut(x):
    return np.stack([np.interp(x[..., c], np.arange(256), luts[c]) for c in range(3)], -1)


a1 = aplicar_lut(a_s)
X = np.c_[a1, np.ones(len(a1))]                      # matriz 3x3 + desplazamiento (saturacion / cruces)
Mx, *_ = np.linalg.lstsq(X, b_s, rcond=None)


def corregir(x):
    y = aplicar_lut(x)
    return np.c_[y.reshape(-1, 3), np.ones(y.size // 3)] @ Mx


err0 = np.abs(a_s - b_s).mean()
err1 = np.abs(corregir(a_s) - b_s).mean()
print(f"error de color antes {err0:.2f} -> despues {err1:.2f}")
# Resultado: la expandida NO cambio los valores, solo perdio el perfil ICC (Display P3) ->
# se ve lavada. No se aplica correccion numerica; el perfil se arregla en el paso 4.
ec = e

# --- 2) centro = pintura original, costura suave de F px
F = 28
mask = np.zeros(e.shape[:2], np.float32)
mask[PY:PY + PH, PX + F:PX + PW - F] = 1
ramp = (np.arange(F) + 0.5) / F
mask[PY:PY + PH, PX:PX + F] = ramp
mask[PY:PY + PH, PX + PW - F:PX + PW] = ramp[::-1]
o_full = ec.copy()
o_full[PY:PY + PH, PX:PX + PW] = o_reg
res = ec * (1 - mask[..., None]) + o_full * mask[..., None]
res = Image.fromarray(np.clip(res, 0, 255).astype(np.uint8))

# --- 3) a 2160x1440 sin recortar
k = min(SW / res.width, SH / res.height)
nw, nh = round(res.width * k), round(res.height * k)
red = res.resize((nw, nh), Image.LANCZOS)
lienzo = Image.new("RGB", (SW, SH))
ox, oy = (SW - nw) // 2, (SH - nh) // 2
lienzo.paste(red, (ox, oy))
if ox > 0:                                           # reflejar el borde generado (pocos px)
    lienzo.paste(red.crop((0, 0, ox, nh)).transpose(Image.FLIP_LEFT_RIGHT), (0, oy))
    rest = SW - ox - nw
    lienzo.paste(red.crop((nw - rest, 0, nw, nh)).transpose(Image.FLIP_LEFT_RIGHT), (ox + nw, oy))
# --- 4) perfil de color: los valores estan en el espacio del ORIGINAL (Display P3 en fotos
# de iPhone). xfdesktop no gestiona color -> convertir a sRGB para que se vea como el original.
import io
from PIL import ImageCms
icc = O.info.get("icc_profile")
if icc:
    src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    dst = ImageCms.createProfile("sRGB")
    lienzo = ImageCms.profileToProfile(lienzo, src, dst, renderingIntent=ImageCms.Intent.PERCEPTUAL, outputMode="RGB")
    print("convertido", ImageCms.getProfileDescription(src).strip(), "-> sRGB")
lienzo.save(out_p, icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
print("ok", out_p, "escala", round(k, 4), "pintura en pantalla x", round(ox + PX * k), "-", round(ox + (PX + PW) * k),
      "relleno lateral", ox)
