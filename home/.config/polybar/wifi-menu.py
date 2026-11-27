#!/usr/bin/env python3
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *

single_instance("wifi-menu")
m = DropMenu("wifi-menu", 370)
ENVC = dict(os.environ, LC_ALL="C")
DN = subprocess.DEVNULL

def nm(*a):
    try:
        return subprocess.run(["nmcli", *a], capture_output=True, text=True, env=ENVC, timeout=8).stdout
    except Exception:
        return ""

def notify(msg):
    try:
        subprocess.run(["notify-send", "Wi-Fi", msg], timeout=5)
    except Exception:
        pass

def wifi_on():
    return nm("radio", "wifi").strip() == "enabled"

def wifi_dev():
    for line in nm("-t", "-f", "DEVICE,TYPE", "device").splitlines():
        d, _, t = line.partition(":")
        if t == "wifi":
            return d
    return None

def scan():
    best = {}
    for line in nm("-t", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "dev", "wifi", "list", "--rescan", "no").splitlines():
        p = re.split(r"(?<!\\):", line, maxsplit=3)
        if len(p) < 4:
            continue
        use, sig, sec, ssid = p
        ssid = ssid.replace("\\:", ":").replace("\\\\", "\\")
        if not ssid:
            continue
        try:
            sig = int(sig)
        except ValueError:
            sig = 0
        n = {"use": use == "*", "sig": sig, "sec": sec not in ("", "--"), "ssid": ssid}
        o = best.get(ssid)
        if o is None or n["use"] or (not o["use"] and sig > o["sig"]):
            best[ssid] = n
    return sorted(best.values(), key=lambda n: (not n["use"], -n["sig"]))[:8]

# ---------- acciones ----------
def do_up(ssid):
    r = subprocess.run(["nmcli", "connection", "up", "id", ssid], capture_output=True, env=ENVC)
    notify(f"Conectado a {ssid}" if r.returncode == 0 else f"No se pudo conectar a {ssid}")

def do_connect(ssid, pw=None):
    cmd = ["nmcli", "dev", "wifi", "connect", ssid] + (["password", pw] if pw else [])
    r = subprocess.run(cmd, capture_output=True, env=ENVC)
    notify(f"Conectado a {ssid}" if r.returncode == 0 else f"No se pudo conectar a {ssid}")

def do_disconnect():
    d = wifi_dev()
    if d:
        subprocess.run(["nmcli", "device", "disconnect", d], capture_output=True, env=ENVC)
    notify("Wi-Fi desconectado")

def click_net(n, known):
    if n["use"]:
        m.finish_with(do_disconnect)
    elif n["ssid"] in known:
        m.finish_with(lambda: do_up(n["ssid"]))
    elif n["sec"]:
        ask_pass(n["ssid"])
    else:
        m.finish_with(lambda: do_connect(n["ssid"]))

def on_toggle(on):
    def work():
        nm("radio", "wifi", "on" if on else "off")
        def after():
            GLib.timeout_add(600, refresh_list)
            if on:
                subprocess.Popen(["nmcli", "dev", "wifi", "rescan"], stdout=DN, stderr=DN)
                GLib.timeout_add(3500, refresh_list)
            return False
        GLib.idle_add(after)
    threading.Thread(target=work, daemon=True).start()

# ---------- interfaz ----------
import dunemenu as DM
import datos
CACHE = datos.CACHE
cached = CACHE.get("wifi")
m.body.pack_start(DM.cabecera("WI-FI", DM.Interruptor(cached[0] if cached else wifi_on(), on_toggle)), False, False, 0)

stack = Gtk.Stack()
stack.set_homogeneous(False)
lst = vbox(2)
stack.add_named(lst, "list")

pbox = vbox(10)
PW = {"ssid": ""}
plabel = DM.Dibujo(26, lambda cr, w, h, d: DM.texto(cr, PW["ssid"], 2, h / 2, 14, 600, DM.CREMA, ancho=w - 4))
entry = Gtk.Entry()
entry.set_visibility(False)
entry.set_placeholder_text("Contraseña")
pbox.pack_start(DM.Dibujo(16, lambda cr, w, h, d: DM.rotulo(cr, "CONTRASEÑA DE", 2, h / 2, 9.5, espacio=2.2)), False, False, 0)
pbox.pack_start(plabel, False, False, 0)
pbox.pack_start(entry, False, False, 0)
pbox.pack_start(DM.Dibujo(18, lambda cr, w, h, d: DM.rotulo(cr, "ENTER CONECTA · ESC VUELVE", 2, h / 2, 9.5, alpha=.8, espacio=1.8)), False, False, 0)
stack.add_named(pbox, "pass")
m.body.pack_start(stack, False, False, 0)

pending = {"ssid": None}

def ask_pass(ssid):
    pending["ssid"] = ssid
    PW["ssid"] = ssid
    plabel.queue_draw()
    entry.set_text("")
    stack.set_visible_child_name("pass")
    entry.grab_focus()
    m.resize(m.width, 1)

def on_pw(_e):
    pw, ssid = entry.get_text(), pending["ssid"]
    if pw and ssid:
        m.finish_with(lambda: do_connect(ssid, pw))

