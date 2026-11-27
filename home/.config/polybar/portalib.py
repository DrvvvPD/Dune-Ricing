"""Portapapeles MANUAL: solo lo que el usuario guarda a mano (nada de historial automatico).

Datos en ~/.local/share/portapapeles/ (elementos.json + img/). Este modulo vive dentro de
menud (residente): al copiar un elemento, menud se queda como dueño del portapapeles y lo
copiado sigue disponible aunque el panel se cierre.

Elemento: {id, tipo, texto, uris, img, w, h, hash, usos, t, nombre?, fijado? (hora en que se fijo)}
tipo: TEXTO | ENLACE | CODIGO | COLOR | IMAGEN | ARCHIVO"""
import os, re, json, time, uuid, hashlib
from urllib.parse import urlparse, unquote
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf

DIR = os.environ.get("PORTAPAPELES_DIR") or os.path.expanduser("~/.local/share/portapapeles")   # la variable: solo pruebas
DATOS = os.path.join(DIR, "elementos.json")
IMG = os.path.join(DIR, "img")


# ---------------- datos ----------------
def cargar():
    try:
        with open(DATOS) as f:
            d = json.load(f)
        return [e for e in d if isinstance(e, dict) and e.get("id")]
    except (OSError, ValueError):
        return []


def guardar_todo(lista):
    os.makedirs(DIR, exist_ok=True)
    tmp = DATOS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATOS)


def ordenados(lista):
    """Fijados arriba (en el orden en que se fijaron); despues, mas usados; a igualdad, lo mas reciente."""
    fij = sorted((e for e in lista if e.get("fijado")), key=lambda e: float(e.get("fijado")))
    resto = sorted((e for e in lista if not e.get("fijado")),
                   key=lambda e: (-int(e.get("usos", 0)), -float(e.get("t", 0))))
    return fij + resto


def fijar(lista, e, si):
    if si:
        e["fijado"] = time.time()
    else:
        e.pop("fijado", None)
    guardar_todo(lista)


def nombrar(lista, e, nombre):
    nombre = " ".join(nombre.split())
    if nombre:
        e["nombre"] = nombre
    else:
        e.pop("nombre", None)
    guardar_todo(lista)


# ---------------- clasificar texto ----------------
RE_COLOR = re.compile(r"^(#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?|#[0-9a-fA-F]{3}|rgba?\([\d\s.,%]+\))$")
RE_URL = re.compile(r"^(https?|ftp)://\S+$|^www\.\S+\.\S+$")


def clasificar(t):
    s = t.strip()
    if RE_COLOR.match(s):
        return "COLOR"
    if "\n" not in s and RE_URL.match(s):
        return "ENLACE"
    raros = sum(s.count(c) for c in "{}();=<>$|\\[]_'\"`/")
    lineas = s.splitlines() or [s]
    sangria = sum(1 for l in lineas if l.startswith(("    ", "\t")))
    if sangria >= 2 or (raros >= 4 and raros > len(s) / 25) or s.startswith(("$ ", "sudo ", "#!/")):
        return "CODIGO"
    return "TEXTO"


def color_rgb(t):
    s = t.strip()
    if s.startswith("#"):
        h = s[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        try:
            return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        except ValueError:
            return (0.5, 0.5, 0.5)
    nums = re.findall(r"[\d.]+", s)[:3]
    try:
        return tuple(min(1.0, float(n) / 255) for n in nums) if len(nums) == 3 else (0.5, 0.5, 0.5)
    except ValueError:
        return (0.5, 0.5, 0.5)


def dominio(url):
    u = url if "://" in url else "http://" + url
    d = urlparse(u).netloc
    return d[4:] if d.startswith("www.") else d


def rutas(e):
    out = []
    for u in e.get("uris", []):
        p = urlparse(u)
        out.append(unquote(p.path) if p.scheme == "file" else u)
    return out


# ---------------- leer lo copiado ahora ----------------
def leer_actual(cb_fin):
    """Mira (asincrono) que hay en el portapapeles y llama cb_fin(propuesta|None).
    propuesta = elemento sin guardar todavia ({tipo, texto|uris|pixbuf})."""
    cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)

    def con_targets(c, atoms, *a):
        nombres = [a.name() for a in (atoms or [])]
        if "x-special/gnome-copied-files" in nombres or "text/uri-list" in nombres:
            def con_uris(c, uris, *a):
                uris = [u for u in (uris or []) if u.startswith("file://")]
                if uris:
                    cb_fin({"tipo": "ARCHIVO", "uris": uris})
                else:
                    pedir_texto()
            c.request_uris(con_uris)
        elif any(n.startswith("image/") for n in nombres):
            def con_img(c, pb, *a):
                cb_fin({"tipo": "IMAGEN", "pixbuf": pb} if pb is not None else None)
            c.request_image(con_img)
        elif nombres:
            pedir_texto()
        else:
            cb_fin(None)

    def pedir_texto():
        def con_texto(c, t, *a):
            if t and t.strip():
                cb_fin({"tipo": clasificar(t), "texto": t})
            else:
                cb_fin(None)
        cb.request_text(con_texto)

    cb.request_targets(con_targets)


