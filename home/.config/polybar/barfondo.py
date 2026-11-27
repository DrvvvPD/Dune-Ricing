#!/usr/bin/env python3
"""Fondo adaptativo de la barra.

Ventana tipo dock del mismo tamano que polybar, colocada DEBAJO de ella.
Cada pocos ms mira la fila de pixeles justo bajo la barra, toma el color
dominante y se tine de ese color (oscurecido lo justo para que el texto
blanco de la barra siga leyendose). Polybar va con fondo transparente
encima, asi que la barra entera toma ese tono.

Deshacer: ver barfondo-off en launch.sh (bg de polybar vuelve a #73000000)."""
import os, signal, sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib

H = 28            # alto de la barra (polybar height)
ALPHA = 0.75      # negro translucido fijo (FIJO=True); 1.0 = opaca
FIJO = True       # True: barra negra fija, sin muestrear lo de debajo (False = adaptativa)
# Color real de lo de debajo. Iconos blancos (tema oscuro) o negros (tema claro):
TO_LIGHT = 0.62   # pasa a iconos negros si la luminancia supera esto
TO_DARK = 0.52    # vuelve a iconos blancos por debajo de esto (histeresis: sin parpadeos)
CAP_DARK = 0.45   # con iconos blancos, los tonos medios se oscurecen hasta aqui
STABLE = 2        # lecturas seguidas iguales antes de cambiar de tema (~0.7 s)
DARK = (0.0, 0.0, 0.0)
POLL_MS = 350
ANIM_MS = 120     # cambio de color del fondo
THEME_MS = 150    # cambio de tema: fondo e iconos se funden a la vez
PIDF = "/tmp/barfondo.pid"
DIR = "@HOME@/.config/polybar"
TINTE = b"/bin/bash\0@HOME@/.config/polybar/tinte.sh\0"
# Pastilla bajo el icono cuyo menu esta abierto (menulib escribe /tmp/barra-pastilla y manda SIGUSR2)
PASTILLA = "/tmp/barra-pastilla"
PILL_H = 24       # alto (la barra mide 28; la pila mide 18)
PILL_PAD = 8      # aire a cada lado de la tinta del icono
PILL_GAP = 9      # tinta separada por menos de esto = mismo grupo (letras de la fecha); los iconos van a >=14 px
PILL_MS = 120
PILL_OSC = (1, 1, 1, 0.13)    # iconos blancos
PILL_CLA = (0, 0, 0, 0.09)    # iconos negros


def lum(c):
    r, g, b = c
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def tame(c, modo):
    """Con iconos blancos, oscurece solo los tonos medios-claros; en claro, color real."""
    L = lum(c)
    if modo == "oscuro" and L > CAP_DARK:
        k = CAP_DARK / L
        c = tuple(x * k for x in c)
    return c


def poner_tema(mezcla):
    """Cambia el color de los iconos sin reiniciar polybar: escribe la mezcla
    (0 = iconos blancos .. 100 = iconos negros) y manda SIGUSR1 a cada script
    de la barra (tinte.sh), que se repinta al momento con ese color."""
    val = {0: "oscuro", 100: "claro"}.get(mezcla, str(mezcla))
    with open("/tmp/barra-tema", "w") as f:
        f.write(val + "\n")
    for pid in filtros():
        try:
            os.kill(pid, signal.SIGUSR1)
        except OSError:
            pass


def filtros():
    """PIDs de los tinte.sh vivos (se buscan en /proc: no hay archivos de pid
    que puedan quedarse viejos)."""
    out = []
    for d in os.listdir("/proc"):
        if d.isdigit():
            try:
                if open(f"/proc/{d}/cmdline", "rb").read().startswith(TINTE):
                    out.append(int(d))
            except OSError:
                pass
    return out