entry.connect("activate", on_pw)

def on_esc():
    if stack.get_visible_child_name() == "pass":
        stack.set_visible_child_name("list")
        m.resize(m.width, 1)
        return True
    return False

m.esc_hook = on_esc

def net_row(n):
    """Una linea por red: nombre, candado y barras de señal."""
    def f(cr, w, h, d):
        a, p = d.a(), d.p()
        DM.seleccion(cr, w, h, a, p)
        DM.texto(cr, n["ssid"], DM.PAD + 6 + 2 * a, h / 2, 13, 500, DM.mezcla(DM.ARENA, DM.CREMA, a), ancho=w - 80)
        if n["sec"]:
            DM.icono(cr, DM.IC["lock"], w - DM.PAD - 36, h / 2, 11, DM.ARENA_SEC, alpha=.7)
        DM.barras(cr, w - DM.PAD - 18, h / 2, n["sig"])
    return DM.Dibujo(34, f)

def heroe(cur):
    """La red conectada en grande: señal en numero Dune + nombre. Clic = desconectar."""
    def f(cr, w, h, d):
        a = d.a()
        DM.seleccion(cr, w, h, a, d.p())
        x = DM.PAD
        ws = DM.numero(cr, str(cur["sig"]), x, 6, 40)
        DM.rotulo(cr, "% DE SEÑAL", x + ws + 9, 38)
        if a > 0.01:
            DM.rotulo(cr, "DESCONECTAR", w - DM.PAD, 38, color=DM.NAR2, align="r", alpha=a)
        DM.texto(cr, cur["ssid"].upper(), x, 63, 11.5, 700, DM.CREMA, espacio=1.8, ancho=w - 2 * x)
    return DM.Dibujo(76, f)

def aviso(text):
    return DM.Dibujo(44, lambda cr, w, h, d: DM.rotulo(cr, text, w / 2, h / 2, 10.5, align="c", espacio=2))

def titulo_lista(text):
    return DM.Dibujo(22, lambda cr, w, h, d: DM.rotulo(cr, text, DM.PAD, h / 2 + 2, 9.5, espacio=2.2))

def fetch():
    on = wifi_on()
    if not on:
        return on, [], set()
    return on, scan(), set(nm("-t", "-f", "NAME", "connection", "show").splitlines())

def clave(on, nets):
    """Lo que se ve en la lista (la señal exacta solo cambia el numero grande)."""
    return on, tuple((n["ssid"], n["use"], n["sec"], 0 if n["sig"] <= 0 else 1 + (n["sig"] >= 25)
                      + (n["sig"] >= 50) + (n["sig"] >= 75)) for n in nets)

VISTO = {"clave": None, "cur": None}

def render(on, nets, known):
    if m.closing:
        return False
    k = clave(on, nets)
    cur = next((n for n in nets if n["use"]), None)
    if k == VISTO["clave"]:               # nada visible ha cambiado: no se reconstruye (ni parpadea)
        if cur and VISTO["cur"] is not None and VISTO["cur"]["sig"] != cur["sig"]:
            VISTO["cur"]["sig"] = cur["sig"]
            VISTO["heroe"].queue_draw()
        return False
    VISTO["clave"], VISTO["cur"] = k, None
    antes = m.sel
    for c in lst.get_children():
        lst.remove(c)
    m.items.clear()
    m.sel = -1
    if not on:
        lst.pack_start(aviso("WI-FI APAGADO"), False, False, 0)
    else:
        if cur:
            cur = dict(cur)
            VISTO["cur"], VISTO["heroe"] = cur, heroe(cur)
            lst.pack_start(m.item(VISTO["heroe"], lambda n=cur: click_net(n, known)), False, False, 0)
        else:
            lst.pack_start(aviso("SIN CONEXIÓN"), False, False, 0)
        lst.pack_start(DM.separador(), False, False, 0)
        otras = [n for n in nets if not n["use"]]
        if not nets:
            lst.pack_start(aviso("BUSCANDO REDES…"), False, False, 0)
        elif otras:
            lst.pack_start(titulo_lista("OTRAS REDES"), False, False, 0)
        for n in otras:
            lst.pack_start(m.item(net_row(n), lambda n=n: click_net(n, known)), False, False, 0)
    lst.show_all()
    if 0 <= antes < len(m.items):
        m.set_sel(antes)                  # el resaltado sigue donde estaba
    m.resize(m.width, 1)
    return False

def refresh_list(*_):
    """nmcli en segundo plano; la interfaz se actualiza al terminar."""
    if m.closing:
        return False
    datos.refrescar(datos.wifi, lambda r: render(*r))
    return False

subprocess.Popen(["nmcli", "dev", "wifi", "rescan"], stdout=DN, stderr=DN)
if cached:
    render(*cached)          # lista anterior al instante...
    refresh_list()           # ...y la actual en cuanto nmcli responda
else:
    render(*datos.wifi())    # solo si menud no pudo precargar: esperar a nmcli para no dar un salto
GLib.timeout_add(2500, refresh_list)
m.go()
