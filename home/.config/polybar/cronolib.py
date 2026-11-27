"""Estado del cronometro y los temporizadores (compartido por crono-menu.py y crono-status.py).

Todo se guarda con horas absolutas (time.time()), asi que sigue contando aunque no haya
nada abierto. Fichero: ~/.local/state/crono.json. Tras cada cambio se avisa a la barra
(SIGUSR1 a crono-status.py) para que la pastilla se repinte al momento.

Uso suelto: python3 cronolib.py vista crono|temp|nuevo"""
import json, os, signal, sys, time

F = os.environ.get("CRONO_ESTADO") or os.path.expanduser("~/.local/state/crono.json")
PID_BARRA = "/tmp/crono-status.pid"
PID_HUECO = "/tmp/crono-hueco.pid"


def vacio():
    return {"crono": {"base": 0.0, "inicio": None, "vueltas": []}, "temps": [], "vista": "crono", "sel": None, "n": 0,
            "guardados": []}


def cargar():
    try:
        with open(F) as f:
            e = json.load(f)
        v = vacio()
        v.update(e)
        return v
    except (OSError, ValueError):
        return vacio()


def guardar(e):
    os.makedirs(os.path.dirname(F), exist_ok=True)
    tmp = F + ".tmp"
    with open(tmp, "w") as f:
        json.dump(e, f)
    os.replace(tmp, F)
    for p in (PID_BARRA, PID_HUECO):
        try:
            os.kill(int(open(p).read()), signal.SIGUSR1)
        except (OSError, ValueError):
            pass


# ---------------- cronometro ----------------
def crono_t(e, ahora=None):
    c = e["crono"]
    return c["base"] + ((ahora or time.time()) - c["inicio"] if c["inicio"] else 0.0)


def crono_corre(e):
    return e["crono"]["inicio"] is not None


def crono_alternar(e):
    c = e["crono"]
    if c["inicio"]:
        c["base"] += time.time() - c["inicio"]
        c["inicio"] = None
    else:
        c["inicio"] = time.time()


def crono_vuelta(e):
    if crono_corre(e):
        e["crono"]["vueltas"].append(crono_t(e))


def crono_reiniciar(e):
    e["crono"] = {"base": 0.0, "inicio": None, "vueltas": []}


def vueltas(e):
    """[(n, duracion, diferencia con la anterior o None)] de la mas nueva a la mas vieja + indice de la mejor"""
    acum = e["crono"]["vueltas"]
    d = [t - (acum[i - 1] if i else 0.0) for i, t in enumerate(acum)]
    out = [(i + 1, x, (x - d[i - 1]) if i else None) for i, x in enumerate(d)]
    mejor = min(range(len(d)), key=lambda i: d[i]) + 1 if len(d) > 1 else None
    return out[::-1], mejor


# ---------------- temporizadores ----------------
def resto(t, ahora=None):
    if t["fin"] is not None:
        return max(0.0, t["fin"] - (ahora or time.time()))
    return t["resto"]


def corre(t):
    return t["fin"] is not None


def mayus(nombre):
    return nombre[:1].upper() + nombre[1:] if nombre else nombre


def nuevo(e, segundos, nombre=None, arrancar=True):
    nombre = mayus(nombre)
    e["n"] = e.get("n", 0) + 1
    if not nombre:
        s_ = int(segundos)
        nombre = (f"{s_ // 3600} h {s_ % 3600 // 60:02d}" if s_ % 3600 else f"{s_ // 3600} h") if s_ >= 3600 and s_ % 60 == 0 \
            else f"{s_ // 60} min" if s_ % 60 == 0 else hms(s_) if s_ >= 3600 else f"{s_ // 60}:{s_ % 60:02d}"
    t = {"id": e["n"], "nombre": nombre, "total": float(segundos), "resto": float(segundos),
         "fin": time.time() + segundos if arrancar else None, "avisado": False}
    e["temps"].append(t)
    e["sel"] = t["id"]
    return t


