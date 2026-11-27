"""El muad'dib (raton canguro del desierto) en lugar del gusano: sentado sobre Arrakis
y con la cola rodeando el planeta. 6 alternativas. python3 raton.py -> R1..R6.png + hoja-r.png"""
import math, random, cairo
from maquetas import lienzo, suave, hx, S, C, NAR, OSC
from forma import arrakis, mascara

CREMA = hx("#fcf2d9")
NARANJA = ("#ffc45c", "#f57d14", "#c8460c")
ARENA = ("#f0c07a", "#c98a4a", "#9a5e2c")
NEGRO = ("#3a2a22", "#1f1612", "#120c0a")


def el(c, x, y, rx, ry, rot=0):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(rx, ry)
    c.new_sub_path(); c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()


def capsula(c, x0, y0, x1, y1, w):
    a = math.atan2(y1 - y0, x1 - x0); n = (-math.sin(a) * w / 2, math.cos(a) * w / 2)
    c.new_sub_path()
    c.arc(x1, y1, w / 2, a - math.pi / 2, a + math.pi / 2)
    c.arc(x0, y0, w / 2, a + math.pi / 2, a + 3 * math.pi / 2)
    c.close_path()


# ---------------- raton (marco local: mira a la derecha, suelo en y=32) ----------------
POSES = {
    "sentado": dict(cuerpo=(0, 0, 32, 23, -.35), muslo=(-18, 8, 19, 20), pie=(-14, 27, 24, 31, 9),
                    mano=(22, 4, 27, 20, 6), cabeza=(36, -20, 19, 13, .35), nariz=(53, -14),
                    oreja=(22, -44, 9.5, 21, -.35), ojo=(41, -24), cola=(-38, 10)),
    "salto": dict(cuerpo=(4, -2, 38, 20, -.2), muslo=(-24, 4, 17, 18), pie=(-28, 18, -64, 34, 8),
                  mano=(30, 4, 40, 10, 5.5), cabeza=(44, -16, 19, 13, .2), nariz=(61, -11),
                  oreja=(28, -40, 9, 21, -.7), ojo=(49, -20), cola=(-40, 0)),
}


def silueta(c, p):
    el(c, *p["cuerpo"]); el(c, *p["muslo"]); capsula(c, *p["pie"]); capsula(c, *p["mano"])
    el(c, *p["cabeza"]); c.new_sub_path(); c.arc(*p["nariz"], 3.6, 0, 2 * math.pi); el(c, *p["oreja"])


class Raton:
    def __init__(self, cx, cy, r, ang, sc, pose="sentado", alto=0):
        self.p = POSES[pose]; self.sc = sc; self.rot = ang + math.pi / 2
        d = r + (32 - 4) * sc + alto                      # las patas apoyan en la superficie
        self.x, self.y = cx + d * math.cos(ang), cy + d * math.sin(ang)

    def marco(self, c):
        c.translate(self.x, self.y); c.rotate(self.rot); c.scale(self.sc, self.sc); c.translate(0, -0)

    def glob(self, lx, ly):
        ca, sa = math.cos(self.rot), math.sin(self.rot)
        return self.x + (lx * ca - ly * sa) * self.sc, self.y + (lx * sa + ly * ca) * self.sc

    def forma(self, c):
        c.save(); self.marco(c); silueta(c, self.p); c.restore()


def cola(cx, cy, r, rt, inicio, vuelta, w0, n=200):
    """puntos (x, y, ancho) desde la grupa, hundiendose hasta el radio rt y siguiendo el planeta"""
    x0, y0 = inicio
    a0 = math.atan2(y0 - cy, x0 - cx); r0 = math.hypot(x0 - cx, y0 - cy)
    pts = []
    for k in range(n + 1):
        t = k / n
        s = min(1, t * 5); s = s * s * (3 - 2 * s)
        rr = r0 + (rt - r0) * s
        a = a0 - vuelta * t
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), w0 * (1 - .65 * t), a))
    return pts


def cola_forma(c, pts):
    lado = []
    for x, y, w, a in pts:
        lado.append((x + w / 2 * math.cos(a), y + w / 2 * math.sin(a), x - w / 2 * math.cos(a), y - w / 2 * math.sin(a)))
    c.new_sub_path(); c.move_to(*lado[0][:2])
    for l in lado[1:]:
        c.line_to(*l[:2])
    for l in reversed(lado):
        c.line_to(*l[2:])
    c.close_path()


def borla(c, pts, largo):
    """mechon final de la cola: tres llamas a lo largo de la tangente"""
    x, y, w, a = pts[-1]
    tg = a - math.pi / 2                                   # sentido de avance (angulo decreciente)
    c.save(); c.translate(x, y); c.rotate(tg)
    for dx, dy, k in ((0, 0, 1), (-.15, -.32, .7), (-.1, .3, .6)):
        L = largo * k
        c.new_sub_path(); c.move_to(dx * largo, dy * largo * .4)
        c.curve_to(L * .3, dy * largo * .4 - L * .28, L * .75, dy * largo * .6 - L * .2, L, dy * largo * .9)
        c.curve_to(L * .7, dy * largo * .6 + L * .1, L * .3, dy * largo * .4 + L * .18, dx * largo, dy * largo * .4 + w)
        c.close_path()
    c.new_sub_path(); c.arc(0, 0, w * .9, 0, 2 * math.pi)
    c.restore()


