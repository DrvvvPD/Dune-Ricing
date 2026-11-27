#!/usr/bin/env python3
import os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from menulib import *

single_instance("bt-menu")
m = DropMenu("bt-menu", 370)
ENVC = dict(os.environ, LC_ALL="C")

def btc(*a, t=6):
    try:
        return subprocess.run(["bluetoothctl", *a], capture_output=True, text=True, env=ENVC, timeout=t).stdout
    except Exception:
        return ""

def notify(msg):
    try:
        subprocess.run(["notify-send", "Bluetooth", msg], timeout=5)
    except Exception:
        pass

def bt_on():
    return "Powered: yes" in btc("show")

def parse(out):
    return re.findall(r"^Device ((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}) (.+)$", out, flags=re.M)

GL = {"audio-headset": "\uf025", "audio-headphones": "\uf025", "input-keyboard": "\uf11c",
      "phone": "\uf10b", "input-gaming": "\uf11b", "audio-card": "\uf028"}

def devices():
    devs = parse(btc("devices", "Paired")) or parse(btc("paired-devices"))
    out = []
    for mac, name in devs:
        info = btc("info", mac, t=3)
        bat = re.search(r"Battery Percentage: 0x[0-9a-fA-F]+ \((\d+)\)", info)
        ic = re.search(r"Icon: (\S+)", info)
        out.append({"mac": mac, "name": name, "conn": "Connected: yes" in info,
                    "bat": bat.group(1) if bat else None,
                    "glyph": GL.get(ic.group(1) if ic else "", "\uf294")})
    return sorted(out, key=lambda d: (not d["conn"], d["name"].lower()))

# ---------- acciones ----------
def do_connect(d):
    out = btc("connect", d["mac"], t=15)
    notify(f"Conectado a {d['name']}" if "successful" in out else f"No se pudo conectar a {d['name']}")

def do_disconnect(d):
    btc("disconnect", d["mac"], t=10)
    notify(f"Desconectado de {d['name']}")

def open_blueman():
    try:
        subprocess.Popen(["blueman-manager"])
    except FileNotFoundError:
        notify("Instala blueman: sudo apt install blueman")

def click_dev(d):
    m.finish_with(lambda: do_disconnect(d) if d["conn"] else do_connect(d))

def on_toggle(on):
    def work():
        if on:
            subprocess.run(["rfkill", "unblock", "bluetooth"])
            btc("power", "on")
        else:
            btc("power", "off")
        GLib.idle_add(lambda: GLib.timeout_add(800, refresh_list) and False)
    threading.Thread(target=work, daemon=True).start()

# ---------- interfaz ----------
import dunemenu as DM
import datos
cached = datos.CACHE.get("bt")
m.body.pack_start(DM.cabecera("BLUETOOTH", DM.Interruptor(cached[0] if cached else bt_on(), on_toggle)), False, False, 0)
lst = vbox(2)
m.body.pack_start(lst, False, False, 0)

def heroe(n):
    """Cuantos dispositivos hay conectados, en numero Dune."""
    def f(cr, w, h, d):
        ws = DM.numero(cr, str(n), DM.PAD, 6, 40)
        DM.rotulo(cr, "DISPOSITIVO CONECTADO" if n == 1 else "DISPOSITIVOS CONECTADOS", DM.PAD + ws + 12, 38)
    return DM.Dibujo(54, f)

def dev_row(d):
    def f(cr, w, h, dw):
        a = dw.a()
        DM.seleccion(cr, w, h, a, dw.p())
        if d["conn"]:
            est, col = "CONECTADO" + (f" · {d['bat']} %" if d["bat"] else ""), DM.NAR2
        else:
            est, col = ("CONECTAR" if a > .5 else "EMPAREJADO"), DM.mezcla(DM.ARENA_SEC, DM.NAR2, a)
        we = DM.rotulo(cr, est, w - DM.PAD, h / 2, 9.5, col, align="r", espacio=1.6)
        DM.texto(cr, d["name"], DM.PAD + 6 + 2 * a, h / 2, 13, 500 if not d["conn"] else 600,
                 DM.CREMA if d["conn"] else DM.mezcla(DM.ARENA, DM.CREMA, a), ancho=w - we - 3 * DM.PAD - 10)
    return DM.Dibujo(34, f)

def emparejar():
    def f(cr, w, h, d):
        a = d.a()
        DM.seleccion(cr, w, h, a, d.p())
        DM.texto(cr, "+", DM.PAD + 9 + 2 * a, h / 2, 16, 500, DM.NAR2, align="c")
        DM.rotulo(cr, "EMPAREJAR NUEVO", DM.PAD + 22 + 2 * a, h / 2, 11, DM.mezcla(DM.ARENA, DM.CREMA, a), espacio=2)
    return DM.Dibujo(36, f)

def aviso(text, alto=44):
    return DM.Dibujo(alto, lambda cr, w, h, d: DM.rotulo(cr, text, w / 2, h / 2, 10.5, align="c", espacio=2))

VISTO = {"r": None}

def render(r):
    if m.closing or r == VISTO["r"]:      # igual que lo que se ve: no reconstruir
        return False
    VISTO["r"] = r
    on, devs = r
    antes = m.sel
    for c in lst.get_children():
        lst.remove(c)
    m.items.clear()
    m.sel = -1
    if not on:
        lst.pack_start(aviso("BLUETOOTH APAGADO"), False, False, 0)
    else:
        lst.pack_start(heroe(sum(1 for d in devs if d["conn"])), False, False, 0)
        lst.pack_start(DM.separador(), False, False, 0)
        if not devs:
            lst.pack_start(aviso("SIN DISPOSITIVOS EMPAREJADOS", 34), False, False, 0)
        for d in devs:
            lst.pack_start(m.item(dev_row(d), lambda d=d: click_dev(d)), False, False, 0)
        lst.pack_start(m.item(emparejar(), lambda: m.finish_with(open_blueman)), False, False, 0)
    lst.show_all()
    if 0 <= antes < len(m.items):
        m.set_sel(antes)
    m.resize(m.width, 1)
    return False

def refresh_list(*_):
    """bluetoothctl en segundo plano; se pinta al llegar."""
    if not m.closing:
        datos.refrescar(datos.bt, render)
    return False

render(cached if cached else datos.bt())  # al instante con lo precargado...
refresh_list()                            # ...y lo actual en cuanto bluetoothctl responda
m.go()