class Fondo(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL)
        self.set_wmclass("barfondo", "Barfondo")
        self.set_title("barfondo")
        self.set_type_hint(Gdk.WindowTypeHint.DOCK)
        self.set_decorated(False)
        self.set_skip_taskbar_hint(True)
        self.set_skip_pager_hint(True)
        self.set_accept_focus(False)
        self.stick()
        scr = self.get_screen()
        self.set_visual(scr.get_rgba_visual())
        self.set_app_paintable(True)
        self.W = scr.get_width()
        self.set_default_size(self.W, H)
        self.move(0, 0)
        self.cur = DARK
        self.src = DARK
        self.dst = DARK
        self.t0 = 0
        self.connect("draw", self.on_draw)
        self.connect("realize", self.on_realize)
        self.root = Gdk.get_default_root_window()
        self.modo = "oscuro"          # launch.sh arranca con /tmp/barra-tema = oscuro
        self.mix = 0                  # 0 iconos blancos .. 100 negros
        self.anim = None
        self.dur = ANIM_MS
        self.pend, self.npend = None, 0
        self.pill, self.pa, self.pa_src, self.pa_dst = None, 0.0, 0.0, 0.0
        self.pa_t0, self.pa_anim = 0, None
        if not FIJO:
            GLib.timeout_add(POLL_MS, self.poll)

    def on_realize(self, w):
        # sin zona de clic: todo pasa a polybar / lo de debajo
        import cairo
        self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    def on_draw(self, w, cr):
        import cairo
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(*self.cur, ALPHA)
        cr.paint()
        if self.pill and self.pa > 0:
            import math
            x0, x1 = self.pill
            r = PILL_H / 2
            y = (H - PILL_H) / 2
            cr.set_operator(cairo.OPERATOR_OVER)
            c = PILL_CLA if self.mix >= 50 else PILL_OSC
            cr.set_source_rgba(c[0], c[1], c[2], c[3] * self.pa)
            cr.new_sub_path()
            cr.arc(x1 - r, y + r, r, -math.pi / 2, math.pi / 2)
            cr.arc(x0 + r, y + r, r, math.pi / 2, 3 * math.pi / 2)
            cr.close_path()
            cr.fill()
        return True

    # ---- pastilla de menu abierto ----
    def on_pastilla(self):
        try:
            txt = open(PASTILLA).read().split()
        except OSError:
            txt = []
        if len(txt) >= 2:
            box = self.buscar_icono(int(float(txt[1])))
            if box:
                self.pill = box
                self.pill_anim(1.0)
        else:
            self.pill_anim(0.0)
        return True

    def buscar_icono(self, x):
        """Caja horizontal de la tinta (icono/texto) mas cercana a x en la barra."""
        R = 130
        a = max(0, x - R)
        w = min(self.W, x + R) - a
        pb = Gdk.pixbuf_get_from_window(self.root, a, 4, w, H - 8)
        if pb is None:
            return None
        data, n, st = pb.get_pixels(), pb.get_n_channels(), pb.get_rowstride()
        bg = [v * 255 for v in self.cur]
        tinta = []
        for cx in range(w):
            hit = False
            for y in range(pb.get_height()):
                i = y * st + cx * n
                if max(abs(data[i] - bg[0]), abs(data[i + 1] - bg[1]), abs(data[i + 2] - bg[2])) > 45:
                    hit = True
                    break
            tinta.append(hit)
        cols = [i for i, t in enumerate(tinta) if t]
        if not cols:
            return None
        grupos, ini, prev = [], cols[0], cols[0]
        for c in cols[1:]:
            if c - prev > PILL_GAP:
                grupos.append((ini, prev))
                ini = c
            prev = c
        grupos.append((ini, prev))
        px = x - a
        g = min(grupos, key=lambda g: 0 if g[0] <= px <= g[1] else min(abs(px - g[0]), abs(px - g[1])))
        x0, x1 = a + g[0] - PILL_PAD, a + g[1] + 1 + PILL_PAD
        if x1 - x0 < PILL_H + 6:                 # iconos estrechos (bluetooth): ancho minimo
            m = (x0 + x1) / 2
            x0, x1 = m - (PILL_H + 6) / 2, m + (PILL_H + 6) / 2
        return (x0, x1)

    def pill_anim(self, dst):
        self.pa_src, self.pa_dst = self.pa, dst
        self.pa_t0 = GLib.get_monotonic_time()
        if self.pa_anim is None:
            self.pa_anim = GLib.timeout_add(16, self.pill_step)

    def pill_step(self):
        t = min(1.0, (GLib.get_monotonic_time() - self.pa_t0) / 1000 / PILL_MS)
        e = t * t * (3 - 2 * t)
        self.pa = self.pa_src + (self.pa_dst - self.pa_src) * e
        self.queue_draw()
        if t >= 1.0:
            self.pa_anim = None
            return False
        return True

    # ---- muestreo ----
    def sample(self):
        pb = Gdk.pixbuf_get_from_window(self.root, 0, H, self.W, 2)
        if pb is None:
            return None
        data = pb.get_pixels()
        n = pb.get_n_channels()
        stride = pb.get_rowstride()
        buckets = {}
        for y in range(2):
            row = y * stride
            for x in range(0, self.W, 4):
                i = row + x * n
                r, g, b = data[i], data[i + 1], data[i + 2]
                key = (r >> 4, g >> 4, b >> 4)
                e = buckets.get(key)
                if e is None:
                    buckets[key] = [1, r, g, b]
                else:
                    e[0] += 1; e[1] += r; e[2] += g; e[3] += b
        cnt, r, g, b = max(buckets.values(), key=lambda e: e[0])
        return (r / cnt / 255, g / cnt / 255, b / cnt / 255)

    def poll(self):
        c = self.sample()
        if c is None:
            return True
        L = lum(c)
        quiere = self.modo
        if self.modo == "oscuro" and L >= TO_LIGHT:
            quiere = "claro"
        elif self.modo == "claro" and L <= TO_DARK:
            quiere = "oscuro"
        if quiere != self.modo:
            self.npend = self.npend + 1 if self.pend == quiere else 1
            self.pend = quiere
            if self.npend >= STABLE:
                self.modo, self.pend, self.npend = quiere, None, 0
                self.animar(tame(c, quiere), 100 if quiere == "claro" else 0, THEME_MS)
            return True                  # (si no, esperar a que se confirme)
        self.pend, self.npend = None, 0
        c = tame(c, self.modo)
        if self.anim is None and max(abs(a - b) for a, b in zip(c, self.dst)) > 0.01:
            self.animar(c, self.mix, ANIM_MS)
        return True

    def animar(self, color, mezcla, dur):
        """Funde fondo (color) e iconos (mezcla 0..100) desde lo actual."""
        self.src, self.dst = self.cur, color
        self.mix_src, self.mix_dst = self.mix, mezcla
        self.dur = dur
        self.t0 = GLib.get_monotonic_time()
        if self.anim is None:
            self.anim = GLib.timeout_add(16, self.step)

    def step(self):
        t = min(1.0, (GLib.get_monotonic_time() - self.t0) / 1000 / self.dur)
        e = t * t * (3 - 2 * t)
        self.cur = tuple(a + (b - a) * e for a, b in zip(self.src, self.dst))
        self.queue_draw()
        m = int(round((self.mix_src + (self.mix_dst - self.mix_src) * e) / 10) * 10)   # pasos de 10
        if m != self.mix:
            self.mix = m
            poner_tema(m)
        if t >= 1.0:
            self.anim = None
            if self.mix_src != self.mix_dst:     # aviso final de seguridad: que nadie
                GLib.timeout_add(80, lambda: poner_tema(self.mix) or False)  # quede a medias
            return False
        return True


def main():
    with open(PIDF, "w") as f:
        f.write(str(os.getpid()))
    w = Fondo()
    w.show_all()
    w.move(0, 0)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGTERM, lambda: Gtk.main_quit() or False)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGUSR2, w.on_pastilla)
    Gtk.main()


if __name__ == "__main__":
    main()