def buscar(e, i):
    for t in e["temps"]:
        if t["id"] == i:
            return t
    return None


def alternar(t):
    if corre(t):
        t["resto"] = resto(t)
        t["fin"] = None
    else:
        if t["resto"] <= 0:                       # terminado: volver a empezar
            t["resto"] = t["total"]
        t["fin"] = time.time() + t["resto"]
        t["avisado"] = False


def reiniciar(t):
    t["fin"] = None
    t["resto"] = t["total"]
    t["avisado"] = False


def borrar(e, i):
    e["temps"] = [t for t in e["temps"] if t["id"] != i]
    if e.get("sel") == i:
        e["sel"] = None


def principal(e):
    """el temporizador de la cabecera: el elegido; si no, el que antes acaba; si no, el primero"""
    t = buscar(e, e.get("sel")) if e.get("sel") is not None else None
    if t:
        return t
    vivos = [t for t in e["temps"] if corre(t)]
    if vivos:
        return min(vivos, key=resto)
    return e["temps"][0] if e["temps"] else None


# ---------------- guardados (los creados a mano, para repetirlos con un clic) ----------------
RAPIDOS = (1, 3, 5, 10, 25, 60)
MAX_GUARDADOS = 6


def recordar(e, total, nombre=None):
    """guarda un temporizador hecho a mano (el mas reciente primero, sin repetir). Los que
    son igual que un RAPIDO y sin nombre no hacen falta."""
    total = int(total)
    nombre = mayus(nombre)
    if not nombre and total % 60 == 0 and total // 60 in RAPIDOS:
        return
    g = [x for x in e.get("guardados", []) if not (x["total"] == total and (x.get("nombre") or "") == (nombre or ""))]
    e["guardados"] = ([{"total": total, "nombre": nombre}] + g)[:MAX_GUARDADOS]


def olvidar(e, k):
    g = e.get("guardados", [])
    if 0 <= k < len(g):
        del g[k]


def corto(total):
    """12′ · 1:30 · 1 h 20"""
    s = int(total)
    if s >= 3600:
        return f"{s // 3600} h {s % 3600 // 60:02d}" if s % 3600 else f"{s // 3600} h"
    return f"{s // 60}′" if s % 60 == 0 else f"{s // 60}:{s % 60:02d}"


# ---------------- formato ----------------
def hms(s, siempre_min=True):
    s = int(s)
    h, m, x = s // 3600, s % 3600 // 60, s % 60
    return f"{h}:{m:02d}:{x:02d}" if h else f"{m:02d}:{x:02d}"


def hms_arriba(s):
    """temporizadores: redondeo hacia arriba (03:41 hasta que de verdad queden 3:40)"""
    import math
    return hms(math.ceil(s - 1e-6))


def leer_duracion(txt):
    """'12' -> 12 min, '1:30' -> 1 min 30 s, '90s' -> 90 s, '1h' / '1h20' -> horas. + nombre opcional detras."""
    p = txt.strip().split(None, 1)
    if not p:
        return None, None
    d, nombre = p[0].lower().replace(",", "."), (p[1].strip() if len(p) > 1 else None)
    try:
        if "h" in d:
            h, _, m = d.partition("h")
            seg = float(h or 0) * 3600 + float(m or 0) * 60
        elif d.endswith("s"):
            seg = float(d[:-1])
        elif ":" in d:
            a = [float(x or 0) for x in d.split(":")]
            seg = a[0] * 3600 + a[1] * 60 + a[2] if len(a) == 3 else a[0] * 60 + a[1]
        elif d.endswith("m"):
            seg = float(d[:-1]) * 60
        else:
            seg = float(d) * 60
    except ValueError:
        return None, None
    return (seg if seg > 0 else None), nombre


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "vista":
        e = cargar()
        e["vista"] = "temp" if sys.argv[2] in ("temp", "nuevo") else "crono"
        e["nuevo"] = sys.argv[2] == "nuevo"           # el menu abre ya el selector de tiempo
        guardar(e)
