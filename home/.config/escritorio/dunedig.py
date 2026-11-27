"""Numeros (reloj poster) con la tipografia de los logos de Dune (Villeneuve): trazo fino uniforme,
extremos rectos, solo semicirculos y rectas, sin 'espinas' (D = ⊃, U, N = ∩, E = ⊂),
letras casi cuadradas y muy separadas."""
import math, cairo
OCHO_ANCHO = 1.15                           # ancho del 8 respecto a los circulos originales (+15 %)
P = dict(W=0.80, W1=0.0, WC=0.10, T=0.068, ESP=0.85)

def _d(cr, ch, x, H, W, t):
    yT, yB = t / 2, H - t / 2
    xl, xr = x + t / 2, x + W - t / 2
    r = (xr - xl) / 2                       # semicirculo de todo el ancho
    cx = (xl + xr) / 2
    h2 = (yB - yT) / 2; yM = yT + h2
    rb = h2 / 2                             # cuencos de media altura (3, 5)
    rad = math.radians
    def cerca(a, b):
        if not cr.has_current_point(): return False
        px, py = cr.get_current_point(); return abs(px - a) < 0.5 and abs(py - b) < 0.5
    def L(a, b, c, d):                      # continua el trazo si empieza donde acaba el anterior
        if not cerca(a, b): cr.move_to(a, b)
        cr.line_to(c, d)
    def A(x0, y0, rr, a0, a1):
        sx, sy = x0 + rr * math.cos(rad(a0)), y0 + rr * math.sin(rad(a0))
        if not cerca(sx, sy): cr.new_sub_path()
        cr.arc(x0, y0, rr, rad(a0), rad(a1))
    def An(x0, y0, rr, a0, a1):             # arco en sentido contrario
        sx, sy = x0 + rr * math.cos(rad(a0)), y0 + rr * math.sin(rad(a0))
        if not cerca(sx, sy): cr.new_sub_path()
        cr.arc_negative(x0, y0, rr, rad(a0), rad(a1))
    if ch == "0":                           # U + ∩ : estadio
        A(cx, yT + r, r, 180, 360); L(xr, yT + r, xr, yB - r)
        A(cx, yB - r, r, 0, 180); L(xl, yB - r, xl, yT + r)
    elif ch == "1":
        L(x + W / 2, yT, x + W / 2, yB)
    elif ch == "2":                         # ⊃ arriba y ⊂ abajo (sin diagonal)
        L(xl, yT, xr - rb, yT); A(xr - rb, yT + rb, rb, 270, 450)
        L(xr - rb, yM, xl + rb, yM); An(xl + rb, yM + rb, rb, 270, 90)
        L(xl + rb, yB, xr, yB)
    elif ch == "3":                         # dos ⊃ apilados (como la D, sin espina)
        L(xl, yT, xr - rb, yT); A(xr - rb, yT + rb, rb, 270, 450)
        L(xr - rb, yM, x + W * 0.35, yM)
        A(xr - rb, yM + rb, rb, 270, 450); L(xr - rb, yB, xl, yB)
    elif ch == "4":                         # U cuadrada de esquinas suaves; la pata derecha baja a la base
        rc = rb * 0.45; yU = yM + t
        L(xl, yT, xl, yU - rc); An(xl + rc, yU - rc, rc, 180, 90)
        L(xl + rc, yU, xr - rc, yU); An(xr - rc, yU - rc, rc, 90, 0)
        cr.move_to(xr, yT); cr.line_to(xr, yB)      # pata derecha entera
    elif ch == "5":                         # un solo trazo, esquinas curvas (no una S):
        rc = rb * 0.45                      # barra <- esquina, bajada, esquina -> barra, ⊃, base
        L(xr, yT, xl + rc, yT); An(xl + rc, yT + rc, rc, 270, 180)
        L(xl, yT + rc, xl, yM - rc); An(xl + rc, yM - rc, rc, 180, 90)
        L(xl + rc, yM, xr - rb, yM); A(xr - rb, yM + rb, rb, 270, 450)
        L(xr - rb, yB, xl, yB)
    elif ch == "6":                         # todo esquinas pequeñas, como el 4
        rc = rb * 0.45
        L(xr, yT, xl + rc, yT); An(xl + rc, yT + rc, rc, 270, 180)
        L(xl, yT + rc, xl, yB - rc); An(xl + rc, yB - rc, rc, 180, 90)
        L(xl + rc, yB, xr - rc, yB); An(xr - rc, yB - rc, rc, 90, 0)
        L(xr, yB - rc, xr, yM + rc); An(xr - rc, yM + rc, rc, 0, -90)
        L(xr - rc, yM, xl + rc, yM); A(xl + rc, yM - rc, rc, 90, 180)   # se funde con la vertical (como el 4)
    elif ch == "7":                         # barra -> esquina curva -> bajada (sin diagonal)
        rc = rb * 0.45
        L(xl, yT, xr - rc, yT); A(xr - rc, yT + rc, rc, 270, 360)
        L(xr, yT + rc, xr, yB)
    elif ch == "8":                         # dos circulos ensanchados (elipses) en OCHO_ANCHO
        r1 = h2 * 0.46
        r2 = (yB - yT - 2 * r1) / 2
        for yc, rr in ((yT + r1, r1), (yB - r2, r2)):
            cr.new_sub_path(); cr.save(); cr.translate(cx, yc); cr.scale(OCHO_ANCHO, 1)
            cr.arc(0, 0, rr, 0, 2 * math.pi); cr.restore(); cr.close_path()
    elif ch == "9":                         # el 6 girado, esquinas pequeñas
        rc = rb * 0.45
        L(xl, yB, xr - rc, yB); An(xr - rc, yB - rc, rc, 90, 0)
        L(xr, yB - rc, xr, yT + rc); An(xr - rc, yT + rc, rc, 0, -90)
        L(xr - rc, yT, xl + rc, yT); An(xl + rc, yT + rc, rc, 270, 180)
        L(xl, yT + rc, xl, yM - rc); An(xl + rc, yM - rc, rc, 180, 90)
        L(xl + rc, yM, xr - rc, yM); An(xr - rc, yM - rc, rc, 90, 0)   # se funde con la vertical (como el 4)


