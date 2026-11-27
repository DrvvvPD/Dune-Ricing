"""A2: el gusano envuelve el planeta (composicion tipo zorro-globo). -> A2.png + hoja2.png"""
import math, cairo
from PIL import Image, ImageFilter
from maquetas import lienzo, disco_arena, dunas_en_disco, suave, arena, hx, S, C, OSC, NAR

PAL0 = [(0, "#ffd56b"), (.18, "#f5a423"), (.45, "#ec7a06"), (.75, "#c9500a"), (1, "#8a2a08")]


def col(t):
    for (t0, c0), (t1, c1) in zip(PAL, PAL[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            a, b = hx(c0), hx(c1)
            return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))
    return hx(PAL[-1][1])


def A2(cx=C - 8, cy=262, r=118, giro=292, abre=46, grosor=96, pal=None, planeta="arena", anillos=True,
       boca="frente", cola="simple", RB=56, extras_cuerpo=(), pre_boca=None, extras_fin=()):
    global PAL
    PAL = pal or PAL0
    s, cr = lienzo()
    AH, AT = math.radians(-38), math.radians(-38 + giro)     # cabeza arriba-dcha -> cola (horario)
    N = 220

    def eje(t):
        a = AH + (AT - AH) * t
        rr = r - 8 + abre * t ** 2.6                   # por delante del borde del planeta; la cola se abre al final
        return a, rr

    def ancho(t):
        return 2 + grosor * (1 - t) ** 0.85

    def bordes():
        po, pi = [], []
        for k in range(N + 1):
            t = k / N
            a, rr = eje(t)
            w = ancho(t)
            po.append((cx + (rr + w * .5) * math.cos(a), cy + (rr + w * .5) * math.sin(a)))
            pi.append((cx + (rr - w * .5) * math.cos(a), cy + (rr - w * .5) * math.sin(a)))
        return po, pi

    po, pi = bordes()

    def cuerpo(c):
        c.move_to(*po[0])
        for p in po[1:]:
            c.line_to(*p)
        for p in reversed(pi):
            c.line_to(*p)
        c.close_path()

    a0, r0 = eje(0)
    hxx, hyy = cx + (r0 + 2) * math.cos(a0), cy + (r0 + 2) * math.sin(a0)

    ctx = dict(po=po, pi=pi, eje=eje, ancho=ancho, cx=cx, cy=cy, N=N, hxx=hxx, hyy=hyy, RB=RB, col=col, a0=a0,
               s=s, cuerpo=cuerpo, AT=AT, r=r)
    # resplandor de todo
    suave(s, hx("#f3cfa2"), 24, .30, lambda c: (c.arc(cx, cy, r, 0, 6.3), c.fill()))
    suave(s, NAR, 22, .55, lambda c: (cuerpo(c), c.fill(), c.arc(hxx, hyy, RB, 0, 6.3), c.fill()))
    # planeta
    if planeta == "arena":
        disco_arena(cr, cx, cy, r)
        dunas_en_disco(cr, cx, cy, r, 4, .2)
    elif planeta == "arrakis":                       # arena de Arrakis: ocre calido, dunas tostadas
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        g = cairo.LinearGradient(0, cy - r, 0, cy + r)
        g.add_color_stop_rgb(0, *hx("#f2cf94")); g.add_color_stop_rgb(.45, *hx("#e2ad68")); g.add_color_stop_rgb(1, *hx("#c4823f"))
        cr.set_source(g); cr.fill()
        cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
        for i in range(5):                           # dunas: cresta clara + ladera en sombra
            y = cy - r * .55 + i * r * .3
            cr.move_to(cx - r, y + r * .12)
            cr.curve_to(cx - r * .45, y - r * .2, cx + r * .05, y + r * .16, cx + r, y - r * .1)
            cr.line_to(cx + r, y + r * .02); cr.curve_to(cx + r * .05, y + r * .3, cx - r * .45, y - r * .04, cx - r, y + r * .26)
            cr.close_path(); cr.set_source_rgba(*hx("#9a5a24"), .22); cr.fill()
            cr.move_to(cx - r, y + r * .12)
            cr.curve_to(cx - r * .45, y - r * .2, cx + r * .05, y + r * .16, cx + r, y - r * .1)
            cr.set_source_rgba(*hx("#fbe3b4"), .55); cr.set_line_width(3); cr.stroke()
        g = cairo.RadialGradient(cx - r * .45, cy - r * .55, r * .15, cx, cy, r * 1.2)
        g.add_color_stop_rgba(0, 1, .95, .85, .25); g.add_color_stop_rgba(.5, 1, 1, 1, 0); g.add_color_stop_rgba(1, .2, .08, .02, .7)
        cr.arc(cx, cy, r, 0, 2 * math.pi); cr.set_source(g); cr.fill()
        cr.restore()
    else:                                            # planeta de noche: azul de especia oscuro con dunas cian
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        g = cairo.RadialGradient(cx - r * .4, cy - r * .5, r * .1, cx, cy, r * 1.1)
        g.add_color_stop_rgb(0, *hx("#2b6f86")); g.add_color_stop_rgb(.6, *hx("#123a52")); g.add_color_stop_rgb(1, *hx("#081622"))
        cr.set_source(g); cr.fill()
        cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip(); cr.set_line_width(5)
        for i in range(4):
            y = cy - r * .35 + i * r * .32
            cr.move_to(cx - r, y); cr.curve_to(cx - r * .4, y - r * .22, cx + r * .1, y + r * .18, cx + r, y - r * .08)
            cr.set_source_rgba(*hx("#5cf6ee"), .22); cr.stroke()
        cr.restore()
    # sombra del gusano sobre el planeta
    m = cairo.ImageSurface(cairo.FORMAT_A8, S, S); mc = cairo.Context(m)
    cuerpo(mc); mc.fill(); mc.arc(hxx, hyy, RB, 0, 6.3); mc.fill(); m.flush()
    im = Image.frombuffer("L", (S, S), bytes(m.get_data()), "raw", "L", m.get_stride(), 1).filter(ImageFilter.GaussianBlur(14))
    st = cairo.Format.A8.stride_for_width(S)
    rows = b"".join(im.tobytes()[i * S:(i + 1) * S] + b"\0" * (st - S) for i in range(S))
    sm = cairo.ImageSurface.create_for_data(bytearray(rows), cairo.FORMAT_A8, S, S, st)
    cr.save(); cr.arc(cx, cy, r, 0, 2 * math.pi); cr.clip()
    cr.set_source_rgba(.25, .1, .02, .55); cr.mask_surface(sm, -6, 8); cr.restore()
    # cuerpo en rodajas con el color a lo largo (dorado en la cabeza -> rojizo en la cola)
    for k in range(N):
        q = [po[k], po[min(N, k + 2)], pi[min(N, k + 2)], pi[k]]
        cr.move_to(*q[0])
        for p in q[1:]:
            cr.line_to(*p)
        cr.close_path()
        cr.set_source_rgb(*col(k / N))
        cr.fill()
    # volumen: sombra en el borde interior, brillo en el lomo exterior
    for lado, rgba, f in ((pi, (.3, .08, .0, .45), .0), (po, (1, .95, .8, .5), .0)):
        pass
    cr.save(); cuerpo(cr); cr.clip()
    cr.set_line_width(16)
    cr.move_to(*pi[0])
    for p in pi[1:]:
        cr.line_to(*p)
    cr.set_source_rgba(.28, .07, .0, .35); cr.stroke()
    cr.set_line_width(5)
    for k in range(N - 25):
        t = k / N
        a, rr = eje(t)
        w = ancho(t)
        x, y = cx + (rr + w * .30) * math.cos(a), cy + (rr + w * .30) * math.sin(a)
        (cr.move_to if k == 0 else cr.line_to)(x, y)
    cr.set_source_rgba(1, .94, .78, .42); cr.stroke()
    # anillos del cuerpo, curvados
    cr.set_line_width(2.2)
    for k in (range(18, N - 30, 15) if anillos else ()):
        t = k / N
        a, rr = eje(t)
        w = ancho(t)
        p1 = (cx + (rr - w / 2) * math.cos(a), cy + (rr - w / 2) * math.sin(a))
        p2 = (cx + (rr + w / 2) * math.cos(a), cy + (rr + w / 2) * math.sin(a))
        mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
        tx, ty = -math.sin(a), math.cos(a)
        cr.move_to(*p1)
        cr.curve_to(mx + tx * w * .18 - (p2[0] - p1[0]) * .2, my + ty * w * .18 - (p2[1] - p1[1]) * .2,
                    mx + tx * w * .18 + (p2[0] - p1[0]) * .2, my + ty * w * .18 + (p2[1] - p1[1]) * .2, *p2)
        cr.set_source_rgba(.35, .12, .02, .32); cr.stroke()
    for f in extras_cuerpo:
        f(cr, ctx)
    cr.restore()
    if cola == "llama":
        for (dr, da, wmax, al) in ((26, .30, 18, .9), (-14, .22, 12, .75)):
            pts = []
            for k in range(41):
                t = k / 40
                a = AT - .55 + (.55 + da) * t
                rr = r - 8 + abre + 6 + dr * t ** 1.5
                pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), wmax * math.sin(math.pi * t) ** .8 * (1 - t) + .5))
            cr.move_to(pts[0][0], pts[0][1])
            for x, y, w in pts:
                cr.line_to(x, y)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            for x0, y0, w in pts[::1]:
                pass
            cr.new_path()
            for i in range(len(pts) - 1):
                x0, y0, w = pts[i]; x1, y1, _ = pts[i + 1]
                cr.move_to(x0, y0); cr.line_to(x1, y1); cr.set_line_width(w)
                cr.set_source_rgba(*col(.8 + .2 * i / 40), al); cr.stroke()
    # cabeza: boca abierta mirando al frente, labio de arena, garganta de especia, dientes
    if boca == "perfil":
        if pre_boca:
            pre_boca(cr, ctx)
        cr.save(); cr.translate(hxx, hyy); cr.rotate(a0 - math.pi / 2 - .35); cr.scale(.62, 1); cr.translate(-hxx, -hyy)
    elif pre_boca:
        pre_boca(cr, ctx)
    cr.arc(hxx, hyy, RB, 0, 2 * math.pi)
    g = cairo.LinearGradient(hxx - RB, hyy - RB, hxx + RB, hyy + RB)
    g.add_color_stop_rgb(0, *hx("#ffe39a")); g.add_color_stop_rgb(1, *hx("#f5a423"))
    cr.set_source(g); cr.fill()
    cr.arc(hxx, hyy, RB - 9, 0, 2 * math.pi)
    g = cairo.RadialGradient(hxx + 4, hyy + 4, 2, hxx, hyy, RB - 9)
    g.add_color_stop_rgb(0, *hx("#ffb347")); g.add_color_stop_rgb(.3, *hx("#7a2a06")); g.add_color_stop_rgb(1, *OSC)
    cr.set_source(g); cr.fill()
    for anillo, (ra, rb_, n) in enumerate(((RB - 9, RB - 24, 18), (RB - 26, RB - 34, 14))):
        for k in range(n):
            t = 2 * math.pi * (k + .5 * anillo) / n
            dt = math.pi / n * .75
            cr.move_to(hxx + ra * math.cos(t - dt), hyy + ra * math.sin(t - dt))
            cr.line_to(hxx + rb_ * math.cos(t), hyy + rb_ * math.sin(t))
            cr.line_to(hxx + ra * math.cos(t + dt), hyy + ra * math.sin(t + dt))
            cr.close_path()
        cr.set_source_rgba(*hx("#fcf2d9"), 1 if anillo == 0 else .7); cr.fill()
    cr.arc(hxx, hyy, RB - .5, 0, 2 * math.pi)
    cr.set_source_rgba(1, .97, .85, .5); cr.set_line_width(2); cr.stroke()
    if boca == "perfil":
        cr.restore()
    for f in extras_fin:
        f(cr, ctx)
    return s


VARIANTES = [
    ("1", "BASE", dict()),
    ("2", "MAS VUELTA", dict(giro=350, abre=74, grosor=84, r=104, cy=266)),
    ("3", "BOCA DE PERFIL", dict(boca="perfil", RB=60)),
    ("4", "COLA EN LLAMA", dict(cola="llama", anillos=False,
                                pal=[(0, "#ffe08a"), (.25, "#ffb02e"), (.55, "#f06a0a"), (.85, "#c8380c"), (1, "#9a1e0a")])),
    ("5", "NOCHE DE ESPECIA", dict(planeta="noche")),
]

if __name__ == "__main__":
    import gi
    gi.require_version("Pango", "1.0"); gi.require_version("PangoCairo", "1.0")
    from gi.repository import Pango, PangoCairo
    ims = []
    for k, nom, kw in VARIANTES:
        im = A2(**kw); im.write_to_png(f"A2-{k}.png"); ims.append((k, nom, im))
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
    out.write_to_png("hoja5.png")
    print("ok")
