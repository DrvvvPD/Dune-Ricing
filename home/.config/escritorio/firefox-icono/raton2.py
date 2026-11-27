"""Muad'dib envolviendo Arrakis con la composicion del icono del navegador: el lomo abraza el
planeta, la cabeza asoma por arriba y la cola da la vuelta por abajo y sube por la derecha
como una llama. Dibujo propio. python3 raton2.py -> M1..M6.png + hoja-m.png"""
import math, random, cairo
from maquetas import lienzo, suave, hx, S, C, NAR, OSC
from forma import arrakis, mascara

CREMA = hx("#fcf2d9")
NARANJA = [(0, "#ffc45c"), (.25, "#ffa52c"), (.55, "#f57d14"), (.8, "#dc5410"), (1, "#b23a0c")]
ARENA = [(0, "#f6d08e"), (.3, "#e2a560"), (.6, "#c98a4a"), (.85, "#a8683a"), (1, "#7e4624")]


def colf(pal):
    def col(t):
        t = max(0, min(1, t))
        for (t0, c0), (t1, c1) in zip(pal, pal[1:]):
            if t <= t1:
                k = (t - t0) / (t1 - t0); a, b = hx(c0), hx(c1)
                return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))
        return hx(pal[-1][1])
    return col


def el(c, x, y, rx, ry, rot=0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(rx, ry)
    c.new_sub_path(); c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()


def capsula(c, x0, y0, x1, y1, w):
    a = math.atan2(y1 - y0, x1 - x0)
    c.new_sub_path(); c.arc(x1, y1, w / 2, a - math.pi / 2, a + math.pi / 2)
    c.arc(x0, y0, w / 2, a + math.pi / 2, a + 3 * math.pi / 2); c.close_path()


def icono(pal=NARANJA, cx=C + 8, cy=282, r=100, A0=-104, giro=300, tb=.34, cola="llama",
          cuello=40, panza=74, cab=1.35, oreja=1.05, borde=False):
    col = colf(pal)
    s, cr = lienzo()
    a0 = math.radians(A0); G = math.radians(giro); N = 300

    def ancho(t):
        if t <= tb:                                        # cuerpo: cuello -> cadera -> base de la cola
            u = t / tb
            return cuello + (panza - cuello) * math.sin(math.pi * min(1, u * .85)) ** .7 * (1 - .55 * u ** 3)
        u = (t - tb) / (1 - tb)
        base = panza * .32
        if cola == "llama":                                # cola ancha que se abre y se afila
            return 2 + (base + 34 * math.sin(math.pi * u ** .8) ** 1.2) * (1 - u) ** .45
        return 3 + base * .55 * (1 - u * .7)               # cola fina de jerbo (con mechon)

    def eje(t):
        return a0 - G * t, r - 6 + .42 * ancho(t)

    def punto(t, f):
        a, rr = eje(t); w = ancho(t)
        return cx + (rr + f * w) * math.cos(a), cy + (rr + f * w) * math.sin(a)

    po = [punto(k / N, .5) for k in range(N + 1)]
    pi = [punto(k / N, -.5) for k in range(N + 1)]

    def marco(t, fuera=0, delante=0):
        """traslada a un punto del eje: +x hacia la cabeza (tangente), +y hacia el planeta"""
        a, rr = eje(t)
        x, y = cx + (rr + fuera) * math.cos(a), cy + (rr + fuera) * math.sin(a)
        phi = a + math.pi / 2
        return x + delante * math.cos(phi), y + delante * math.sin(phi), phi

    hx0, hy0, hphi = marco(0, 10, 18 * cab)
    th = tb * .72
    mx, my, mphi = marco(th, ancho(th) * .18, 0)

    def cabeza(c):
        c.save(); c.translate(hx0, hy0); c.rotate(hphi); c.scale(cab, cab)
        el(c, 0, 0, 30, 24)
        el(c, 26, 6, 19, 12.5, .28)
        c.new_sub_path(); c.arc(43, 10, 4.2, 0, 2 * math.pi)
        el(c, -14, -40 * oreja, 12, 29 * oreja, -.5)
        capsula(c, 12, 20, 24, 40, 10)                      # mano apoyada en el planeta
        c.restore()

    def oreja2(c):                                          # la de atras, mas oscura
        c.save(); c.translate(hx0, hy0); c.rotate(hphi); c.scale(cab, cab)
        el(c, -28, -32 * oreja, 10, 24 * oreja, -.85); c.restore()

    def pata(c):
        c.save(); c.translate(mx, my); c.rotate(mphi)
        el(c, 0, 0, 34, 31)
        capsula(c, -6, 26, 48, 34, 13)                      # pie largo de saltador
        c.restore()

    def borla(c):
        if cola == "llama":
            return
        x, y, phi = marco(1, 0, 0)
        c.save(); c.translate(x, y); c.rotate(phi + math.pi)  # avanza en el sentido de la cola
        for dy, k in ((0, 1), (-9, .75), (9, .7)):
            L = 46 * k
            c.new_sub_path(); c.move_to(-4, dy * .3)
            c.curve_to(L * .3, dy - 10, L * .7, dy * 1.4 - 6, L, dy * 1.8)
            c.curve_to(L * .7, dy * 1.4 + 6, L * .3, dy + 10, -4, dy * .3 + 6); c.close_path()
        c.restore()

    def cuerpo(c):
        c.new_sub_path(); c.move_to(*po[0])
        for p in po[1:]:
            c.line_to(*p)
        for p in reversed(pi):
            c.line_to(*p)
        c.close_path()

    def todo(c):
        cuerpo(c); pata(c); cabeza(c); oreja2(c); borla(c)

    suave(s, hx("#f3cfa2"), 24, .30, lambda c: (c.arc(cx, cy, r, 0, 6.3), c.fill()))
    suave(s, NAR, 20, .32, lambda c: (todo(c), c.fill()))
    arrakis(cr, cx, cy, r)
    sm = mascara(lambda c: (todo(c), c.fill()), 12)
    cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
    cr.set_source_rgba(.25, .1, .02, .5); cr.mask_surface(sm, 3, 7); cr.restore()

    if borde:
        todo(cr); cr.set_source_rgba(*CREMA, .6); cr.set_line_width(3.4); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke()
    # oreja de atras y borla, luego el cuerpo por rodajas con el degradado
    oreja2(cr); cr.set_source_rgb(*col(.5)); cr.fill()
    borla(cr); cr.set_source_rgb(*col(.92)); cr.fill()
    for k in range(N):
        cr.move_to(*po[k]); cr.line_to(*po[min(N, k + 2)]); cr.line_to(*pi[min(N, k + 2)]); cr.line_to(*pi[k])
        cr.close_path(); cr.set_source_rgb(*col(k / N)); cr.fill()
    pata(cr); cr.set_source_rgb(*col(th + .04)); cr.fill()
    cr.save(); cr.translate(mx, my); cr.rotate(mphi)
    cr.arc(0, 0, 32, math.radians(-150), math.radians(40)); cr.set_source_rgba(.45, .12, 0, .35); cr.set_line_width(3); cr.stroke()
    cr.restore()
    cabeza(cr)
    g = cairo.LinearGradient(hx0 - 30, hy0 - 60, hx0 + 30, hy0 + 30)
    g.add_color_stop_rgb(0, *col(0)); g.add_color_stop_rgb(1, *col(.12)); cr.set_source(g); cr.fill()
    # volumen: vientre tostado junto al planeta, lomo claro
    cr.save(); todo(cr); cr.clip()
    g = cairo.RadialGradient(cx, cy, r - 20, cx, cy, r + 130)
    g.add_color_stop_rgba(0, .35, .08, 0, .45); g.add_color_stop_rgba(.3, .4, .1, 0, 0)
    g.add_color_stop_rgba(.75, 1, .85, .5, .05); g.add_color_stop_rgba(1, 1, .9, .6, .2)
    cr.set_source(g); cr.paint()
    cr.set_line_width(5)                                     # brillo del lomo
    for k in range(2, int(N * .85)):
        (cr.move_to if k == 2 else cr.line_to)(*punto(k / N, .3))
    cr.set_source_rgba(1, .96, .82, .35); cr.stroke()
    rnd = random.Random(5)                                   # polvo de arena en el vientre
    for _ in range(220):
        t = tb * .5 + rnd.random() * (1 - tb * .5) * .92
        x, y = punto(t, -.5 + rnd.random() ** 2 * .45)
        cr.arc(x, y, .5 + rnd.random(), 0, 2 * math.pi)
        cr.set_source_rgba(.98, .86, .62, .25 + rnd.random() * .3); cr.fill()
    cr.restore()
    # detalles de la cabeza
    cr.save(); cr.translate(hx0, hy0); cr.rotate(hphi); cr.scale(cab, cab)
    el(cr, -12, -38 * oreja, 6, 21 * oreja, -.5); cr.set_source_rgba(*hx("#ffdcb0"), .8); cr.fill()
    cr.arc(14, -5, 5, 0, 2 * math.pi); cr.set_source_rgb(*OSC); cr.fill()
    cr.arc(15.6, -6.8, 1.5, 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, .85); cr.fill()
    cr.arc(43, 10, 3.2, 0, 2 * math.pi); cr.set_source_rgba(.45, .15, .05, .8); cr.fill()
    cr.restore()
    return s


VARIANTES = [
    ("1", "LLAMA", dict()),
    ("2", "OREJAS", dict(oreja=1.35, cab=1.4, A0=-98)),
    ("3", "ENVOLVENTE", dict(giro=325, tb=.3, panza=84, r=96)),
    ("4", "JERBO", dict(cola="fina", giro=290)),
    ("5", "ARENA", dict(pal=ARENA, borde=True)),
    ("6", "COMPACTO", dict(r=86, cab=1.6, oreja=1.15, panza=84, cuello=46, cy=290, A0=-108)),
]

if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, kw in VARIANTES:
        im = icono(**kw); im.write_to_png(f"M{k}.png"); ims.append((k, nom, im))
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
    out.write_to_png("hoja-m.png")
    print("ok")
