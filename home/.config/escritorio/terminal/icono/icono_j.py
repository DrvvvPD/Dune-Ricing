import cairo
import atreides as A
from halcon import base, arena
from maqueta import suave, hx, S

s = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S); cr = cairo.Context(s)
base(cr)
k = 1.22; x0 = 256 - A.ANCHO*k/2; y0 = 92
x, y, size, lw = 214, 372, 40, 13
def emblema(c): A.trazar(c, x0, y0, k); c.fill()
def prompt(c):
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_width(lw)
    c.move_to(x, y); c.line_to(x+size*0.7, y+size/2); c.line_to(x, y+size)
    c.move_to(x+size*0.95, y+size); c.line_to(x+size*1.7, y+size); c.stroke()
suave(s, hx('#f3cfa2'), 14, 0.30, lambda c: (emblema(c), prompt(c)))
cr.set_source(arena(y0, y + size)); emblema(cr)          # un solo degradado arena para todo
cr.set_source(arena(y0, y + size)); prompt(cr)
s.write_to_png('icono_J.png')
