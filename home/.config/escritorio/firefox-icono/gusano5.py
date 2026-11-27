"""Base: version 3 (boca de perfil) mas naranja, planeta arena de Arrakis, invertida (cabeza a la
izquierda). 5 mejoras del gusano. -> G1..G5.png + hoja-g.png"""
import math, random, cairo
from envuelto import A2, hx, S
NARANJA = [(0, "#ffb84a"), (.2, "#ff9a1f"), (.45, "#f2760a"), (.75, "#d24c0a"), (1, "#962808")]
BASE = dict(boca="perfil", RB=60, planeta="arrakis", pal=NARANJA)


def punto(ctx, t, f):
    """punto del cuerpo en t (0 cabeza .. 1 cola) a la fraccion f del ancho (-.5 interior .. .5 exterior)."""
    a, rr = ctx["eje"](t)
    w = ctx["ancho"](t)
    return ctx["cx"] + (rr + w * f) * math.cos(a), ctx["cy"] + (rr + w * f) * math.sin(a)


# 1 · PLACAS: anillos como placas acorazadas con relieve (sombra en la junta, luz en el centro)
def placas(cr, ctx):
    n = 14
    for k in range(n):
        t0, t1 = .06 + k / n * .82, .06 + (k + 1) / n * .82
        tm = (t0 + t1) / 2
        p0i, p0o = punto(ctx, t0, -.5), punto(ctx, t0, .5)
        pmi, pmo = punto(ctx, tm, -.5), punto(ctx, tm, .5)
        # junta oscura
        cr.move_to(*p0i); cr.line_to(*p0o)
        cr.set_source_rgba(.28, .07, 0, .55); cr.set_line_width(3.2); cr.stroke()
        # brillo de la placa justo detras de la junta
        q0i, q0o = punto(ctx, t0 + .012, -.42), punto(ctx, t0 + .012, .42)
        cr.move_to(*q0i); cr.line_to(*q0o)
        cr.set_source_rgba(1, .9, .7, .35); cr.set_line_width(2); cr.stroke()
        # sombra suave hacia la siguiente junta
        g = cairo.LinearGradient(*pmo, *punto(ctx, t1, .5))
        g.add_color_stop_rgba(0, 0, 0, 0, 0); g.add_color_stop_rgba(1, .3, .08, 0, .25)
        cr.move_to(*pmi); cr.line_to(*pmo); cr.line_to(*punto(ctx, t1, .5)); cr.line_to(*punto(ctx, t1, -.5)); cr.close_path()
        cr.set_source(g); cr.fill()


# 2 · PIEL: textura granulada (escamas de arena) y lomo con brillo
def piel(cr, ctx):
    rnd = random.Random(7)
    for _ in range(1400):
        t = rnd.random() * .93
        f = rnd.uniform(-.48, .48)
        x, y = punto(ctx, t, f)
        rr = rnd.uniform(.8, 2.2) * (1 - t * .6)
        cr.arc(x, y, rr, 0, 6.3)
        if rnd.random() < .55:
            cr.set_source_rgba(.35, .1, 0, .28)
        else:
            cr.set_source_rgba(1, .88, .62, .30)
        cr.fill()
    for k in range(4, 200, 18):                      # anillos finos
        t = k / 220
        cr.move_to(*punto(ctx, t, -.5)); cr.line_to(*punto(ctx, t, .5))
        cr.set_source_rgba(.3, .08, 0, .25); cr.set_line_width(1.6); cr.stroke()


