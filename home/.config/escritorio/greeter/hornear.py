#!/usr/bin/env python3
"""Pre-calcula las capas del tema "dune" para que el greeter no use filtros CSS en vivo.

Antes: fondo y figura con filter: brightness(.6) saturate(.82) blur(3px) + capa "luna" (mix-blend screen)
+ capa "vineta", todo calculado por QtWebEngine en cada cuadro. Ahora son imagenes fijas y la
transicion dia -> noche es solo un fundido de opacidad (lo mas barato que hay en una GPU).

Salida en dune/img/:
  fondo.jpg         el fondo de pantalla del escritorio, tal cual (cuadro final = escritorio)
  fondo-noche.jpg   noche + luna + vineta horneadas
  figura-noche.png  la figura con noche + vineta (la luna quedaba detras de ella) (PAD px de margen para el desenfoque)
  raiz.png          copia exacta del fondo para la ventana raiz de X (lo pinta feh antes del greeter)
"""
import sys
import numpy as np
from PIL import Image, ImageFilter

FONDO = "@HOME@/Imágenes/dune wallp/fondo-dune-luna-2160x1440.png"
IMG = "@HOME@/.config/escritorio/greeter/dune/img/"
FIG_XY = (975, 365)
PAD = 12
W, H = 2160, 1440


def noche_rgb(rgb):
    """brightness(0.6) saturate(0.82), espacio sRGB como en Chromium."""
    s = 0.82
    m = np.array([[0.213 + 0.787 * s, 0.715 - 0.715 * s, 0.072 - 0.072 * s],
                  [0.213 - 0.213 * s, 0.715 + 0.285 * s, 0.072 - 0.072 * s],
                  [0.213 - 0.213 * s, 0.715 - 0.715 * s, 0.072 + 0.928 * s]])
    return np.clip((rgb * 0.6) @ m.T, 0, 1)


def desenfocar(arr, sigma=3.0):
    """gaussiano separable (bordes replicados), en float."""
    r = int(3 * sigma + 0.5)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
    out = np.pad(arr, ((r, r), (r, r), (0, 0)), mode="edge")
    acc = np.zeros((out.shape[0], arr.shape[1], arr.shape[2]), np.float32)
    for i, w in enumerate(k):
        acc += w * out[:, i:i + arr.shape[1]]
    res = np.zeros_like(arr)
    for i, w in enumerate(k):
        res += w * acc[i:i + arr.shape[0]]
    return res


def efectos(rgb, ox, oy, luna=True):
    """luna (screen, opcional) + vineta sobre rgb (h, w, 3) colocado en (ox, oy) de la escena."""
    h, w = rgb.shape[:2]
    yy, xx = np.mgrid[oy:oy + h, ox:ox + w].astype(np.float32) + 0.5
    # luna: radial-gradient(circle 470px at 1080px 492px, rgba(255,244,226,.22), rgba(255,230,200,.07) 70%, transparent)
    t = np.clip(np.hypot(xx - 1080, yy - 492) / 470.0, 0, 1)
    c0 = np.array([255, 244, 226]) / 255.0 * 0.22          # premultiplicado
    c1 = np.array([255, 230, 200]) / 255.0 * 0.07
    a0, a1 = 0.22, 0.07
    u = np.clip(t / 0.7, 0, 1)[..., None]
    v = np.clip((t - 0.7) / 0.3, 0, 1)[..., None]
    pre = np.where(t[..., None] < 0.7, c0 + (c1 - c0) * u, c1 * (1 - v))
    a = np.where(t < 0.7, a0 + (a1 - a0) * u[..., 0], a1 * (1 - v[..., 0]))[..., None]
    cs = np.divide(pre, a, out=np.zeros_like(pre), where=a > 0)
    if luna:
        rgb = rgb + a * (cs - rgb * cs)                      # mezcla screen con alfa
    # vineta: radial-gradient(ellipse 1500px 1100px at 50% 52%, transparent 45%, rgba(8,2,0,.55) 100%)
    r = np.hypot((xx - W * 0.5) / 1500.0, (yy - H * 0.52) / 1100.0)
    av = (np.clip((r - 0.45) / 0.55, 0, 1) * 0.55)[..., None]
    rgb = rgb * (1 - av) + np.array([8, 2, 0]) / 255.0 * av
    return np.clip(rgb, 0, 1)


def main():
    fondo = Image.open(FONDO).convert("RGB")
    assert fondo.size == (W, H), fondo.size
    fondo.save(IMG + "raiz.png", optimize=False, compress_level=1)
    fondo.save(IMG + "fondo.jpg", quality=95, subsampling=0)

    f = np.asarray(fondo, np.float32) / 255.0
    fn = efectos(desenfocar(noche_rgb(f)), 0, 0)
    Image.fromarray((fn * 255 + 0.5).astype(np.uint8)).save(IMG + "fondo-noche.jpg", quality=92, subsampling=0)

    fig = Image.open(IMG + "figura.png").convert("RGBA")
    a = np.asarray(fig, np.float32) / 255.0
    a = np.pad(a, ((PAD, PAD), (PAD, PAD), (0, 0)))
    al = a[..., 3:4]
    pre = np.concatenate([noche_rgb(a[..., :3]) * al, al], axis=2)   # desenfoque en premultiplicado
    pre = desenfocar(pre)
    al = np.clip(pre[..., 3:4], 0, 1)
    rgb = np.divide(pre[..., :3], al, out=np.zeros_like(pre[..., :3]), where=al > 1e-4)
    rgb = efectos(np.clip(rgb, 0, 1), FIG_XY[0] - PAD, FIG_XY[1] - PAD, luna=False)   # la luna iba detras de la figura
    out = np.concatenate([rgb, al], axis=2)
    Image.fromarray((out * 255 + 0.5).astype(np.uint8), "RGBA").save(IMG + "figura-noche.png", optimize=True)

    # comprobacion: la figura de dia debe coincidir con el fondo de pantalla
    fd = np.asarray(fig, np.float32)
    zona = np.asarray(fondo, np.float32)[FIG_XY[1]:FIG_XY[1] + fig.height, FIG_XY[0]:FIG_XY[0] + fig.width]
    m = fd[..., 3] > 250
    print("figura vs fondo (px opacos): dif media %.2f" % np.abs(fd[..., :3][m] - zona[m]).mean())


if __name__ == "__main__":
    sys.exit(main())
