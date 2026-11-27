"""Muad'dib v3: un raton de verdad (cuerpo compacto, anca grande, orejas) tumbado sobre la
curva del planeta, y la COLA es la que envuelve Arrakis. El raton se dibuja recto y luego
se curva sobre el planeta (deformacion polar), asi se adapta sin parecer un aro.
python3 raton3.py -> N1..N6.png + hoja-n.png"""
import math, random, cairo
from maquetas import lienzo, suave, hx, S, C, NAR, OSC
from forma import arrakis, mascara

CREMA = hx("#fcf2d9")
NARANJA = ("#ffc860", "#fb9a26", "#e0600f", "#b23a0c")
ARENA = ("#f6d496", "#e0a868", "#c48446", "#8e5228")
NOCHE = ("#3e2c22", "#2a1d16", "#1c1310", "#140d0a")


def el(c, x, y, rx, ry, rot=0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(rx, ry)
    c.new_sub_path(); c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()


def capsula(c, x0, y0, x1, y1, w):
    a = math.atan2(y1 - y0, x1 - x0)
    c.new_sub_path(); c.arc(x1, y1, w / 2, a - math.pi / 2, a + math.pi / 2)
    c.arc(x0, y0, w / 2, a + math.pi / 2, a + 3 * math.pi / 2); c.close_path()


# raton recto, mirando a la izquierda, suelo en y=0 (y negativa = arriba)
def cuerpo(c):
    el(c, 6, -36, 52, 32, .06)            # tronco
    el(c, 34, -33, 33, 33)                # anca
    el(c, -42, -44, 25, 24)               # cuello
    el(c, -68, -46, 28, 21, .25)          # craneo
    el(c, -90, -36, 14, 10, .35)          # hocico
    c.new_sub_path(); c.arc(-101, -31, 4, 0, 2 * math.pi)
    capsula(c, 26, -6, -30, -3, 12)       # pie largo de saltador
    capsula(c, -50, -24, -56, -3, 8)      # mano


def oreja(c, k=1):
    el(c, -48, -80 * k + 6, 12, 30 * k, .78)


def oreja_atras(c, k=1):
    el(c, -36, -74 * k + 6, 10, 25 * k, 1.05)


def doblar(c, dibujar, cx, cy, R, A, sc):
    """dibuja en recto y lo curva: x -> angulo sobre el planeta, y -> altura sobre la superficie"""
    c.save(); c.identity_matrix(); c.new_path(); dibujar(c)
    p = c.copy_path_flat(); c.new_path(); c.restore()
    for tipo, pts in p:
        if tipo == cairo.PATH_CLOSE_PATH:
            c.close_path(); continue
        x, y = pts
        a = A + x * sc / R; rr = R - y * sc
        q = (cx + rr * math.cos(a), cy + rr * math.sin(a))
        (c.move_to if tipo == cairo.PATH_MOVE_TO else c.line_to)(*q)


def cola_pts(cx, cy, r, a0, r0, rt, giro, w0, ancho, n=220):
    pts = []
    for k in range(n + 1):
        t = k / n
        s = min(1, t * 4); s = s * s * (3 - 2 * s)
        pts.append((cx, cy, r0 + (rt - r0) * s, a0 + giro * t, ancho(t) * w0))
    return pts


def cola_forma(c, pts):
    c.new_sub_path()
    ext = [(cx + (rr + w / 2) * math.cos(a), cy + (rr + w / 2) * math.sin(a)) for cx, cy, rr, a, w in pts]
    inn = [(cx + (rr - w / 2) * math.cos(a), cy + (rr - w / 2) * math.sin(a)) for cx, cy, rr, a, w in pts]
    c.move_to(*ext[0])
    for p in ext[1:] + inn[::-1]:
        c.line_to(*p)
    c.close_path()


def borla(c, pts, L):
    cx, cy, rr, a, w = pts[-1]
    x, y = cx + rr * math.cos(a), cy + rr * math.sin(a)
    c.save(); c.translate(x, y); c.rotate(a + math.pi / 2)        # avanza en el sentido de la cola
    for dy, k in ((0, 1), (-7, .72), (7, .72)):
        l = L * k
        c.new_sub_path(); c.move_to(-6, dy * .4 - 4)
        c.curve_to(l * .35, dy - 9, l * .75, dy * 1.5 - 5, l, dy * 2)
        c.curve_to(l * .75, dy * 1.5 + 5, l * .35, dy + 9, -6, dy * .4 + 4); c.close_path()
    c.restore()


def icono(pal=NARANJA, cx=C + 4, cy=284, r=100, A=-96, sc=1.0, cola="fina", giro=232, oreja_k=1.0,
          espejo=False, borde=False):
    s, cr = lienzo()
    Ar = math.radians(A)
    R = r - 2
    rump_a = Ar + 64 * sc / R; rump_r = R + 34 * sc
    if cola == "fina":
        anch = lambda t: 1 - .55 * t
        w0 = 13 * sc
    else:                                                     # cola-llama: se abre y se afila
        anch = lambda t: (.45 + 1.1 * math.sin(math.pi * t ** .8) ** 1.3) * (1 - t) ** .4 + .05
        w0 = 20 * sc
    pts = cola_pts(cx, cy, r, rump_a, rump_r, r + 4, math.radians(giro), w0, anch)

    def raton(c):
        doblar(c, cuerpo, cx, cy, R, Ar, sc)

    def orejas(c):
        doblar(c, lambda k: oreja(k, oreja_k), cx, cy, R, Ar, sc)

    def orejas2(c):
        doblar(c, lambda k: oreja_atras(k, oreja_k), cx, cy, R, Ar, sc)

    def todo(c):
        raton(c); orejas(c); orejas2(c); cola_forma(c, pts)
        if cola == "fina":
            borla(c, pts, 40 * sc)

    def pintar():
        suave(s, hx("#f3cfa2"), 24, .30, lambda c: (c.arc(cx, cy, r, 0, 6.3), c.fill()))
        suave(s, NAR if pal is not NOCHE else hx("#ff8a20"), 20, .32, lambda c: (todo(c), c.fill()))
        arrakis(cr, cx, cy, r)
        sm = mascara(lambda c: (todo(c), c.fill()), 10)
        cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
        cr.set_source_rgba(.25, .1, .02, .5); cr.mask_surface(sm, 3, 6); cr.restore()
        if borde or pal is NOCHE:
            todo(cr); cr.set_source_rgba(*(hx("#ff9a2a") if pal is NOCHE else CREMA), .9 if pal is NOCHE else .6)
            cr.set_line_width(5 if pal is NOCHE else 3.4); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke()
        # cola: degradado a lo largo
        n = len(pts) - 1
        for k in range(n):
            q = pts[k:k + 3]
            cola_forma(cr, q)
            t = k / n
            c0, c1 = hx(pal[1]), hx(pal[3])
            cr.set_source_rgb(*(c0[i] + (c1[i] - c0[i]) * t for i in range(3))); cr.fill()
        if cola == "fina":
            borla(cr, pts, 40 * sc); cr.set_source_rgb(*hx(pal[2])); cr.fill()
        # raton: luz desde arriba (radial desde el centro del planeta: lejos = claro)
        g = cairo.RadialGradient(cx, cy, r, cx, cy, r + 120 * sc)
        g.add_color_stop_rgb(0, *hx(pal[2])); g.add_color_stop_rgb(.45, *hx(pal[1])); g.add_color_stop_rgb(1, *hx(pal[0]))
        orejas2(cr); cr.set_source_rgb(*hx(pal[2])); cr.fill()
        raton(cr); cr.set_source(g); cr.fill()
        orejas(cr); cr.set_source(g); cr.fill()
        # detalles: oreja interior, pliegue del anca, ojo, nariz
        doblar(cr, lambda c: el(c, -47.5, -77 * oreja_k + 6, 6, 21 * oreja_k, .78), cx, cy, R, Ar, sc)
        cr.set_source_rgba(*(hx("#ffd9ac") if pal is not NOCHE else hx("#ff8a20")), .8); cr.fill()
        doblar(cr, lambda c: c.arc(34, -33, 30, math.radians(150), math.radians(300)), cx, cy, R, Ar, sc)
        cr.set_source_rgba(.4, .1, 0, .3) if pal is not NOCHE else cr.set_source_rgba(1, .55, .15, .5)
        cr.set_line_width(2.6); cr.stroke()
        doblar(cr, lambda c: (c.new_sub_path(), c.arc(-72, -52, 5, 0, 2 * math.pi)), cx, cy, R, Ar, sc)
        cr.set_source_rgb(*(OSC if pal is not NOCHE else hx("#ffb347"))); cr.fill()
        doblar(cr, lambda c: (c.new_sub_path(), c.arc(-73.5, -54, 1.6, 0, 2 * math.pi)), cx, cy, R, Ar, sc)
        cr.set_source_rgba(1, 1, 1, .85); cr.fill()
        doblar(cr, lambda c: (c.new_sub_path(), c.arc(-101, -31, 3, 0, 2 * math.pi)), cx, cy, R, Ar, sc)
        cr.set_source_rgba(.45, .15, .05, .8); cr.fill()
        # polvo en la cola
        rnd = random.Random(5)
        for _ in range(140):
            cx_, cy_, rr, a, w = pts[rnd.randrange(15, len(pts))]
            f = -.5 + rnd.random() ** 2 * .4
            cr.arc(cx_ + (rr + f * w) * math.cos(a), cy_ + (rr + f * w) * math.sin(a), .5 + rnd.random() * .8, 0, 2 * math.pi)
            cr.set_source_rgba(.98, .86, .62, .3 + rnd.random() * .3); cr.fill()

    pintar()
    if espejo:
        out, oc = lienzo()
        oc.save(); oc.translate(S, 0); oc.scale(-1, 1)
        # vaciar el fondo del lienzo nuevo y pegar el icono volteado entero
        oc.set_operator(cairo.OPERATOR_SOURCE); oc.set_source_surface(s, 0, 0); oc.paint(); oc.restore()
        return out
    return s


VARIANTES = [
    ("1", "JERBO", dict()),
    ("2", "COLA LLAMA", dict(cola="llama", giro=225)),
    ("3", "GRANDE", dict(sc=1.12, r=90, cy=292, A=-88)),
    ("4", "ARENA", dict(pal=ARENA, borde=True)),
    ("5", "NOCHE", dict(pal=NOCHE)),
    ("6", "MIRA A LA DCHA", dict(espejo=True)),
]

if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, kw in VARIANTES:
        im = icono(**kw); im.write_to_png(f"N{k}.png"); ims.append((k, nom, im))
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
    out.write_to_png("hoja-n.png")
    print("ok")
