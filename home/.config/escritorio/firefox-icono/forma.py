"""Gusano con la silueta del animal que envuelve el mundo (media luna gruesa abajo, cabeza
arriba-izquierda, cola que sube por la derecha y se afila arriba). Cuerpo simple; 5 bocas.
python3 forma.py -> F1..F5.png + hoja-f.png"""
import math, cairo
from PIL import Image, ImageFilter
from maquetas import lienzo, suave, arena, hx, S, C, OSC, NAR

PAL = [(0, "#ffb84a"), (.25, "#ff9a1f"), (.55, "#f2760a"), (.8, "#d24c0a"), (1, "#a8320a")]
CREMA = hx("#fcf2d9")


def col(t):
    for (t0, c0), (t1, c1) in zip(PAL, PAL[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            a, b = hx(c0), hx(c1)
            return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))
    return hx(PAL[-1][1])


def arrakis(cr, cx, cy, r):
    cr.arc(cx, cy, r, 0, 2 * math.pi)
    g = cairo.LinearGradient(0, cy - r, 0, cy + r)
    g.add_color_stop_rgb(0, *hx("#f2cf94")); g.add_color_stop_rgb(.45, *hx("#e2ad68")); g.add_color_stop_rgb(1, *hx("#c4823f"))
    cr.set_source(g); cr.fill()
    cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
    for i in range(5):
        y = cy - r * .55 + i * r * .3
        cr.move_to(cx + r, y + r * .12)
        cr.curve_to(cx + r * .45, y - r * .2, cx - r * .05, y + r * .16, cx - r, y - r * .1)
        cr.line_to(cx - r, y + r * .02); cr.curve_to(cx - r * .05, y + r * .3, cx + r * .45, y - r * .04, cx + r, y + r * .26)
        cr.close_path(); cr.set_source_rgba(*hx("#9a5a24"), .22); cr.fill()
        cr.move_to(cx + r, y + r * .12)
        cr.curve_to(cx + r * .45, y - r * .2, cx - r * .05, y + r * .16, cx - r, y - r * .1)
        cr.set_source_rgba(*hx("#fbe3b4"), .55); cr.set_line_width(3); cr.stroke()
    g = cairo.RadialGradient(cx + r * .45, cy - r * .55, r * .15, cx, cy, r * 1.2)
    g.add_color_stop_rgba(0, 1, .95, .85, .25); g.add_color_stop_rgba(.5, 1, 1, 1, 0); g.add_color_stop_rgba(1, .2, .08, .02, .7)
    cr.arc(cx, cy, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.restore()


def mascara(dibujar, blur):
    m = cairo.ImageSurface(cairo.FORMAT_A8, S, S); mc = cairo.Context(m); dibujar(mc); m.flush()
    im = Image.frombuffer("L", (S, S), bytes(m.get_data()), "raw", "L", m.get_stride(), 1).filter(ImageFilter.GaussianBlur(blur))
    st = cairo.Format.A8.stride_for_width(S)
    rows = b"".join(im.tobytes()[i * S:(i + 1) * S] + b"\0" * (st - S) for i in range(S))
    return cairo.ImageSurface.create_for_data(bytearray(rows), cairo.FORMAT_A8, S, S, st)


# ---------------- bocas (marco local: centro en 0,0, radio 1, la boca mira hacia +x) ----------------
def labio(cr, g0="#ffe1a0", g1="#f5a423"):
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    g = cairo.LinearGradient(-1, -1, 1, 1); g.add_color_stop_rgb(0, *hx(g0)); g.add_color_stop_rgb(1, *hx(g1))
    cr.set_source(g); cr.fill()


def garganta(cr, r, brillo="#ffb347"):
    cr.arc(0, 0, r, 0, 2 * math.pi)
    g = cairo.RadialGradient(0, 0, 0, 0, 0, r)
    g.add_color_stop_rgb(0, *hx(brillo)); g.add_color_stop_rgb(.35, *hx("#7a2a06")); g.add_color_stop_rgb(1, *OSC)
    cr.set_source(g); cr.fill()


def boca_trebol(cr):
    """1 · TREBOL: abertura de tres lobulos (la boca del gusano de la pelicula) con dientes finos."""
    labio(cr)

    def trebol(c, k):
        for i in range(3):
            a = i * 2 * math.pi / 3 - math.pi / 2
            c.new_sub_path(); c.arc(.36 * k * math.cos(a), .36 * k * math.sin(a), .46 * k, 0, 2 * math.pi)
    cr.save(); trebol(cr, 1.0); cr.clip(); garganta(cr, .95); cr.restore()
    cr.save(); trebol(cr, 1.0); cr.clip()
    for i in range(36):
        a = i * 2 * math.pi / 36
        cr.move_to(.88 * math.cos(a), .88 * math.sin(a)); cr.line_to(.55 * math.cos(a), .55 * math.sin(a))
    cr.set_source_rgba(*CREMA, .9); cr.set_line_width(.045); cr.stroke()
    cr.restore()


def boca_anillos(cr):
    """2 · BALLENAS: tres anillos concentricos de barbas finas hacia una garganta encendida."""
    labio(cr)
    garganta(cr, .84)
    for rad, n, al in ((.82, 40, 1), (.6, 30, .8), (.4, 22, .6)):
        for i in range(n):
            a = i * 2 * math.pi / n
            cr.move_to(rad * math.cos(a), rad * math.sin(a)); cr.line_to(rad * .78 * math.cos(a), rad * .78 * math.sin(a))
        cr.set_source_rgba(*CREMA, al); cr.set_line_width(.035); cr.stroke()


def boca_dientes(cr):
    """3 · CORONA: una sola corona de dientes grandes y limpios (la mas legible en pequeño)."""
    labio(cr)
    garganta(cr, .8)
    n = 12
    for i in range(n):
        a = i * 2 * math.pi / n
        d = math.pi / n * .8
        cr.move_to(.8 * math.cos(a - d), .8 * math.sin(a - d)); cr.line_to(.38 * math.cos(a), .38 * math.sin(a))
        cr.line_to(.8 * math.cos(a + d), .8 * math.sin(a + d)); cr.close_path()
    cr.set_source_rgb(*CREMA); cr.fill()


def boca_y(cr):
    """4 · TRES LABIOS: la boca entreabierta, tres labios en Y y la especia brillando por las rendijas."""
    labio(cr, "#ffd88a", "#f28a14")
    for i in range(3):
        a = i * 2 * math.pi / 3 - math.pi / 2
        cr.move_to(0, 0)
        cr.line_to(.95 * math.cos(a - .16), .95 * math.sin(a - .16))
        cr.arc(0, 0, .95, a - .16, a + .16)
        cr.close_path()
    cr.set_source_rgb(*OSC); cr.fill()
    g = cairo.RadialGradient(0, 0, 0, 0, 0, .55)
    g.add_color_stop_rgba(0, 1, .85, .5, 1); g.add_color_stop_rgba(1, 1, .5, .1, 0)
    cr.arc(0, 0, .55, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    for i in range(3):                                # pliegue de cada labio
        a = i * 2 * math.pi / 3 + math.pi / 6 - math.pi / 2 + math.pi / 3
        cr.move_to(.25 * math.cos(a), .25 * math.sin(a)); cr.line_to(.8 * math.cos(a), .8 * math.sin(a))
    cr.set_source_rgba(.45, .15, .0, .35); cr.set_line_width(.05); cr.stroke()


def boca_portal(cr):
    """5 · PORTAL: minima: labio, garganta negra y un nucleo de especia. Nada mas."""
    labio(cr)
    cr.arc(0, 0, .78, 0, 2 * math.pi); cr.set_source_rgb(*OSC); cr.fill()
    g = cairo.RadialGradient(.12, 0, 0, .12, 0, .5)
    g.add_color_stop_rgba(0, 1, .9, .6, 1); g.add_color_stop_rgba(.4, 1, .55, .1, .8); g.add_color_stop_rgba(1, 1, .4, 0, 0)
    cr.arc(.12, 0, .5, 0, 2 * math.pi); cr.set_source(g); cr.fill()
    cr.arc(0, 0, .78, 0, 2 * math.pi); cr.set_source_rgba(.3, .1, 0, .6); cr.set_line_width(.04); cr.stroke()


# ---------------- icono ----------------
def icono(boca, cx=C + 8, cy=268, r=104):
    s, cr = lienzo()
    A0 = math.radians(232)                 # cabeza arriba-izquierda
    A1 = A0 - math.radians(318)            # baja por la izq., abajo, sube por la dcha. y acaba arriba
    N = 240

    def eje(t):
        a = A0 + (A1 - A0) * t
        rr = r + 14 - 14 * math.sin(math.pi * min(1, t * 1.1)) + 30 * t ** 4
        return a, rr

    def ancho(t):
        return 4 + 100 * (1 - t) ** .8 * (1 - .18 * math.sin(math.pi * t))

    po, pi = [], []
    for k in range(N + 1):
        t = k / N
        a, rr = eje(t); w = ancho(t)
        po.append((cx + (rr + w / 2) * math.cos(a), cy + (rr + w / 2) * math.sin(a)))
        pi.append((cx + (rr - w / 2) * math.cos(a), cy + (rr - w / 2) * math.sin(a)))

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
    tang = a0 + math.pi / 2                # la cabeza mira hacia atras del recorrido: arriba-dcha

    def cabeza_forma(c):
        c.save(); c.translate(hxx, hyy); c.rotate(a0); c.scale(w0 / 2 + 3, (w0 / 2 + 3) * .62)
        c.arc(0, 0, 1, 0, 2 * math.pi); c.restore()

    suave(s, hx("#f3cfa2"), 24, .30, lambda c: (c.arc(cx, cy, r, 0, 6.3), c.fill()))
    suave(s, NAR, 22, .55, lambda c: (cuerpo(c), c.fill(), cabeza_forma(c), c.fill()))
    arrakis(cr, cx, cy, r)
    sm = mascara(lambda c: (cuerpo(c), c.fill()), 14)
    cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
    cr.set_source_rgba(.25, .1, .02, .55); cr.mask_surface(sm, 4, 8); cr.restore()
    # cuerpo: liso, degradado a lo largo
    for k in range(N):
        cr.move_to(*po[k]); cr.line_to(*po[min(N, k + 2)]); cr.line_to(*pi[min(N, k + 2)]); cr.line_to(*pi[k])
        cr.close_path(); cr.set_source_rgb(*col(k / N)); cr.fill()
    # un solo brillo en el lomo y sombra en el vientre
    cr.save(); cuerpo(cr); cr.clip()
    cr.set_line_width(18)
    cr.move_to(*pi[0])
    for p in pi[1:]:
        cr.line_to(*p)
    cr.set_source_rgba(.3, .07, 0, .28); cr.stroke()
    cr.set_line_width(6)
    for k in range(4, N - 30):
        t = k / N
        a, rr = eje(t); w = ancho(t)
        x, y = cx + (rr + w * .3) * math.cos(a), cy + (rr + w * .3) * math.sin(a)
        (cr.move_to if k == 4 else cr.line_to)(x, y)
    cr.set_source_rgba(1, .95, .8, .35); cr.stroke()
    cr.restore()
    # cabeza: la boca vista en escorzo, mirando arriba-dcha
    cr.save(); cr.translate(hxx, hyy); cr.rotate(a0); cr.scale(w0 / 2 + 3, (w0 / 2 + 3) * .62)
    boca(cr)
    cr.restore()
    cabeza_forma(cr)
    cr.set_source_rgba(1, .96, .85, .55); cr.set_line_width(2); cr.stroke()
    return s


BOCAS = [("1", "TREBOL", boca_trebol), ("2", "BARBAS", boca_anillos), ("3", "CORONA", boca_dientes),
         ("4", "TRES LABIOS", boca_y), ("5", "PORTAL", boca_portal)]

if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, b in BOCAS:
        im = icono(b); im.write_to_png(f"F{k}.png"); ims.append((k, nom, im))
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
    # zoom de las bocas
    for i, (k, nom, b) in enumerate(BOCAS):
        x, y = 2 * cw + 20 + (i % 3) * 100, ch + 30 + (i // 3) * 110
    out.write_to_png("hoja-f.png")
    print("ok")
