"""Forma F con boca 2 (barbas): la cola ya no se escapa, sigue pegada a la curva del planeta.
Colores algo mas ricos (lomo dorado, vientre tostado) y 5 pieles ligeras.
python3 cola.py -> P1..P5.png + hoja-p.png"""
import math, cairo
from maquetas import lienzo, suave, hx, S, C, NAR
from forma import arrakis, mascara, boca_anillos

PAL = [(0, "#ffc45c"), (.2, "#ffa52c"), (.5, "#f57d14"), (.8, "#dc5410"), (1, "#b23a0c")]
CREMA = hx("#fcf2d9")


def col(t):
    for (t0, c0), (t1, c1) in zip(PAL, PAL[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            a, b = hx(c0), hx(c1)
            return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))
    return hx(PAL[-1][1])


def icono(piel, boca=boca_anillos, cx=C + 8, cy=268, r=104):
    s, cr = lienzo()
    A0 = math.radians(232)
    A1 = A0 - math.radians(326)
    N = 260

    def ancho(t):
        return 4 + 100 * (1 - t) ** .8 * (1 - .18 * math.sin(math.pi * t))

    def eje(t):                            # el borde interior queda siempre sobre el contorno del planeta
        return A0 + (A1 - A0) * t, r - 4 + .3 * ancho(t)

    def punto(t, f):                       # f: -0.5 vientre (interior) .. 0.5 lomo (exterior)
        a, rr = eje(t)
        return cx + (rr + f * ancho(t)) * math.cos(a), cy + (rr + f * ancho(t)) * math.sin(a)

    po = [punto(k / N, .5) for k in range(N + 1)]
    pi = [punto(k / N, -.5) for k in range(N + 1)]

    def cuerpo(c):
        c.move_to(*po[0])
        for p in po[1:]:
            c.line_to(*p)
        for p in reversed(pi):
            c.line_to(*p)
        c.close_path()

    a0, r0 = eje(0)
    w0 = ancho(0)
    hxx, hyy = cx + r0 * math.cos(a0), cy + r0 * math.sin(a0)

    def cabeza_forma(c):
        c.save(); c.translate(hxx, hyy); c.rotate(a0); c.scale(w0 / 2 + 3, (w0 / 2 + 3) * .62)
        c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()

    suave(s, hx("#f3cfa2"), 24, .30, lambda c: (c.arc(cx, cy, r, 0, 6.3), c.fill()))
    suave(s, NAR, 22, .55, lambda c: (cuerpo(c), c.fill(), cabeza_forma(c), c.fill()))
    arrakis(cr, cx, cy, r)
    sm = mascara(lambda c: (cuerpo(c), c.fill()), 12)
    cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
    cr.set_source_rgba(.25, .1, .02, .5); cr.mask_surface(sm, 3, 7); cr.restore()
    # degradado a lo largo
    for k in range(N):
        cr.move_to(*po[k]); cr.line_to(*po[min(N, k + 2)]); cr.line_to(*pi[min(N, k + 2)]); cr.line_to(*pi[k])
        cr.close_path(); cr.set_source_rgb(*col(k / N)); cr.fill()
    cr.save(); cuerpo(cr); cr.clip()
    # volumen: vientre tostado pegado al planeta, lomo dorado
    g = cairo.RadialGradient(cx, cy, r - 20, cx, cy, r + 90)
    g.add_color_stop_rgba(0, .35, .08, 0, .45); g.add_color_stop_rgba(.35, .5, .15, 0, .08)
    g.add_color_stop_rgba(.7, 1, .8, .4, .04); g.add_color_stop_rgba(1, 1, .85, .5, .12)
    cr.set_source(g); cr.paint()
    piel(cr, punto, ancho, N)
    # brillo del lomo
    cr.set_line_width(5)
    for k in range(4, N - 40):
        (cr.move_to if k == 4 else cr.line_to)(*punto(k / N, .3))
    cr.set_source_rgba(1, .96, .82, .38); cr.stroke()
    cr.restore()
    # cabeza
    cr.save(); cr.translate(hxx, hyy); cr.rotate(a0); cr.scale(w0 / 2 + 3, (w0 / 2 + 3) * .62)
    boca(cr)
    cr.restore()
    cabeza_forma(cr)
    cr.set_source_rgba(1, .96, .85, .55); cr.set_line_width(2); cr.stroke()
    return s


