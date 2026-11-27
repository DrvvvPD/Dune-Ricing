"""Reloj 'cartel de Dune': la hora detras de la figura del fondo.

Ventana transparente (no recibe clics) sobre la franja de la hora. Cada minuto:
  - copia del fondo de pantalla (ventana de xfdesktop) en esa franja
  - recorte de la figura (pixeles oscuros dentro de su caja) -> se pinta POR ENCIMA
    de los numeros con los pixeles exactos del fondo: parece que la figura esta delante
  - numeros (dunedig) en crema/arena con grano, resplandor arenoso y destello cian
    de los ojos.
Todo se compone en una superficie una vez por minuto; el draw solo la copia."""
import datetime
import os
import cairo
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
gi.require_version("Wnck", "3.0")
from gi.repository import Gtk, Gdk, GLib, GdkX11, Wnck
from PIL import Image, ImageFilter, ImageChops
import colorsys
import ctypes
import dunedig as D

# --- colocacion (pantalla 2160x1440, fondo en modo zoom): como en los carteles
OJOS = (1078, 461)             # centro de la linea = ojos de la figura (se re-detecta)  [fondo-dune-luna]
ALTO = 106                     # alto de los numeros
ESP = 2.0                      # separacion (en altos)
CAJA_FIGURA = (985, 375, 1190, 1200)   # ajustada: fuera de ella el cielo tambien es oscuro
UMBRAL_FIGURA = 60             # mas oscuro que esto = figura (fondo etalonado)
MARGEN_Y = 80
# zonas activas: los DOS ojos de la figura (pixeles cian: x 1060-1067 y 1089-1097, y 459-462)
# doble clic en cualquiera -> self.al_doble_clic() (widgets.py lo conecta a la cita)
OJOS_ACTIVOS = ((1053, 449, 21, 25), (1082, 449, 22, 25))   # x, y, ancho, alto en pantalla