def hash_pixbuf(pb):
    h = hashlib.md5(pb.get_pixels())
    h.update(f"{pb.get_width()}x{pb.get_height()}".encode())
    return h.hexdigest()


def ya_guardado(lista, p):
    for e in lista:
        if e.get("tipo") != p["tipo"] and not (p["tipo"] in ("TEXTO", "ENLACE", "CODIGO", "COLOR")
                                               and e.get("tipo") in ("TEXTO", "ENLACE", "CODIGO", "COLOR")):
            continue
        if p["tipo"] == "IMAGEN":
            if e.get("hash") == hash_pixbuf(p["pixbuf"]):
                return e
        elif p["tipo"] == "ARCHIVO":
            if e.get("uris") == p["uris"]:
                return e
        elif e.get("texto") == p.get("texto"):
            return e
    return None


def nuevo(lista, p):
    """Guarda la propuesta p como elemento nuevo. Devuelve el elemento."""
    e = {"id": uuid.uuid4().hex[:12], "tipo": p["tipo"], "usos": 0, "t": time.time()}
    if p["tipo"] == "IMAGEN":
        os.makedirs(IMG, exist_ok=True)
        pb = p["pixbuf"]
        nombre = e["id"] + ".png"
        pb.savev(os.path.join(IMG, nombre), "png", [], [])
        e.update(img=nombre, w=pb.get_width(), h=pb.get_height(), hash=hash_pixbuf(pb))
    elif p["tipo"] == "ARCHIVO":
        e["uris"] = list(p["uris"])
    else:
        e["texto"] = p["texto"]
    lista.append(e)
    guardar_todo(lista)
    return e


def nota(lista, texto, e=None):
    """Nota escrita a mano (o edicion de un texto ya guardado)."""
    if e is None:
        e = {"id": uuid.uuid4().hex[:12], "usos": 0, "t": time.time()}
        lista.append(e)
    e["texto"] = texto
    e["tipo"] = clasificar(texto)
    guardar_todo(lista)
    return e


def borrar(lista, e):
    if e in lista:
        lista.remove(e)
    if e.get("img"):
        try:
            os.remove(os.path.join(IMG, e["img"]))
        except OSError:
            pass
    guardar_todo(lista)


_PB = {}


def pixbuf(e):
    if not e.get("img"):
        return None
    ruta = os.path.join(IMG, e["img"])
    if ruta not in _PB:
        try:
            _PB[ruta] = GdkPixbuf.Pixbuf.new_from_file(ruta)
        except GLib.Error:
            _PB[ruta] = None
    return _PB[ruta]


# ---------------- copiar (menud se queda como dueño) ----------------
_DUENO = None
_ARCHIVOS = []          # uris que se estan ofreciendo como archivos
T_GNOME, T_URIS, T_TEXTO = 1, 2, 3


def _dueno():
    """Widget invisible que sirve los ARCHIVOS copiados (Nautilus pide x-special/gnome-copied-files)."""
    global _DUENO
    if _DUENO is None:
        _DUENO = Gtk.Invisible()
        _DUENO.realize()
        _DUENO.connect("selection-get", _servir)
    return _DUENO


def _servir(w, sel, info, t):
    if info == T_GNOME:
        datos = "copy\n" + "\n".join(_ARCHIVOS)
        sel.set(Gdk.Atom.intern("x-special/gnome-copied-files", False), 8, datos.encode())
    elif info == T_URIS:
        sel.set_uris(_ARCHIVOS)
    else:
        sel.set_text("\n".join(unquote(urlparse(u).path) for u in _ARCHIVOS), -1)


def copiar(lista, e):
    cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    tipo = e.get("tipo")
    if tipo == "IMAGEN":
        pb = pixbuf(e)
        if pb is None:
            return False
        cb.set_image(pb)
    elif tipo == "ARCHIVO":
        global _ARCHIVOS
        _ARCHIVOS = list(e.get("uris", []))
        w = _dueno()
        sel = Gdk.SELECTION_CLIPBOARD
        Gtk.selection_clear_targets(w, sel)
        Gtk.selection_add_target(w, sel, Gdk.Atom.intern("x-special/gnome-copied-files", False), T_GNOME)
        Gtk.selection_add_target(w, sel, Gdk.Atom.intern("text/uri-list", False), T_URIS)
        for t in ("UTF8_STRING", "text/plain;charset=utf-8", "text/plain", "STRING"):
            Gtk.selection_add_target(w, sel, Gdk.Atom.intern(t, False), T_TEXTO)
        if not Gtk.selection_owner_set(w, sel, Gdk.CURRENT_TIME):
            return False
    else:
        cb.set_text(e.get("texto", ""), -1)
    e["usos"] = int(e.get("usos", 0)) + 1
    guardar_todo(lista)
    return True
