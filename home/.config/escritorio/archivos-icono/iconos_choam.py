import cairo, math, gi
gi.require_version('GdkPixbuf', '2.0'); gi.require_version('Gdk', '3.0')
from gi.repository import GdkPixbuf, Gdk
import choam as C
C.LW = 4.6
from halcon import base, arena
from maqueta import suave, hx, S, M, W, squircle

AMA, ROJO, NEG = hx('#fae77c'), hx('#ea2d2d'), hx('#231e1f')
sol = lambda col: (lambda c: c.set_source_rgb(*col))

def emblema(s, cr, cx, cy, ancho, linea, rojo, negro, brillo=None):
    k = ancho / (C.X1 - C.X0)
    ox = cx - ((C.X0 + C.X1) / 2) * k; oy = cy - ((C.Y0 + C.Y1) / 2) * k
    if brillo:
        suave(s, brillo, 10, 0.30, lambda c: C.trazar(c, ox, oy, k, lambda c2: c2.set_source_rgb(1,1,1),
                                                      lambda c2: c2.set_source_rgb(1,1,1), lambda c2: c2.set_source_rgb(1,1,1)))
    C.trazar(cr, ox, oy, k, linea, rojo, negro)

def nuevo():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, S, S); return s, cairo.Context(s)

def carpeta(cr, atras, frente):
    # carpeta estilo macOS: lengueta + cuerpo
    def rr(x, y, w, h, r):
        cr.new_sub_path(); cr.arc(x+w-r, y+r, r, -math.pi/2, 0); cr.arc(x+w-r, y+h-r, r, 0, math.pi/2)
        cr.arc(x+r, y+h-r, r, math.pi/2, math.pi); cr.arc(x+r, y+r, r, math.pi, 3*math.pi/2); cr.close_path()
    cr.new_path(); rr(52, 96, 170, 80, 22); rr(52, 122, 408, 300, 26); cr.set_source_rgb(*atras); cr.fill()
    g = cairo.LinearGradient(0, 150, 0, 440)
    g.add_color_stop_rgb(0, *frente[0]); g.add_color_stop_rgb(1, *frente[1])
    cr.new_path(); rr(52, 152, 408, 280, 26); cr.set_source(g); cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.25); cr.set_line_width(2); cr.stroke()

# K · carpeta en el amarillo CHOAM
s, cr = nuevo()
carpeta(cr, hx('#d9c25a'), (hx('#fdeea0'), hx('#f2d862')))
emblema(s, cr, 256, 300, 380, sol(NEG), sol(ROJO), sol(NEG))
s.write_to_png('icono_K.png')

# L · cristal negro (familia de la terminal): lineas arena, sol rojo sobre arena
s, cr = nuevo(); base(cr)
emblema(s, cr, 256, 262, 430, lambda c: c.set_source(arena(200, 330)), sol(ROJO), lambda c: c.set_source(arena(262, 300)), hx('#f3cfa2'))
s.write_to_png('icono_L.png')

# M · squircle amarillo CHOAM con el emblema original
s, cr = nuevo()
squircle(cr, M, M, W); g = cairo.LinearGradient(0, M, 0, M+W)
g.add_color_stop_rgb(0, *hx('#fcec92')); g.add_color_stop_rgb(1, *hx('#efd45c')); cr.set_source(g); cr.fill_preserve()
cr.set_source_rgba(0, 0, 0, 0.12); cr.set_line_width(3); cr.stroke()
emblema(s, cr, 256, 262, 430, sol(NEG), sol(ROJO), sol(NEG))
s.write_to_png('icono_M.png')

# N · tu carpeta naranja actual con el emblema grabado en oscuro
s, cr = nuevo()
pb = GdkPixbuf.Pixbuf.new_from_file_at_size('@HOME@/.local/share/icons/WhiteSur-oscuro/places/scalable/folder.svg', S, S)
Gdk.cairo_set_source_pixbuf(cr, pb, (S - pb.get_width())/2, (S - pb.get_height())/2); cr.paint()
emblema(s, cr, 256, 300, 370, lambda c: c.set_source_rgba(*hx('#5a2400'), 0.85), sol(hx('#fff1dc')), lambda c: c.set_source_rgba(*hx('#5a2400'), 0.85))
s.write_to_png('icono_N.png')
