"""Letania contra el miedo: aparece en la parte baja de la pantalla al hacer doble clic
en un ojo de la figura (la zona activa la pone poster.py en su ventana).

Estilo B "Arena": Cormorant Garamond cursiva, arena dorada con resplandor arenoso, sombra
difusa detras del bloque; las letras se ASIENTAN una a una (caen unos px y aparecen).
Rendimiento: cada verso se pre-renderiza una vez (texto+sombra y su resplandor) y la
animacion solo recorta/pinta trozos por letra -> barato en cada fotograma.

Ventana transparente que no recibe clics; cuando no se ve esta OCULTA (unmap): aparcarla
fuera no sirve, xfwm4 la recoloca en pantalla y su marco se come los clics del ojo.
Doble clic otra vez en el ojo -> se desvanece; si no, se ha ido del todo a los DURACION s.
Una linea vacia en TEXTO = separacion de estrofa (media linea)."""
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TEXTO = """—No conoceré el miedo.
El miedo mata la mente.
El miedo es el pequeño mal que conduce a la destrucción total.
Afrontaré mi miedo.
Permitiré que pase sobre mí y a través de mí.
Y cuando haya pasado, giraré mi ojo interior para escrutar su camino.
Allí por donde mi miedo haya pasado ya no quedará nada, sólo estaré yo."""

FUENTE = "Cormorant Garamond Medium Italic 29.7"   # ~37 pt a 96 ppp (GTK aqui va a 120 ppp)
AUTOR = "— Herbert, Frank"             # firma (vacio = sin firma)
AUTOR_FUENTE = "Cormorant Garamond Medium Italic 19"
AUTOR_ESP = 2.2                        # firma mas espaciada
AUTOR_OPAC = 0.85
AUTOR_HUECO = 0.45                     # separacion extra antes de la firma (en lineas)
CONTORNO = 4.0                         # grosor del contorno oscuro (para la letra principal)
ESPACIADO = 0.85                        # px extra entre letras
COLOR = (0.945, 0.816, 0.651)          # arena #f1d0a6 (referencia del resplandor)
COLOR_ARRIBA = (0.996, 0.957, 0.886)   # #fef4e2 crema muy clara: letras mas luminosas
COLOR_ABAJO = (0.973, 0.871, 0.725)    # #f8deb9 arena clara
BRILLO = (0.953, 0.812, 0.635, 0.36, 11)   # color, opacidad, radio del resplandor
SOMBRA = 0.45                          # contorno oscuro para leerse sobre el naranja
FONDO_OSCURO = 0.32                    # sombra difusa detras del bloque
INTERLINEA = 1.42
ABAJO = 215                            # margen inferior (deja sitio al dock)
MARGEN = 205                           # aire alrededor del bloque (resplandor + sombra difusa)
# ENTRADA EN ARENA: palabra a palabra; cada palabra se forma con granos que llegan con el viento
# (desde la izquierda) y se frenan al asentarse. TODOS los versos a la vez (ESCALON_MS = 0).
INICIO_MS = 560                        # margen para que los primeros granos vengan de lejos
VERSO_MS = 1200                        # cada verso (sus palabras se reparten en este tiempo)
ESCALON_MS = 0                         # retraso entre versos (0 = toda la letania de una)
PALABRA_MS = 480                       # lo que tarda en asentarse una palabra
GRANOS = 0.32                          # fraccion de pixeles de letra que se convierten en grano
# SALIDA EN ARENA: barrido de izquierda a derecha, los granos se los lleva el viento
BARRIDO_S = 2.08                        # lo que tarda el barrido en cruzar el bloque
RAPIDEZ = 1.25                         # granos: mismas trayectorias, 25% mas rapido
SALE_MS = 5040                         # total de la salida (barrido + vida de los granos)
COLOR_GRANO = (0.985, 0.914, 0.806)    # entre COLOR_ARRIBA y COLOR_ABAJO
DURACION = 45                          # s en pantalla como MAXIMO (entrada + lectura + salida)


def ease_out_cubic(t):
    return 1 - (1 - t) ** 3


