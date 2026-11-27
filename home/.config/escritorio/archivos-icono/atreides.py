"""Emblema del halcon Atreides reconstruido en poligonos (coordenadas de la imagen del usuario, 237x213)."""
import cairo
C = 120.5                                    # eje de simetria
def esp(p): return [(2*C - x, y) for x, y in p]

# V exterior + tronco central (una sola pieza)
MITAD_V = [(0, 3), (C, 116.5)]
EXTERIOR = (MITAD_V + esp(MITAD_V[::-1])[1:] +
            [(241, 35), (136, 141), (136, 200), (C, 212.5), (105, 200), (105, 141), (0, 35)])
# plumas interiores (izquierda y su espejo)
PLUMA = [(16, 63), (18, 62), (98.5, 141.5), (98.5, 191), (97, 192), (75, 172.5), (75, 147), (16, 88.5)]
# cabeza mirando a la derecha con pico en gancho
CABEZA = [(99.5, 90), (120, 69), (138, 69), (141, 70), (143, 72.5), (143, 76.5), (141.5, 78),
          (139.5, 75), (136.5, 74.5), (131.5, 80), (140, 89.5), (120, 109.5)]
PIEZAS = [EXTERIOR, PLUMA, esp(PLUMA)[::-1], CABEZA]
ANCHO, ALTO = 241, 213

def trazar(cr, x0, y0, k):
    for p in PIEZAS:
        for i, (x, y) in enumerate(p):
            (cr.move_to if i == 0 else cr.line_to)(x0 + x*k, y0 + y*k)
        cr.close_path()

if __name__ == "__main__":
    from PIL import Image, ImageChops
    k = 4
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, 237*k, 213*k); cr = cairo.Context(s)
    cr.set_source_rgb(1, 1, 1); cr.paint(); cr.set_source_rgb(0, 0, 0); trazar(cr, 0, 0, k); cr.fill()
    s.write_to_png('emblema_prueba.png')
    orig = Image.open('../portapapeles/copiada.png').convert('RGBA')
    bg = Image.new('RGBA', orig.size, (255,255,255,255)); bg.alpha_composite(orig)
    o = bg.convert('L').resize((237*k, 213*k), Image.BICUBIC)
    mio = Image.open('emblema_prueba.png').convert('L')
    # rojo = solo original, cian = solo mio, negro = ambos
    r = Image.merge('RGB', (mio, o, o))
    r.save('comparacion.png')