def registro(msg):
    try:
        with open(os.path.expanduser("~/.cache/poster.log"), "a") as f:
            f.write(datetime.datetime.now().strftime("%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def hx(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def a8(img):
    w, h = img.size
    st = cairo.ImageSurface.format_stride_for_width(cairo.FORMAT_A8, w)
    raw = img.tobytes()
    if st != w:
        raw = b"".join(raw[y * w:(y + 1) * w] + b"\0" * (st - w) for y in range(h))
    buf = bytearray(raw)
    return cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_A8, w, h, st), buf


def a_pil_l(surf):
    surf.flush()
    return Image.frombuffer("L", (surf.get_width(), surf.get_height()), bytes(surf.get_data()),
                            "raw", "L", surf.get_stride(), 1).copy()


class RelojPoster(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        D.P["ESP"] = ESP
        self.cx, self.ey = OJOS
        self.ancho_txt = D.ancho("00:00", ALTO)
        self.mw = int(self.ancho_txt / 2 + 72)
        self.x0, self.y0 = self.cx - self.mw, self.ey - ALTO // 2 - MARGEN_Y
        self.W, self.H = 2 * self.mw, ALTO + 2 * MARGEN_Y
        self.set_wmclass("deskposter", "Deskposter")
        self.set_title("Escritorio")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY)
        self.set_accept_focus(False)
        self.set_keep_below(True)
        self.stick()
        vis = self.get_screen().get_rgba_visual()
        if vis:
            self.set_visual(vis)
        self.set_app_paintable(True)
        self.set_default_size(self.W, self.H)
        self.set_size_request(self.W, self.H)
        self.move(self.x0, self.y0)
        self.connect("draw", self.on_draw)
        self.connect("realize", self._zona_activa)      # los clics pasan salvo en el ojo
        # xfwm4 mete la ventana en un MARCO del mismo tamano que no copia la forma de entrada:
        # ese marco se tragaba los clics (sin menu del escritorio en toda la franja). Copiarsela.
        self.connect("map-event", lambda *_: GLib.timeout_add(300, self._marco_sin_clics) and False)
        self.connect("configure-event", lambda *_: GLib.timeout_add(300, self._marco_sin_clics) and False)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._clic)
        self.al_doble_clic = None
        self.capa = None
        self.grano = Image.effect_noise((self.W, self.H), 60).point(lambda v: 228 + v * 27 // 255)
        self.show_all()
        GLib.idle_add(self.componer)
        self.cada_minuto()

    def _zona_activa(self, w):
        w.input_shape_combine_region(cairo.Region([cairo.RectangleInt(x - self.x0, y - self.y0, an, al)
                                                   for x, y, an, al in OJOS_ACTIVOS]))

    def _marco_sin_clics(self):
        """Pone en el marco de xfwm4 la misma zona de clic que la ventana (solo los ojos)."""
        try:
            gw = self.get_window()
            if gw is None:
                return False
            X = ctypes.cdll.LoadLibrary("libX11.so.6")
            Xe = ctypes.cdll.LoadLibrary("libXext.so.6")
            vp, ul = ctypes.c_void_p, ctypes.c_ulong
            X.XQueryTree.argtypes = [vp, ul, ctypes.POINTER(ul), ctypes.POINTER(ul),
                                     ctypes.POINTER(ctypes.POINTER(ul)), ctypes.POINTER(ctypes.c_uint)]
            X.XFree.argtypes = [vp]
            X.XFlush.argtypes = [vp]
            X.XTranslateCoordinates.argtypes = [vp, ul, ul, ctypes.c_int, ctypes.c_int,
                                                ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
                                                ctypes.POINTER(ul)]
            Xe.XShapeCombineShape.argtypes = [vp, ul, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                              ul, ctypes.c_int, ctypes.c_int]
            X.XOpenDisplay.restype = vp
            if getattr(self, "_dpy", None) is None:
                self._dpy = vp(X.XOpenDisplay(None))     # conexion propia, solo para esto
            dpy = self._dpy
            xid = gw.get_xid()
            raiz, padre, hijos, n = ul(), ul(), ctypes.POINTER(ul)(), ctypes.c_uint()
            if not X.XQueryTree(dpy, xid, ctypes.byref(raiz), ctypes.byref(padre), ctypes.byref(hijos), ctypes.byref(n)):
                return False
            if hijos:
                X.XFree(ctypes.cast(hijos, vp))
            if padre.value in (0, raiz.value):
                return False                             # sin marco: nada que hacer
            dx, dy, _h = ctypes.c_int(), ctypes.c_int(), ul()
            X.XTranslateCoordinates(dpy, xid, padre.value, 0, 0, ctypes.byref(dx), ctypes.byref(dy), ctypes.byref(_h))
            Xe.XShapeCombineShape(dpy, padre.value, 2, dx.value, dy.value, xid, 2, 0)   # ShapeInput, ShapeSet
            X.XFlush(dpy)
        except Exception as e:
            print("poster: marco", e, flush=True)
        return False

    def _clic(self, w, ev):
        if ev.type == Gdk.EventType.DOUBLE_BUTTON_PRESS and ev.button == 1 and self.al_doble_clic:
            self.al_doble_clic()
        return True

    def cada_minuto(self):
        GLib.timeout_add(int((60 - datetime.datetime.now().timestamp() % 60) * 1000) + 30, self._tick)

    def _tick(self):
        self.componer()
        self.cada_minuto()
        return False

    # --- el fondo, tal cual se ve (ventana de xfdesktop)
    def fondo(self):
        sc = Wnck.Screen.get_default()
        sc.force_update()
        xids = [w.get_xid() for w in sc.get_windows()
                if w.get_window_type() == Wnck.WindowType.DESKTOP
                or (w.get_class_group_name() or "").lower() == "xfdesktop"]
        diag = []
        for xid in dict.fromkeys(xids):
            try:
                dw = GdkX11.X11Window.foreign_new_for_display(Gdk.Display.get_default(), xid)
            except Exception as e:
                diag.append("%x:exc %s" % (xid, e))
                continue
            if dw is None:
                diag.append("%x:None" % xid)
                continue
            s = cairo.ImageSurface(cairo.FORMAT_RGB24, self.W, self.H)
            cr = cairo.Context(s)
            Gdk.cairo_set_source_window(cr, dw, -self.x0, -self.y0)
            cr.paint()
            s.flush()
            if self.pintado(s):
                return s
            diag.append("%x:%dx%d oscuro %.2f" % (xid, dw.get_width(), dw.get_height(), self._claro))
        self._diag = " | ".join(diag) or "sin ventanas (%d en Wnck)" % len(sc.get_windows())
        return None

    def pintado(self, s):
        """Al arrancar la sesion xfdesktop aun no ha pintado el fondo: la copia sale negra.
        Con una copia asi toda la caja de la figura pasaria por figura = cuadrado negro."""
        img = Image.frombuffer("RGBA", (self.W, self.H), bytes(s.get_data()), "raw", "BGRA",
                               s.get_stride(), 1).convert("L")
        self._claro = img.point(lambda v: 255 if v > 40 else 0).histogram()[255] / (self.W * self.H)
        return self._claro > 0.2

    def reintentar(self):
        """Fondo aun no listo: no pintar nada de la figura y probar otra vez en 2 s."""
        if not getattr(self, "_reintento", None):
            def otra():
                self._reintento = None
                self.componer()
                return False
            self._reintento = GLib.timeout_add_seconds(2, otra)

    def ojos(self, img):
        """Re-detecta los ojos (pixeles cian) cerca del centro; si no, los de siempre."""
        pts = []
        ox, oy = self.cx - self.x0, self.ey - self.y0
        for y in range(max(0, oy - 40), min(self.H, oy + 40)):
            for x in range(max(0, ox - 60), min(self.W, ox + 60), 1):
                r, g, b = img.getpixel((x, y))[:3]
                h, s_, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
                if 0.45 < h < 0.56 and min(g, b) > 105:
                    pts.append((x, y))
        if len(pts) < 6:
            return None
        xs = sorted(p[0] for p in pts)
        ym = sum(p[1] for p in pts) / len(pts)
        return xs[0], xs[-1], ym

    def componer(self):
        fs = self.fondo()
        if fs is None:
            self._fallos = getattr(self, "_fallos", 0) + 1
            registro("fondo no listo, reintento %d: %s" % (self._fallos, getattr(self, "_diag", "?")))
            if self._fallos >= 10 and self.capa is None:
                # Al iniciar sesion a veces el proceso se queda sin ver nunca el fondo (relanzarlo
                # lo arregla siempre): tras ~20 s sin una sola hora pintada, reiniciarse a si mismo.
                import sys
                registro("autoreinicio de widgets.py")
                sys.stdout.flush()
                os.execv(sys.executable, [sys.executable] + sys.argv)
            self.reintentar()                            # la capa que haya ya es de un fondo bueno
            return False
        self._fallos = 0
        W, H = self.W, self.H
        rgb = Image.frombuffer("RGBA", (W, H), bytes(fs.get_data()), "raw", "BGRA",
                               fs.get_stride(), 1).convert("RGB")
        # figura: solo dentro de su caja
        cx0, cy0, cx1, cy1 = CAJA_FIGURA
        bx0, by0 = max(0, cx0 - self.x0), max(0, cy0 - self.y0)
        bx1, by1 = min(W, cx1 - self.x0), min(H, cy1 - self.y0)
        fig = Image.new("L", (W, H), 0)
        if bx1 > bx0 and by1 > by0:
            reg = rgb.convert("L").crop((bx0, by0, bx1, by1)).point(lambda v: 255 if v < UMBRAL_FIGURA else 0)
            reg = reg.filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
            fig.paste(reg, (bx0, by0))
            fig = fig.filter(ImageFilter.GaussianBlur(1.2))
        # numeros
        hora = datetime.datetime.now().strftime("%H:%M")
        anc = D.ancho(hora, ALTO)
        tx, ty = self.cx - self.x0 - anc / 2, self.ey - self.y0 - ALTO / 2
        m = cairo.ImageSurface(cairo.FORMAT_A8, W, H)
        D.dibujar(cairo.Context(m), hora, tx, ty, ALTO)
        mk = a_pil_l(m)
        b1 = mk.filter(ImageFilter.GaussianBlur(4))
        b2 = mk.filter(ImageFilter.GaussianBlur(26)).point(lambda v: min(255, v * 3))
        capa = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        cr = cairo.Context(capa)
        keep = []
        def mascara(img, color, alpha):
            s, buf = a8(img)
            keep.append(buf)
            cr.set_source_rgba(*color, alpha)
            cr.mask_surface(s, 0, 0)
        mascara(b2, hx("#f3cfa2"), 0.50)                 # resplandor arena (lejos)
        mascara(b1, hx("#fbe6c6"), 0.55)                 # brillo pegado al trazo
        gr = cairo.LinearGradient(0, ty, 0, ty + ALTO)   # blanco calido -> crema -> arena
        gr.add_color_stop_rgb(0, *hx("#fefaf0"))
        gr.add_color_stop_rgb(0.40, *hx("#fcf2d9"))
        gr.add_color_stop_rgb(0.80, *hx("#f9e2bd"))
        gr.add_color_stop_rgb(1, *hx("#f1d0a6"))
        s, buf = a8(ImageChops.multiply(mk, self.grano))
        keep.append(buf)
        cr.set_source(gr)
        cr.mask_surface(s, 0, 0)
        # la figura por delante: los pixeles exactos del fondo donde esta ella
        s, buf = a8(fig)
        keep.append(buf)
        cr.set_source_surface(fs, 0, 0)
        cr.mask_surface(s, 0, 0)
        # destello anamorfico desde los ojos, a lo largo de la linea
        oj = self.ojos(rgb)
        ex = (oj[0] + oj[1]) / 2 if oj else self.cx - self.x0
        ey = oj[2] if oj else self.ey - self.y0
        for wid, hh, a in ((anc * 0.62, 1.0, 0.42), (anc * 0.28, 2.2, 0.22)):
            wid = min(wid, W / 2 - 2)
            lg = cairo.LinearGradient(ex - wid, 0, ex + wid, 0)
            lg.add_color_stop_rgba(0, 0.29, 0.66, 1, 0)
            lg.add_color_stop_rgba(0.5, 0.75, 1, 0.98, a)
            lg.add_color_stop_rgba(1, 0.29, 0.66, 1, 0)
            cr.save()
            cr.translate(ex, ey)
            cr.scale(1, hh / wid)
            cr.translate(-ex, 0)
            cr.set_source(lg)
            cr.arc(ex, 0, wid, 0, 6.2832)
            cr.fill()
            cr.restore()
        if oj:
            for x in (oj[0] + 3, oj[1] - 3):                # brillo pequeño en cada ojo
                rg = cairo.RadialGradient(x, ey, 0, x, ey, 11)
                rg.add_color_stop_rgba(0, 0.6, 1, 0.97, 0.45)
                rg.add_color_stop_rgba(1, 0.29, 0.66, 1, 0)
                cr.set_source(rg)
                cr.arc(x, ey, 11, 0, 6.2832)
                cr.fill()
        capa.flush()
        if self.capa is None:
            registro("primera hora pintada " + hora)
        self.capa = capa
        self.queue_draw()
        return False

    def on_draw(self, w, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        if self.capa is not None:
            cr.set_source_surface(self.capa, 0, 0)
        else:
            cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        return True
