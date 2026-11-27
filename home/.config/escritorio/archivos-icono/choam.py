"""Emblema CHOAM (sin letras) reconstruido; coordenadas de la imagen del usuario (300x300)."""
import cairo, math
CX, CY = 149, 122
R_ARO, R_DISCO, R_ARCO = 43.5, 34, 50
LW = 3.0
LINEAS = [(116.5, 13.75), (124, 17.5), (132, 21), (140.25, 25), (148.25, 28.75)]  # (y, x exterior izq)
X0, Y0, X1, Y1 = 12, 62, 286, 182   # caja del emblema

def _hasta(r, y):
    dy = y - CY
    return math.sqrt(max(r*r - dy*dy, 0))

def trazar(cr, ox, oy, k, linea, rojo, negro):
    """linea/rojo/negro: funciones que ponen la fuente en cr (o None para no pintar ese elemento)."""
    P = lambda x, y: (ox + x*k, oy + y*k)
    cr.save()
    cr.set_line_width(LW*k); cr.set_line_cap(cairo.LINE_CAP_ROUND); cr.set_line_join(cairo.LINE_JOIN_ROUND)
    # disco
    if rojo:
        cr.move_to(*P(CX - R_DISCO, CY)); cr.arc(*P(CX, CY), R_DISCO*k, math.pi, 2*math.pi); cr.close_path(); rojo(cr); cr.fill()
    if negro:
        cr.move_to(*P(CX + R_DISCO, CY)); cr.arc(*P(CX, CY), R_DISCO*k, 0, math.pi); cr.close_path(); negro(cr); cr.fill()
    # aro, arco exterior inferior, palitos
    cr.new_path(); cr.arc(*P(CX, CY), R_ARO*k, 0, 2*math.pi)
    a = math.asin((LINEAS[3][0] - CY) / R_ARCO)
    cr.new_sub_path(); cr.arc(*P(CX, CY), R_ARCO*k, a, math.pi - a)
    for y0, y1 in ((63, CY - R_ARO), (CY + R_ARO, 181)):
        cr.move_to(*P(CX, y0)); cr.line_to(*P(CX, y1))
    # alas
    for i, (y, xe) in enumerate(LINEAS):
        for lado in (-1, 1):
            ext = CX + lado*(CX - xe)
            if i == 0:
                xi = CX + lado*48.5
                cr.move_to(*P(ext, y)); cr.line_to(*P(xi, y)); cr.line_to(*P(xi, LINEAS[1][0]))
            else:
                r = R_ARO if i < 3 else R_ARCO
                xi = CX + lado*_hasta(r, y)
                cr.move_to(*P(ext, y)); cr.line_to(*P(xi, y))
    linea(cr); cr.stroke()
    cr.restore()

if __name__ == "__main__":
    from PIL import Image
    k = 3
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, 300*k, 300*k); cr = cairo.Context(s)
    cr.set_source_rgb(1, 1, 1); cr.paint()
    neg = lambda c: c.set_source_rgb(0, 0, 0)
    trazar(cr, 0, 0, k, neg, neg, neg)
    s.write_to_png('choam_prueba.png')
    o = Image.open('../portapapeles/choam.png').convert('L').point(lambda v: 0 if v < 110 else 255).resize((300*k, 300*k))
    m = Image.open('choam_prueba.png').convert('L')
    Image.merge('RGB', (m, o, o)).crop((0, 150, 900, 570)).save('choam_comparacion.png')