def _ancho_glifo(ch, H):
    if ch == ":":
        return P["WC"] * H
    if ch == "°":
        return 0.30 * H
    if ch == "-":
        return 0.45 * H
    if ch == " ":
        return 0.35 * H
    return P["W"] * H


def ancho(txt, H, esp=None):
    e = P["ESP"] if esp is None else esp
    return sum(_ancho_glifo(c, H) for c in txt) + sum(_hueco(c, e, H) for c in txt[1:])


def _hueco(ch, e, H):
    """Separacion antes de ch: el simbolo de grados va pegado al numero."""
    return e * H * (0.35 if ch == "°" else 1)


def dibujar(cr, txt, x, y, H, esp=None, t=None):
    """Dibuja el texto con la esquina sup-izq en (x, y) y altura H, con la fuente
    actual del contexto. esp: separacion (en altos); t: grosor del trazo."""
    e = P["ESP"] if esp is None else esp
    t = P["T"] * H if t is None else t
    cr.save(); cr.translate(0, y); cr.set_line_width(t); cr.set_line_cap(0); cr.set_line_join(cairo.LINE_JOIN_MITER)
    xx = x
    for i, ch in enumerate(txt):
        if i: xx += _hueco(ch, e, H)
        Wd = _ancho_glifo(ch, H)
        if ch == ":":
            for cy in (H * 0.32, H * 0.68):
                cr.new_sub_path(); cr.arc(xx + Wd / 2, cy, t * 0.75, 0, 2 * math.pi)
            cr.fill()
        elif ch == "°":                     # circulo pequeño arriba
            r = H * 0.12
            cr.new_path(); cr.arc(xx + Wd / 2, r + t / 2, r, 0, 2 * math.pi); cr.stroke()
        elif ch == "-":
            cr.new_path(); cr.move_to(xx, H / 2); cr.line_to(xx + Wd, H / 2); cr.stroke()
        elif ch != " ":
            cr.new_path(); _d(cr, ch, xx, H, Wd, t); cr.stroke()
        xx += Wd
    cr.restore()