def _a_cairo(img):
    """PIL RGBA -> cairo ARGB32 premultiplicada"""
    r, g, b, a = img.split()
    pm = Image.merge("RGBA", [Image.composite(c, Image.new("L", img.size, 0), a).point(lambda v: v) for c in (r, g, b)] + [a])
    import numpy as np
    arr = np.asarray(img).astype(np.float32)
    al = arr[..., 3:4] / 255
    arr[..., :3] *= al
    bgra = arr[..., [2, 1, 0, 3]].astype(np.uint8).copy()
    w, h = img.size
    s = cairo.ImageSurface.create_for_data(bytearray(bgra.tobytes()), cairo.FORMAT_ARGB32, w, h, w * 4)
    return s


class Cita(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        scr = Gdk.Screen.get_default()
        self.SW, self.SH = scr.get_width(), scr.get_height()
        self.set_wmclass("deskposter", "Deskposter")   # mismas reglas de picom que el reloj
        self.set_title("Escritorio")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_accept_focus(False)
        self.set_keep_below(True)
        self.stick()
        vis = scr.get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self._preparar()
        self.y = self.SH - ABAJO - self.H + MARGEN
        self.set_default_size(self.W, self.H)
        self.set_size_request(self.W, self.H)
        self.connect("draw", self.on_draw)
        self.connect("realize", lambda w: w.input_shape_combine_region(cairo.Region()))
        self.estado = "oculta"          # oculta | entrando | visible | saliendo
        self.t0 = 0
        self.tick = None
        self.fin = None
        self.realize()

    # --- pre-render
    def _layout(self, cr, fuente=None, esp=None):
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription(fuente or FUENTE))
        at = Pango.AttrList()
        at.insert(Pango.attr_letter_spacing_new(int((ESPACIADO if esp is None else esp) * Pango.SCALE)))
        lay.set_attributes(at)
        return lay

    def _linea(self, v, lh, fuente=None, esp=None, opac=1.0):
        """pre-renderiza una linea: texto (contorno + degradado), resplandor y cajas por letra"""
        tmp = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
        lay = self._layout(tmp, fuente, esp)
        lay.set_text(v, -1)
        tw, th = lay.get_pixel_size()
        pad = 26
        sw, shh = tw + 2 * pad, int(max(lh, th)) + 2 * pad
        s = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, shh)
        cr = cairo.Context(s)
        l2 = self._layout(cr, fuente, esp)
        l2.set_text(v, -1)
        cr.move_to(pad, pad + 2)
        PangoCairo.layout_path(cr, l2)
        cr.set_source_rgba(0.06, 0.01, 0.0, SOMBRA * opac)
        cr.set_line_width(CONTORNO * th / self.th_ref)
        cr.stroke()
        cr.move_to(pad, pad)
        gr = cairo.LinearGradient(0, pad + th * 0.15, 0, pad + th * 0.85)   # degradado vertical en cada letra
        gr.add_color_stop_rgba(0, *COLOR_ARRIBA, opac)
        gr.add_color_stop_rgba(1, *COLOR_ABAJO, opac)
        cr.set_source(gr)
        PangoCairo.show_layout(cr, l2)
        m = cairo.ImageSurface(cairo.FORMAT_A8, sw, shh)       # resplandor: alfa del texto desenfocado
        mc = cairo.Context(m)
        mc.move_to(pad, pad)
        PangoCairo.show_layout(mc, l2)
        m.flush()
        mi = Image.frombuffer("L", (sw, shh), bytes(m.get_data()), "raw", "L", m.get_stride(), 1)
        mi = mi.filter(ImageFilter.GaussianBlur(BRILLO[4])).point(lambda q: int(q * BRILLO[3] * opac))
        col = Image.new("RGBA", (sw, shh), tuple(int(c * 255) for c in BRILLO[:3]) + (0,))
        col.putalpha(mi)
        brillo = _a_cairo(col)
        cajas = []                                              # cajas de cada letra (animacion)
        it = l2.get_iter()
        while True:
            r = it.get_char_extents()
            x0 = r.x / Pango.SCALE + pad
            cajas.append((x0 - 2, x0 + r.width / Pango.SCALE + 3))
            if not it.next_char():
                break
        return [0, 0, s, brillo, cajas, sw, shh, pad, v]

    def _preparar(self):
        tmp = cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1))
        lay = self._layout(tmp)
        lay.set_text("Ág", -1)
        self.th_ref = lay.get_pixel_size()[1]
        lh = self.th_ref * INTERLINEA
        self.W = self.SW
        self.versos = []                 # [y, x, surf_texto, surf_brillo, cajas, ancho, alto, pad]
        y = MARGEN
        for v in TEXTO.split("\n"):
            if not v.strip():
                y += lh * 0.5
                continue
            e = self._linea(v, lh)
            e[0], e[1] = y, (self.W - e[5]) / 2
            self.versos.append(e)
            y += lh
        ancho_max = max(e[5] - 2 * e[7] for e in self.versos)
        if AUTOR:                         # firma: mas pequeña, alineada a la derecha del bloque
            y += lh * AUTOR_HUECO
            e = self._linea(AUTOR, lh * 0.7, AUTOR_FUENTE, AUTOR_ESP, AUTOR_OPAC)
            e[0] = y
            e[1] = (self.W + ancho_max) / 2 - (e[5] - e[7])
            self.versos.append(e)
            y += lh * 0.7
        self.H = int(y + MARGEN)
        self.n = len(self.versos)
        # sombra difusa detras del bloque
        bw = ancho_max + 2 * 26 + 300
        sh = Image.new("L", (self.W, self.H), 0)
        ImageDraw.Draw(sh).ellipse(((self.W - bw) / 2, MARGEN - 70, (self.W + bw) / 2, self.H - MARGEN + 70),
                                   fill=int(255 * FONDO_OSCURO))
        sh = sh.filter(ImageFilter.GaussianBlur(95))   # mas difusa = mas suave
        neg = Image.new("RGBA", (self.W, self.H), (12, 3, 0, 0))
        neg.putalpha(sh)
        self.sombra = _a_cairo(neg)
        self._preparar_arena()

    # --- arena: palabras, granos y mapa de barrido (todo pre-calculado una vez)
    def _preparar_arena(self):
        rng = np.random.default_rng(7)
        self.palabras = []               # (verso, x0, x1 en coords de su superficie, inicio_ms)
        for i, e in enumerate(self.versos):
            v, cajas = e[8], e[4]
            v0 = INICIO_MS + i * ESCALON_MS
            n = len(v)
            pos = 0
            for w in v.split(" "):
                if w and pos + len(w) <= len(cajas):
                    frac = pos / max(1, n)
                    self.palabras.append((i, cajas[pos][0], cajas[pos + len(w) - 1][1],
                                          v0 + (VERSO_MS - PALABRA_MS) * frac))
                pos += len(w) + 1
        self.entra_ms = INICIO_MS + (self.n - 1) * ESCALON_MS + VERSO_MS + PALABRA_MS
        # region que ocupa el texto (para el mapa de barrido de la salida)
        self.RX0 = int(min(e[1] for e in self.versos))
        self.RX1 = int(max(e[1] + e[5] for e in self.versos)) + 1
        self.RY0 = int(min(e[0] - e[7] for e in self.versos))
        self.RY1 = int(max(e[0] - e[7] + e[6] for e in self.versos)) + 1
        rw, rh = self.RX1 - self.RX0, self.RY1 - self.RY0
        ruido = np.asarray(Image.fromarray((rng.random((rh // 8 + 2, rw // 8 + 2)) * 255).astype(np.uint8))
                           .resize((rw, rh), Image.BICUBIC)).astype(np.float32) / 255
        xx = np.arange(rw, dtype=np.float32)[None, :]
        yy = np.arange(rh, dtype=np.float32)[:, None]
        self.TD = ((0.15 + 0.5 * ruido + 0.2 * rng.random((rh, rw), dtype=np.float32) + 0.25 * yy / rh) / RAPIDEZ
                   + BARRIDO_S * xx / rw).astype(np.float32)
        self.ma_stride = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_A8, rw)
        self.ma_buf = np.zeros((rh, self.ma_stride), np.uint8)
        self.ma_surf = cairo.ImageSurface.create_for_data(memoryview(self.ma_buf), cairo.FORMAT_A8, rw, rh, self.ma_stride)
        # granos: pixeles de las letras
        X, Y, C, A, TS, PW = [], [], [], [], [], []
        for i, e in enumerate(self.versos):
            surf, sw, shh = e[2], e[5], e[6]
            surf.flush()
            arr = np.ndarray((shh, surf.get_stride() // 4, 4), np.uint8, surf.get_data())[:, :sw].astype(np.float32)
            al = arr[..., 3]
            sel = (al > 90) & (rng.random(al.shape) < GRANOS)
            py, px = np.nonzero(sel)
            pa = arr[py, px]
            col = pa[:, [2, 1, 0]] / np.maximum(pa[:, 3:4], 1)       # des-premultiplicar
            pal = [(k, p) for k, p in enumerate(self.palabras) if p[0] == i]
            bordes = np.array([p[1] for _, p in pal[1:]]) if len(pal) > 1 else np.array([])
            wi = np.searchsorted(bordes, px, side="right")
            for j, (k, p) in enumerate(pal):
                m = wi == j
                if not m.any():
                    continue
                frac = np.clip((px[m] - p[1]) / max(1, p[2] - p[1]), 0, 1)
                TS.append(p[3] + PALABRA_MS * (0.65 * frac + 0.3 * rng.random(m.sum())))
                PW.append(np.full(m.sum(), k))
                X.append(px[m] + e[1]); Y.append(py[m] + e[0] - e[7])
                C.append(col[m]); A.append(pa[m, 3] / 255)
        self.gx = np.concatenate(X).astype(np.float32)
        self.gy = np.concatenate(Y).astype(np.float32)
        self.gc = np.clip(np.concatenate(C), 0, 1).astype(np.float32)
        n = len(self.gx)
        self.ga = (np.concatenate(A) * rng.uniform(0.6, 1.0, n)).astype(np.float32)
        self.gts = (np.concatenate(TS) / 1000).astype(np.float32)          # s en que se asienta
        self.gpal = np.concatenate(PW)
        ix = np.clip(self.gx.astype(int) - self.RX0, 0, rw - 1)
        iy = np.clip(self.gy.astype(int) - self.RY0, 0, rh - 1)
        self.gtd = self.TD[iy, ix]                                         # s en que se suelta
        self.gmedio = rng.random(n) < 0.12
        self.gfase = rng.uniform(0, 2 * math.pi, n).astype(np.float32)
        self.gfrec = (rng.uniform(1.5, 3.5, n) * RAPIDEZ).astype(np.float32)
        self.gamp = rng.uniform(4, 14, n).astype(np.float32)
        # entrada (llegan y se frenan)
        self.in_vx = (rng.uniform(15, 45, n) * RAPIDEZ).astype(np.float32)
        self.in_ax = (rng.uniform(60, 150, n) * RAPIDEZ ** 2).astype(np.float32)
        self.in_vy = (rng.uniform(-30, 30, n) * RAPIDEZ).astype(np.float32)
        self.in_vida = (rng.uniform(1.0, 1.8, n) / RAPIDEZ).astype(np.float32)
        # salida (se los lleva el viento)
        self.out_vx = (rng.uniform(70, 190, n) * RAPIDEZ).astype(np.float32)
        self.out_ax = (rng.uniform(60, 160, n) * RAPIDEZ ** 2).astype(np.float32)
        self.out_vy = (rng.uniform(-45, 5, n) * RAPIDEZ).astype(np.float32)
        self.out_vida = (rng.uniform(1.3, 2.4, n) / RAPIDEZ).astype(np.float32)
        self.t_congelado = None

    # --- control
    def alternar(self):
        if self.estado in ("oculta", "saliendo"):
            self.mostrar()
        else:
            self.ocultar()
        return False

    def mostrar(self):
        self.estado, self.t0 = "entrando", self._ahora()
        self.move(0, self.y)
        self.show_all()
        self.move(0, self.y)
        self._animar()
        if self.fin:
            GLib.source_remove(self.fin)
        self.fin = GLib.timeout_add(int(DURACION * 1000 - SALE_MS), self._auto)   # acaba de irse justo a los DURACION s

    def _auto(self):
        self.fin = None
        if self.estado in ("entrando", "visible"):
            self.ocultar()
        return False

    def ocultar(self):
        # lo que estuviera a medias en la entrada se queda asi y se deshace en arena
        t = self._ahora() - self.t0
        self.t_congelado = min(t, self.entra_ms) if self.estado == "entrando" else self.entra_ms
        self.estado, self.t0 = "saliendo", self._ahora()
        self._animar()

    RETIRA_MS = 200

    def retirar(self, listo):
        """Quitarla deprisa (fundido corto) porque se abre un widget; listo() cuando
        ya no esta en pantalla, para que la foto del fondo del panel salga limpia."""
        if self.estado == "oculta":
            listo()
            return
        if self.fin:
            GLib.source_remove(self.fin)
            self.fin = None
        self.retirada = (self._ahora(), listo)
        self._animar()

    def _ahora(self):
        return GLib.get_monotonic_time() / 1000

    def _animar(self):
        if self.tick is None:
            self.tick = self.add_tick_callback(self._paso)

    def _paso(self, w, clock):
        r = getattr(self, "retirada", None)
        if r is not None and self._ahora() - r[0] >= self.RETIRA_MS:
            self.retirada = None
            self.estado = "oculta"
            self.hide()
            self.tick = None
            GLib.timeout_add(90, lambda: r[1]() and False)   # que picom ya haya repintado sin ella
            return False
        t = self._ahora() - self.t0
        if self.estado == "entrando" and t > self.entra_ms:
            self.estado = "visible"
        elif self.estado == "saliendo" and t > SALE_MS:
            self.estado = "oculta"
            self.hide()
        self.queue_draw()
        if self.estado in ("visible", "oculta") and r is None:
            self.tick = None
            return False
        return True

    # --- dibujo
    def _alfa_palabra(self, t_ms, p):
        k = (t_ms - p[3] - PALABRA_MS * 0.35) / (PALABRA_MS * 0.75)
        k = max(0.0, min(1.0, k))
        return k * k * (3 - 2 * k)

    def _texto(self, cr, t_ms):
        """texto en el estado de la entrada en el instante t_ms"""
        for i, (y, x, s, brillo, cajas, sw, shh, pad, v) in enumerate(self.versos):
            oy = y - pad
            fin_v = INICIO_MS + i * ESCALON_MS + VERSO_MS
            if t_ms >= fin_v + PALABRA_MS:
                cr.set_source_surface(brillo, x, oy); cr.paint()
                cr.set_source_surface(s, x, oy); cr.paint()
                continue
            kv = (t_ms - INICIO_MS - i * ESCALON_MS) / (VERSO_MS + PALABRA_MS)
            if kv <= 0:
                continue
            cr.set_source_surface(brillo, x, oy)
            cr.paint_with_alpha(min(1.0, kv) ** 1.5)
        for p in self.palabras:
            e = self.versos[p[0]]
            if t_ms >= INICIO_MS + p[0] * ESCALON_MS + VERSO_MS + PALABRA_MS:
                continue
            a = self._alfa_palabra(t_ms, p)
            if a <= 0:
                continue
            cr.save()
            cr.rectangle(e[1] + p[1] - 6, e[0] - e[7], p[2] - p[1] + 12, e[6])
            cr.clip()
            cr.set_source_surface(e[2], e[1], e[0] - e[7])
            cr.paint_with_alpha(a)
            cr.restore()

    def _granos(self, cr, X, Y, al, col, medio):
        """pinta granos de 1 px (algunos de 2 px) rasterizados con numpy en una superficie pequeña"""
        if len(X) == 0:
            return
        Xi, Yi = X.astype(np.int32), Y.astype(np.int32)
        if medio.any():
            Xi = np.concatenate([Xi, Xi[medio] + 1, Xi[medio], Xi[medio] + 1])
            Yi = np.concatenate([Yi, Yi[medio], Yi[medio] + 1, Yi[medio] + 1])
            al = np.concatenate([al, al[medio], al[medio], al[medio]])
            col = np.concatenate([col, col[medio], col[medio], col[medio]])
        ok = (Xi >= 0) & (Xi < self.W) & (Yi >= 0) & (Yi < self.H) & (al > 0.01)
        if not ok.any():
            return
        Xi, Yi, al, col = Xi[ok], Yi[ok], al[ok], col[ok]
        bx0, by0 = int(Xi.min()), int(Yi.min())
        bw, bh = int(Xi.max()) - bx0 + 1, int(Yi.max()) - by0 + 1
        st = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_A8, bw)
        acc = np.bincount((Yi - by0) * st + (Xi - bx0), al, st * bh)
        img = (np.minimum(acc, 1.0) * 255).astype(np.uint8)
        surf = cairo.ImageSurface.create_for_data(memoryview(img), cairo.FORMAT_A8, bw, bh, st)
        cr.set_source_rgb(*COLOR_GRANO)                        # un solo color arena: mucho mas barato
        cr.mask_surface(surf, bx0, by0)

    def on_draw(self, w, cr):
        r = getattr(self, "retirada", None)
        if r is None:
            return self._dibujar(w, cr)
        a = max(0.0, 1.0 - (self._ahora() - r[0]) / self.RETIRA_MS)
        cr.push_group()
        self._dibujar(w, cr)
        cr.pop_group_to_source()
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint_with_alpha(a)
        return True

    def _dibujar(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.estado == "oculta":
            return True
        t = self._ahora() - self.t0
        if self.estado == "entrando":
            general = min(1.0, t / 1200)
        elif self.estado == "saliendo":
            general = 1 - max(0.0, min(1.0, (t - SALE_MS * 0.45) / (SALE_MS * 0.55)))
        else:
            general = 1.0
        cr.set_source_surface(self.sombra, 0, 0)
        cr.paint_with_alpha(general)
        if self.estado == "visible":
            self._texto(cr, self.entra_ms)
            return True
        if self.estado == "entrando":
            self._texto(cr, t)
            ts = t / 1000
            sv = self.gts - ts                                   # s que le faltan para asentarse
            viv = (sv > -0.2) & (sv < self.in_vida)
            if viv.any():
                q = sv[viv]
                qp = np.maximum(q, 0)
                vida = self.in_vida[viv]
                X = self.gx[viv] - (self.in_vx[viv] * qp + 0.5 * self.in_ax[viv] * qp * qp)
                Y = (self.gy[viv] - self.in_vy[viv] * qp
                     + self.gamp[viv] * np.sin(self.gfase[viv] + self.gfrec[viv] * qp) * (qp / vida) - 8 * RAPIDEZ ** 2 * qp * qp)
                al = self.ga[viv] * np.where(q > 0, (1 - q / vida) ** 1.5, 1 + q / 0.2)
                self._granos(cr, X, Y, al, self.gc[viv], self.gmedio[viv])
            return True
        # saliendo: el texto (como quedo) se va soltando en granos de izquierda a derecha
        te = t / 1000
        cr.push_group()
        self._texto(cr, self.t_congelado)
        cr.pop_group_to_source()
        np.multiply(np.clip((self.TD - te) / 0.12, 0, 1), 255, out=self._tmp_mask(), casting="unsafe")
        self.ma_surf.mark_dirty()
        cr.save()
        cr.rectangle(self.RX0, self.RY0, self.RX1 - self.RX0, self.RY1 - self.RY0)
        cr.clip()
        cr.mask_surface(self.ma_surf, self.RX0, self.RY0)
        cr.restore()
        tp = te - self.gtd
        viv = (tp > 0) & (tp < self.out_vida)
        if viv.any():
            # solo granos de palabras que llegaron a verse
            tc = self.t_congelado
            vis = np.array([self._alfa_palabra(tc, p) for p in self.palabras], np.float32)[self.gpal[viv]]
            s_ = tp[viv]
            X = self.gx[viv] + self.out_vx[viv] * s_ + 0.5 * self.out_ax[viv] * s_ * s_
            Y = (self.gy[viv] + self.out_vy[viv] * s_
                 + self.gamp[viv] * np.sin(self.gfase[viv] + self.gfrec[viv] * s_) - 6 * RAPIDEZ ** 2 * s_ * s_)
            al = self.ga[viv] * vis * (1 - s_ / self.out_vida[viv]) ** 1.3
            self._granos(cr, X, Y, al, self.gc[viv], self.gmedio[viv])
        return True

    def _tmp_mask(self):
        return self.ma_buf[:, :self.RX1 - self.RX0]