# ---------------- pieles (todas ligeras) ----------------
def liso(cr, punto, ancho, N):
    pass


def anillos(cr, punto, ancho, N):
    """segmentos finos, cada vez mas juntos hacia la cola"""
    t = .06
    while t < .95:
        cr.move_to(*punto(t, -.5)); cr.line_to(*punto(t, .5))
        t += .045 * (1 - t * .6)
    cr.set_source_rgba(.45, .12, 0, .22); cr.set_line_width(2.2); cr.stroke()


def surcos(cr, punto, ancho, N):
    """dos surcos a lo largo, como las vetas del pelaje"""
    for f in (-.12, .12):
        for k in range(6, N - 50):
            (cr.move_to if k == 6 else cr.line_to)(*punto(k / N, f))
        cr.set_source_rgba(.5, .14, 0, .2); cr.set_line_width(2); cr.stroke()


def escamas(cr, punto, ancho, N):
    """anillos suaves + una fila de placas claras en el lomo"""
    anillos(cr, punto, ancho, N)
    t = .08
    while t < .85:
        x, y = punto(t, .36); w = ancho(t)
        cr.new_sub_path(); cr.arc(x, y, max(1.2, w * .045), 0, 2 * math.pi)
        t += .045 * (1 - t * .6)
    cr.set_source_rgba(1, .9, .65, .45); cr.fill()


def polvo(cr, punto, ancho, N):
    """anillos suaves + polvo de arena pegado al vientre"""
    anillos(cr, punto, ancho, N)
    import random
    rnd = random.Random(7)
    for _ in range(260):
        t = rnd.random() * .9
        f = -.5 + rnd.random() ** 2 * .45
        x, y = punto(t, f)
        cr.arc(x, y, .6 + rnd.random() * 1.1, 0, 2 * math.pi)
        cr.set_source_rgba(.98, .86, .62, .25 + rnd.random() * .3); cr.fill()


PIELES = [("1", "LISO", liso), ("2", "ANILLOS", anillos), ("3", "SURCOS", surcos),
          ("4", "PLACAS", escamas), ("5", "POLVO", polvo)]

if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, p in PIELES:
        im = icono(p); im.write_to_png(f"P{k}.png"); ims.append((k, nom, im))
    cw, ch = 330, 420
    out = cairo.ImageSurface(cairo.FORMAT_ARGB32, cw * 3, ch * 2); oc = cairo.Context(out)
    oc.set_source_rgb(*hx("#3a1a0c")); oc.paint()
    for i, (k, nom, im) in enumerate(ims):
        x, y = (i % 3) * cw, (i // 3) * ch
        oc.save(); oc.translate(x + 25, y + 15); oc.scale(280 / S, 280 / S); oc.set_source_surface(im, 0, 0); oc.paint(); oc.restore()
        for tam, px in ((56, 40), (32, 120), (24, 175)):
            oc.save(); oc.translate(x + px, y + 315); oc.scale(tam / S, tam / S); oc.set_source_surface(im, 0, 0)
            oc.get_source().set_filter(cairo.FILTER_GOOD); oc.paint(); oc.restore()
        lay = PangoCairo.create_layout(oc)
        fd = Pango.FontDescription("Overpass Bold"); fd.set_absolute_size(15 * Pango.SCALE); lay.set_font_description(fd)
        lay.set_text(f"{k} · {nom}", -1); oc.move_to(x + 40, y + 385); oc.set_source_rgb(*CREMA); PangoCairo.show_layout(oc, lay)
    out.write_to_png("hoja-p.png")
    print("ok")