# 3 · PETALOS: la boca se abre en tres petalos (como el gusano de la pelicula)
def petalos(cr, ctx):
    hx_, hy_, RB = ctx["hxx"], ctx["hyy"], ctx["RB"]
    fuera = ctx["a0"]                               # direccion planeta -> cabeza
    for k, da in enumerate((-1.25, 0, 1.25)):
        t = fuera + da
        cr.save(); cr.translate(hx_, hy_); cr.rotate(t)
        L, A_ = RB * 1.75, RB * .62
        cr.move_to(RB * .35, -A_)
        cr.curve_to(RB * 1.0, -A_ * 1.15, L * .92, -A_ * .55, L, 0)
        cr.curve_to(L * .92, A_ * .55, RB * 1.0, A_ * 1.15, RB * .35, A_)
        cr.close_path()
        g = cairo.LinearGradient(RB * .3, 0, L, 0)
        g.add_color_stop_rgb(0, *hx("#e8700a")); g.add_color_stop_rgb(.6, *hx("#ffa531")); g.add_color_stop_rgb(1, *hx("#ffd88a"))
        cr.set_source(g); cr.fill_preserve()
        cr.set_source_rgba(.35, .1, 0, .55); cr.set_line_width(2.2); cr.stroke()
        # nervio central y dientes por los bordes
        cr.move_to(RB * .5, 0); cr.line_to(L * .9, 0)
        cr.set_source_rgba(.4, .12, 0, .35); cr.set_line_width(1.6); cr.stroke()
        for d in range(4):
            u = RB * (.75 + d * .26)
            for sg in (-1, 1):
                y0 = sg * A_ * (1 - (u - RB * .35) / (L - RB * .35)) * .78
                cr.move_to(u - 4, y0); cr.line_to(u, y0 - sg * 8); cr.line_to(u + 4, y0); cr.close_path()
                cr.set_source_rgb(*hx("#fcf2d9")); cr.fill()
        cr.restore()


# 4 · CRESTAS: jorobas en el lomo (borde exterior), una por segmento
def crestas(cr, ctx):
    for k in range(12):
        t = .07 + k * .065
        if t > .86:
            break
        a, rr = ctx["eje"](t)
        w = ctx["ancho"](t)
        x, y = punto(ctx, t, .5)
        h = 3 + w * .16
        cr.save(); cr.translate(x, y); cr.rotate(a)
        cr.move_to(-1, -h * 1.2); cr.curve_to(h * .9, -h * .9, h * .9, h * .9, -1, h * 1.2); cr.close_path()
        cr.restore()
        cr.set_source_rgb(*ctx["col"](t * .9)); cr.fill_preserve()
        cr.set_source_rgba(.32, .08, 0, .45); cr.set_line_width(1.6); cr.stroke()


# 5 · ARENA: el gusano levanta arena: chorros de granos al salir del planeta y tras la cola
def arena_viva(cr, ctx):
    rnd = random.Random(3)
    for _ in range(260):
        t = rnd.uniform(.05, .98)
        a, rr = ctx["eje"](t)
        w = ctx["ancho"](t)
        f = .5 + rnd.expovariate(3) * .9
        d = (rr + w * f)
        x, y = ctx["cx"] + d * math.cos(a), ctx["cy"] + d * math.sin(a)
        x += rnd.gauss(0, 3); y += rnd.gauss(0, 3)
        rr_ = rnd.uniform(.8, 2.4)
        cr.arc(x, y, rr_, 0, 6.3)
        cr.set_source_rgba(*hx(rnd.choice(["#fcf2d9", "#f2cf94", "#ffb84a"])), rnd.uniform(.25, .8)); cr.fill()
    for _ in range(90):                              # nube junto a la boca
        ang = rnd.uniform(0, 6.3); dd = ctx["RB"] * rnd.uniform(1.05, 1.6)
        x, y = ctx["hxx"] + dd * math.cos(ang), ctx["hyy"] + dd * math.sin(ang)
        cr.arc(x, y, rnd.uniform(.8, 2.2), 0, 6.3)
        cr.set_source_rgba(*hx("#f2cf94"), rnd.uniform(.2, .6)); cr.fill()


VAR = [
    ("0", "BASE NUEVA", dict()),
    ("1", "PLACAS", dict(anillos=False, extras_cuerpo=(placas,))),
    ("2", "PIEL DE ARENA", dict(anillos=False, extras_cuerpo=(piel,))),
    ("3", "BOCA EN PETALOS", dict(pre_boca=petalos, RB=46)),
    ("4", "CRESTAS", dict(extras_fin=(crestas,))),
    ("5", "LEVANTA ARENA", dict(extras_fin=(arena_viva,))),
]


def espejo(im):
    o = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S); c = cairo.Context(o)
    c.translate(S, 0); c.scale(-1, 1); c.set_source_surface(im, 0, 0); c.paint()
    return o


if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, kw in VAR:
        im = espejo(A2(**{**BASE, **kw}))
        im.write_to_png(f"G{k}.png"); ims.append((k, nom, im))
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
        lay.set_text(f"{k} · {nom}", -1); oc.move_to(x + 40, y + 385); oc.set_source_rgb(*hx("#fcf2d9")); PangoCairo.show_layout(oc, lay)
    out.write_to_png("hoja-g.png")
    print("ok")
