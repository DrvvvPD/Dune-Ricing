import cairo, math
from maqueta import squircle, suave, hx, S, M, W, CIAN, NAR, CREMA
from PIL import Image

# media silueta derecha del halcon (x>=50), en caja 0..100; se refleja
R = [(54,34),(56.5,36),(70,24),(91,5),(85,17.5),(94,17),(83,27.5),(92,29.5),(79,37.5),(87,42),(72,44),
     (62,46),(56.5,52),(57.5,63),(62,74),(55,70.5),(53,77.5),(50,73.5)]
CABEZA = [(46,34),(46,30.5),(45.6,27.6),(42.2,28.6),(43.2,25.6),(46,22.2),(49.2,20.6),(52.6,21.6),(54.6,25),(55,29.5)]
OJO = (49.6, 24.2)

def silueta(cr, ox, oy, k):
    pts = R + [(100-x, y) for x, y in reversed(R[:-1])] + CABEZA
    for i, (x, y) in enumerate(pts):
        (cr.move_to if i == 0 else cr.line_to)(ox + x*k, oy + y*k)
    cr.close_path()

def base(cr):
    squircle(cr, M, M, W)
    g = cairo.LinearGradient(0, M, 0, M+W)
    g.add_color_stop_rgb(0, *hx('#26262a')); g.add_color_stop_rgb(1, *hx('#0d0d0f'))
    cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgba(1,1,1,0.10); cr.set_line_width(4); cr.stroke()
    cr.save(); squircle(cr, M, M, W); cr.clip()
    g = cairo.LinearGradient(0,M,0,260); g.add_color_stop_rgba(0,1,1,1,0.08); g.add_color_stop_rgba(1,1,1,1,0)
    cr.set_source(g); cr.paint(); cr.restore()

def arena(y0, y1):
    g = cairo.LinearGradient(0, y0, 0, y1)
    for p, c in ((0,'#fefaf0'),(0.4,'#fcf2d9'),(0.8,'#f9e2bd'),(1,'#f1d0a6')):
        g.add_color_stop_rgb(p, *hx(c))
    return g

def ojos(s, cr, ox, oy, k, r):
    pts = [(ox+OJO[0]*k, oy+OJO[1]*k)]
    def dib(c):
        for x, y in pts: c.arc(x, y, r, 0, 6.29); c.fill()
    suave(s, CIAN, r*2.2, 0.9, dib)
    cr.set_source_rgb(*CIAN); dib(cr)

def prompt(cr, x, y, size, lw, col_gt, col_cur):
    cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_line_width(lw); cr.set_source_rgb(*col_gt)
    cr.move_to(x, y); cr.line_to(x+size*0.7, y+size/2); cr.line_to(x, y+size); cr.stroke()
    cr.set_source_rgb(*col_cur); cr.move_to(x+size*0.95, y+size); cr.line_to(x+size*1.7, y+size); cr.stroke()

def D():   # halcon grande arriba + prompt pequeño abajo
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32,S,S); cr = cairo.Context(s)
    base(cr)
    ox, oy, k = 256-50*3.3, 70, 3.3
    suave(s, hx('#f3cfa2'), 16, 0.22, lambda c: (silueta(c, ox, oy, k), c.fill()))
    silueta(cr, ox, oy, k); cr.set_source(arena(oy+15*k, oy+80*k)); cr.fill()
    ojos(s, cr, ox, oy, k, 4.5)
    prompt(cr, 200, 352, 52, 16, NAR, CIAN)
    return s

def E():   # halcon solo, a todo el icono, con los ojos cian (el prompt es el propio halcon)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32,S,S); cr = cairo.Context(s)
    base(cr)
    ox, oy, k = 256-50*4.0, 66, 4.0
    suave(s, hx('#f3cfa2'), 18, 0.22, lambda c: (silueta(c, ox, oy, k), c.fill()))
    silueta(cr, ox, oy, k); cr.set_source(arena(oy+15*k, oy+80*k)); cr.fill()
    ojos(s, cr, ox, oy, k, 5.5)
    # cursor naranja bajo la cola
    cr.set_source_rgb(*NAR); cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_width(14)
    cr.move_to(236, 418); cr.line_to(276, 418); cr.stroke()
    return s

def F():   # halcon en linea (monolinea como los numeros del poster), naranja, + cursor cian
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32,S,S); cr = cairo.Context(s)
    base(cr)
    ox, oy, k = 256-50*3.6, 62, 3.6
    suave(s, NAR, 12, 0.45, lambda c: (silueta(c, ox, oy, k), c.set_line_width(14), c.stroke()))
    silueta(cr, ox, oy, k); cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_source_rgb(*NAR); cr.set_line_width(11); cr.stroke()
    ojos(s, cr, ox, oy, k, 4.5)
    cr.set_source_rgb(*CIAN); cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_width(13)
    cr.move_to(232, 412); cr.line_to(280, 412); cr.stroke()
    return s

for n, f in (('D', D), ('E', E), ('F', F)):
    f().write_to_png(f'icono_{n}.png')
