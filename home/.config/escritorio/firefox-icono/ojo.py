"""Logo 1 tal cual + ojo ibad: se tiñe el ojo del propio dibujo (misma forma), sin brillo fuerte.
python3 ojo.py -> O1..O3.png + hoja-o.png"""
import numpy as np
from PIL import Image
from logo import recorte, componer

OX, OY = 228, 154                     # desplazamiento del recorte respecto al original
CX, CY = 685, 380                     # centro del ojo en el original


def tenir(lg, iris, pupila, brillo):
    a = np.asarray(lg).astype(float)
    x0, x1, y0, y1 = 660 - OX, 710 - OX, 360 - OY, 398 - OY
    z = a[y0:y1, x0:x1]
    lum = z[..., :3].sum(2)
    m = np.clip((400 - lum) / 300, 0, 1)[..., None]              # 1 = interior oscuro del ojo
    yy, xx = np.mgrid[y0:y1, x0:x1]
    d = np.clip(np.hypot((xx + OX - CX) / 15, (yy + OY - CY) / 11), 0, 1)[..., None]
    col = np.array(pupila) * (1 - d) ** 0 * 0 + (np.array(pupila) + (np.array(iris) - np.array(pupila)) * np.clip(d * 1.6 - .25, 0, 1))
    if brillo:                                                    # reflejo minimo arriba-dcha
        h = np.clip(1 - np.hypot((xx + OX - (CX + 5)) / 3.2, (yy + OY - (CY - 5)) / 2.6), 0, 1)[..., None]
        col = col + (np.array([210, 228, 245]) - col) * h * brillo
    z[..., :3] = z[..., :3] * (1 - m) + col * m
    a[y0:y1, x0:x1] = z
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGBA")


V = [("1", "SUTIL", dict(iris=(30, 78, 150), pupila=(10, 20, 44), brillo=.0)),
     ("2", "MEDIO", dict(iris=(38, 98, 182), pupila=(10, 24, 56), brillo=.5)),
     ("3", "CLARO", dict(iris=(52, 122, 210), pupila=(12, 30, 70), brillo=.7))]

if __name__ == "__main__":
    lg = recorte()
    hoja = Image.new("RGBA", (3 * 340, 640), (58, 26, 12, 255))
    for i, (k, nom, kw) in enumerate(V):
        im = componer(tenir(lg, **kw), 352); im.save(f"O{k}.png")
        hoja.alpha_composite(im.resize((300, 300), Image.LANCZOS), (i * 340 + 20, 10))
        z = im.crop((228, 141, 318, 197)).resize((300, 187), Image.LANCZOS)
        hoja.alpha_composite(z, (i * 340 + 20, 325))
        for tam, px in ((56, 30), (32, 130), (24, 200)):
            hoja.alpha_composite(im.resize((tam, tam), Image.LANCZOS), (i * 340 + px, 540))
    hoja.save("hoja-o.png"); print("ok")
