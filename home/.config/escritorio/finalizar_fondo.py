#!/usr/bin/env python3
"""Fondo final a partir de una expansion con IA + la pintura original.
- AMPLIA el conjunto (figura mas grande) y encuadra 2160x1440 (recorta sobre todo abajo)
- centro = pintura ORIGINAL a su escala (definicion completa), costura suave
- lados IA "humanizados": se les añade la textura fina de la pintura (grano, motas,
  pincelada seca) en la cantidad que le falta a cada altura, sacada de franjas de cielo
  de la propia pintura; y un poco de su microcontraste
- Display P3 -> sRGB (el escritorio no gestiona color)
Uso: finalizar_fondo.py EXPANDIDA ORIGINAL SALIDA PX PY PW PH [AMPLIA=1.15] [CORTE_SUP=40]"""
import io
import sys
import numpy as np
from PIL import Image, ImageCms, ImageFilter

exp_p, ori_p, out_p = sys.argv[1:4]
PX, PY, PW, PH = map(int, sys.argv[4:8])
AMPLIA = float(sys.argv[8]) if len(sys.argv) > 8 else 1.15
CORTE_SUP = int(sys.argv[9]) if len(sys.argv) > 9 else 40
SW, SH = 2160, 1440
rng = np.random.default_rng(11)

E = Image.open(exp_p).convert("RGB")
O = Image.open(ori_p)
icc = O.info.get("icc_profile")
O = O.convert("RGB")

k = SH / E.height * AMPLIA                       # escala final de la expandida
EW, EH = round(E.width * k), round(E.height * k)
e = np.asarray(E.resize((EW, EH), Image.LANCZOS)).astype(np.float32)
px, py, pw, ph = round(PX * k), round(PY * k), round(PW * k), round(PH * k)
o = np.asarray(O.resize((pw, ph), Image.LANCZOS)).astype(np.float32)

# --- textura fina de la pintura vs de los lados
def fino(a, r=1.6):
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return a - np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32)


hf_o = fino(o)
hf_e = fino(e)
CI = (40, 40 + round(0.10 * pw))                 # franjas de cielo de la pintura (sin luna)
CD = (pw - 40 - round(0.10 * pw), pw - 40)
banco = np.concatenate([hf_o[:, CI[0]:CI[1]], hf_o[:, CD[0]:CD[1]]], axis=1)


def energia(hf, x0, x1):
    """desviacion de la textura por fila (suavizada en vertical)"""
    s = hf[:, x0:x1].std(axis=(1, 2))
    kern = np.ones(41) / 41
    return np.convolve(np.pad(s, 20, mode="edge"), kern, mode="valid")


obj = (energia(hf_o, *CI) + energia(hf_o, *CD)) / 2          # lo que tiene la pintura
lados = np.zeros(e.shape[:2], bool)
lados[:, :px] = True
lados[:, px + pw:] = True
tiene = (energia(hf_e, 0, max(1, px - 10)) + energia(hf_e, px + pw + 10, EW)) / 2
falta = np.sqrt(np.clip(obj ** 2 - tiene ** 2, 0, None))     # se suman en cuadratura
gan = falta / np.maximum(banco.std(axis=(1, 2)), 1e-3)
gan = np.convolve(np.pad(gan, 20, mode="edge"), np.ones(41) / 41, mode="valid")


def textura(ancho):
    cols, x = [], 0
    bw = banco.shape[1]
    while x < ancho:
        w = int(rng.integers(60, min(140, bw)))
        a = int(rng.integers(0, bw - w))
        t = banco[:, a:a + w]
        if rng.random() < 0.5:
            t = t[:, ::-1]
        t = np.roll(t, int(rng.integers(-25, 25)), axis=0)
        cols.append(t)
        x += w
    t = np.concatenate(cols, axis=1)[:, :ancho]
    # fundir las uniones entre tiras: desenfoque horizontal minimo no; basta con el cruce aleatorio
    return t


tex = np.zeros_like(e)
tex[:, :px] = textura(px)
tex[:, px + pw:] = textura(EW - px - pw)
e2 = e + tex * gan[:, None, None]
# microcontraste de la pintura en los lados (la IA sale algo "plana")
blur20 = np.asarray(Image.fromarray(np.clip(e2, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))).astype(np.float32)
e2 = np.where(lados[..., None], e2 + (e2 - blur20) * 0.18, e2)
# entrada suave del retoque desde la costura (no tocar junto a la pintura de golpe)
d = np.minimum(np.abs(np.arange(EW) - px), np.abs(np.arange(EW) - (px + pw))).astype(np.float32)
w_l = np.clip(d / 40, 0, 1)[None, :, None] * lados[..., None]
e = e * (1 - w_l) + e2 * w_l

# --- centro: la pintura original
F = 30
m = np.zeros(e.shape[:2], np.float32)
ramp = (np.arange(F) + 0.5) / F
m[py:py + ph, px + F:px + pw - F] = 1
m[py:py + ph, px:px + F] = ramp
m[py:py + ph, px + pw - F:px + pw] = ramp[::-1]
full = e.copy()
full[py:py + ph, px:px + pw] = o
e = e * (1 - m[..., None]) + full * m[..., None]

# --- encuadre 2160x1440
x0 = round(px + 752 * pw / 1500 - SW / 2)        # luna centrada en la pantalla
x0 = max(0, min(EW - SW, x0))
y0 = CORTE_SUP
res = Image.fromarray(np.clip(e[y0:y0 + SH, x0:x0 + SW], 0, 255).astype(np.uint8))

# --- color
srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
if icc:
    src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    res = ImageCms.profileToProfile(res, src, srgb, renderingIntent=ImageCms.Intent.PERCEPTUAL, outputMode="RGB")
res.save(out_p, icc_profile=srgb.tobytes())
cx, cy, r = 752, 704, 563                         # luna en el original
s_o = pw / 1500
print("ok", out_p, f"escala pintura {s_o:.3f}", "luna centro", round(px - x0 + cx * s_o), round(py - y0 + cy * s_o),
      "radio", round(r * s_o), "| recorte abajo", EH - y0 - SH, "px, lados", x0, "px")