# ---------------- escena ----------------
def icono(pal=NARANJA, pose="sentado", ang=-122, sc=1.45, r=90, cx=C + 4, cy=290, vuelta=225, w_cola=17,
          borde=False, lunas=False, anillo=False, alto=0, brillo_pl=1.0):
    s, cr = lienzo()
    a = math.radians(ang)
    m = Raton(cx, cy, r, a, sc, pose, alto)
    gx, gy = m.glob(*m.p["cola"])
    pts = cola(cx, cy, r, r + w_cola * .3, (gx, gy), math.radians(vuelta), w_cola)

    def todo(c):
        m.forma(c); cola_forma(c, pts); borla(c, pts, 30 * sc)

    if anillo:
        cr.save(); cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_width(9)
        cr.arc(cx, cy, r + 70, math.radians(-40), math.radians(150)); cr.set_source_rgba(*CREMA, .55); cr.stroke()
        cr.arc(cx, cy, r + 70, math.radians(172), math.radians(215)); cr.stroke(); cr.restore()
    suave(s, hx("#f3cfa2"), 24, .30 * brillo_pl, lambda c: (c.arc(cx, cy, r, 0, 6.3), c.fill()))
    glow = NAR if pal is not NEGRO else hx("#ff8a20")
    suave(s, glow, 20, .5, lambda c: (todo(c), c.fill()))
    arrakis(cr, cx, cy, r)
    if lunas:
        for lx, ly, lr in ((cx + 24, cy + 10, 26), (cx - 26, cy - 24, 10)):
            g = cairo.RadialGradient(lx - lr * .3, ly - lr * .3, 1, lx, ly, lr)
            g.add_color_stop_rgb(0, *hx("#b0601e")); g.add_color_stop_rgb(1, *hx("#7a3c10"))
            cr.arc(lx, ly, lr, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    sm = mascara(lambda c: (todo(c), c.fill()), 10)
    cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
    cr.set_source_rgba(.25, .1, .02, .5); cr.mask_surface(sm, 3, 7); cr.restore()
    if borde or pal is NEGRO:              # contorno solo por fuera: trazo ancho debajo del relleno
        todo(cr); cr.set_source_rgba(*(hx("#ff9a2a") if pal is NEGRO else CREMA), .9 if pal is NEGRO else .6)
        cr.set_line_width(5 if pal is NEGRO else 3.4); cr.set_line_join(cairo.LINE_JOIN_ROUND); cr.stroke()
    # relleno
    x0, y0 = m.glob(0, -60); x1, y1 = cx, cy + r + 20
    g = cairo.LinearGradient(x0, y0, x1, y1)
    g.add_color_stop_rgb(0, *hx(pal[0])); g.add_color_stop_rgb(.5, *hx(pal[1])); g.add_color_stop_rgb(1, *hx(pal[2]))
    todo(cr); cr.set_source(g); cr.fill()
    # volumen suave: lomo claro
    cr.save(); todo(cr); cr.clip()
    g = cairo.RadialGradient(cx, cy, r - 10, cx, cy, r + 120)
    g.add_color_stop_rgba(0, .3, .08, 0, .35); g.add_color_stop_rgba(.3, .3, .08, 0, 0); g.add_color_stop_rgba(1, 1, .9, .6, .18)
    cr.set_source(g); cr.paint(); cr.restore()
    # polvo en la cola (como el gusano 5)
    rnd = random.Random(5)
    for _ in range(120):
        x, y, w, aa = pts[rnd.randrange(10, len(pts))]
        f = -.5 + rnd.random() ** 2 * .4
        cr.arc(x + f * w * math.cos(aa), y + f * w * math.sin(aa), .5 + rnd.random() * .9, 0, 2 * math.pi)
        cr.set_source_rgba(.98, .86, .62, .3 + rnd.random() * .3); cr.fill()
    # oreja interior y ojo
    cr.save(); m.marco(cr)
    ox, oy, rx, ry, ro = m.p["oreja"]
    el(cr, ox + 1.5, oy + 3, rx * .5, ry * .68, ro)
    cr.set_source_rgba(*(hx("#ffdcb0") if pal is not NEGRO else hx("#ff8a20")), .75); cr.fill()
    ex, ey = m.p["ojo"]
    cr.arc(ex, ey, 3.4, 0, 2 * math.pi); cr.set_source_rgb(*(OSC if pal is not NEGRO else hx("#ffb347"))); cr.fill()
    cr.arc(ex + 1, ey - 1.1, 1, 0, 2 * math.pi); cr.set_source_rgba(1, 1, 1, .8); cr.fill()
    cr.restore()
    return s


VARIANTES = [
    ("1", "SENTADO", dict()),
    ("2", "ARENA", dict(pal=ARENA, borde=True)),
    ("3", "SALTO", dict(pose="salto", ang=-108, sc=1.35, vuelta=215, alto=8)),
    ("4", "DOS LUNAS", dict(lunas=True, anillo=True, r=84, sc=1.25, ang=-126)),
    ("5", "SOMBRA", dict(pal=NEGRO)),
    ("6", "GRANDE", dict(r=74, sc=1.8, cy=306, ang=-112, vuelta=235, w_cola=19)),
]

if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, kw in VARIANTES:
        im = icono(**kw); im.write_to_png(f"R{k}.png"); ims.append((k, nom, im))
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
    out.write_to_png("hoja-r.png")
    print("ok")
