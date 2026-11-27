"""Mejoras del logo descargado (raton del desierto + planeta) como icono del dock.
python3 logo.py -> L1..L5.png + hoja-l.png"""
import colorsys, math
import numpy as np
import cairo
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageChops
from maquetas import lienzo, hx, S

ORIG = "logo-raton.png"
BG = np.array([18, 24, 39])


def recorte():
    """RGBA sin el fondo azul noche (relleno por inundacion desde fuera: el ojo se conserva)."""
    im = Image.open(ORIG).convert("RGB")
    a = np.asarray(im).astype(int)
    d = np.abs(a - BG).sum(2)
    fondo = Image.fromarray(((d < 70) * 255).astype(np.uint8)).copy()
    for p in ((0, 0), (1253, 0), (0, 1253), (1253, 1253)):
        ImageDraw.floodfill(fondo, p, 128)
    f = np.asarray(fondo)
    ext = (f == 128)
    # huecos cerrados grandes (entre cola y planeta) tambien son fondo; el ojo y la boca no
    alfa = np.where(ext, np.clip((d - 40) / 60, 0, 1), 1.0)
    alfa = Image.fromarray((alfa * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(.6))
    # descontaminar: quitar el azul del borde semitransparente
    rgb = a.astype(float)
    al = np.asarray(alfa).astype(float)[..., None] / 255
    rgb = np.where(al > .02, (rgb - BG * (1 - al)) / np.maximum(al, .02), 0).clip(0, 255)
    out = Image.fromarray(rgb.astype(np.uint8)).convert("RGBA"); out.putalpha(alfa)
    return out.crop((228, 154, 1058, 1041))      # caja del dibujo + margen


def a_dune(im, fuerza=1.0):
    """rojos/rosas -> naranja especia; un pelo mas de calor en el planeta"""
    a = np.asarray(im).astype(float) / 255
    r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
    mx, mn = a[..., :3].max(2), a[..., :3].min(2)
    h = np.zeros_like(mx); dl = np.maximum(mx - mn, 1e-6)
    h = np.where(mx == r, ((g - b) / dl) % 6, np.where(mx == g, (b - r) / dl + 2, (r - g) / dl + 4)) / 6
    s = np.where(mx > 0, dl / np.maximum(mx, 1e-6), 0); v = mx
    hd = h * 360
    rosa = (hd > 300) | (hd < 22)
    obj = 22 / 360
    k = fuerza * np.clip(np.where(hd > 300, (hd - 300) / 40, 1 - hd / 22 * .5), 0, 1)
    hn = np.where(rosa, (np.where(hd > 300, hd - 360, hd) / 360) * (1 - k) + obj * k, h) % 1
    # hsv -> rgb
    i = np.floor(hn * 6).astype(int) % 6; f = hn * 6 - np.floor(hn * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    rr = np.choose(i, [v, q, p, p, t, v]); gg = np.choose(i, [t, v, v, q, p, p]); bb = np.choose(i, [p, p, t, v, v, q])
    o = np.stack([rr, gg, bb, al], -1)
    return Image.fromarray((o * 255).clip(0, 255).astype(np.uint8), "RGBA")


def halo(im, color, radio, alfa):
    m = im.getchannel("A").filter(ImageFilter.GaussianBlur(radio))
    m = m.point(lambda x: int(x * alfa))
    capa = Image.new("RGBA", im.size, color + (0,)); capa.putalpha(m)
    return capa


def fondo():
    s, cr = lienzo()
    s.write_to_png("/tmp/base.png")
    return Image.open("/tmp/base.png").convert("RGBA")


def componer(logo, tam=360, dy=4, halos=(), extra=None):
    base = fondo()
    w, h = logo.size; k = tam / max(w, h)
    lg = logo.resize((round(w * k), round(h * k)), Image.LANCZOS)
    x, y = (S - lg.width) // 2, (S - lg.height) // 2 + dy
    capa = Image.new("RGBA", (S, S), (0, 0, 0, 0)); capa.paste(lg, (x, y), lg)
    for col, rad, al in halos:
        base = Image.alpha_composite(base, halo(capa, col, rad, al))
    base = Image.alpha_composite(base, capa)
    if extra:
        base = extra(base, k, x, y)
    # recortar al squircle (los halos no salen del cristal)
    mask = fondo().getchannel("A")
    base.putalpha(ImageChops.multiply(base.getchannel("A"), mask))
    return base


def ojo_azul(base, k, x, y):
    """ojos azul-en-azul de la especia: el ojo del dibujo (aprox. 685,380 en el original)"""
    ex, ey = x + (686 - 228) * k, y + (379 - 154) * k
    gl = Image.new("RGBA", base.size, (0, 0, 0, 0)); d = ImageDraw.Draw(gl)
    R = 15 * k
    d.ellipse((ex - R * 2.2, ey - R * 2.2, ex + R * 2.2, ey + R * 2.2), fill=(70, 170, 255, 120))
    gl = gl.filter(ImageFilter.GaussianBlur(R * 1.2))
    base = Image.alpha_composite(base, gl)
    d = ImageDraw.Draw(base)
    d.ellipse((ex - R * 1.05, ey - R * .62, ex + R * 1.05, ey + R * .62), fill=(40, 140, 255, 255))
    d.ellipse((ex - R * .45, ey - R * .45, ex + R * .45, ey + R * .45), fill=(10, 40, 110, 255))
    d.ellipse((ex - R * .1 + R * .25, ey - R * .35, ex + R * .2 + R * .25, ey - R * .05), fill=(230, 245, 255, 255))
    return base


def variantes():
    lg = recorte()
    dune = a_dune(lg)
    viva = ImageEnhance.Contrast(ImageEnhance.Color(dune).enhance(1.15)).enhance(1.08)
    nitida = viva.filter(ImageFilter.UnsharpMask(2, 80, 2))
    NAR, ARE = (255, 120, 20), (243, 207, 162)
    return [
        ("1", "TAL CUAL", componer(lg, 352)),
        ("2", "PALETA DUNE", componer(dune, 352, halos=[(NAR, 18, .35)])),
        ("3", "BRILLO", componer(viva, 360, halos=[(NAR, 26, .45), (ARE, 8, .18)])),
        ("4", "GRANDE", componer(nitida, 404, dy=6, halos=[(NAR, 20, .35)])),
        ("5", "OJO IBAD", componer(viva, 360, halos=[(NAR, 26, .45)], extra=ojo_azul)),
    ]


if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    vs = variantes()
    for k, nom, im in vs:
        im.save(f"L{k}.png")
    cw, ch = 330, 420
    hoja = Image.new("RGBA", (cw * 3, ch * 2), (58, 26, 12, 255))
    for i, (k, nom, im) in enumerate(vs):
        x, y = (i % 3) * cw, (i // 3) * ch
        g = im.resize((280, 280), Image.LANCZOS); hoja.alpha_composite(g, (x + 25, y + 15))
        for tam, px in ((56, 40), (32, 120), (24, 175)):
            hoja.alpha_composite(im.resize((tam, tam), Image.LANCZOS), (x + px, y + 315))
    hoja.alpha_composite(Image.open(ORIG).convert("RGBA").resize((280, 280), Image.LANCZOS), (2 * cw + 25, ch + 15))
    hoja.save("hoja-l.png")
    s = cairo.ImageSurface.create_from_png("hoja-l.png"); oc = cairo.Context(s)
    for i, (k, nom, im) in enumerate(vs + [("0", "ORIGINAL", None)]):
        x, y = (i % 3) * cw, (i // 3) * ch
        lay = PangoCairo.create_layout(oc)
        fd = Pango.FontDescription("Overpass Bold"); fd.set_absolute_size(15 * Pango.SCALE); lay.set_font_description(fd)
        lay.set_text(f"{k} · {nom}", -1); oc.move_to(x + 40, y + 385); oc.set_source_rgb(*hx("#fcf2d9")); PangoCairo.show_layout(oc, lay)
    s.write_to_png("hoja-l.png")
    print("ok")
