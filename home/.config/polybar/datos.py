"""Estado del sistema para los desplegables (wifi, bluetooth, volumen) con cache.

Los menus se pintan al instante con lo ultimo conocido (CACHE) y piden datos frescos
en segundo plano con refrescar(). menud.py llama a precargar() al arrancar, asi que
ni la primera apertura espera a nmcli / bluetoothctl / pactl."""
import glob, json, os, re, subprocess, threading
BAT = (sorted(glob.glob("/sys/class/power_supply/BAT*")) or ["/sys/class/power_supply/BAT0"])[0]

CACHE = {}
_ENV = dict(os.environ, LC_ALL="C")


def _run(cmd, t=6):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, env=_ENV, timeout=t).stdout
    except Exception:
        return ""


# ---------------- wifi ----------------
def nm(*a):
    return _run(["nmcli", *a], 8)


def wifi_on():
    return nm("radio", "wifi").strip() == "enabled"


def wifi_scan():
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


def wifi():
    """(encendido, redes, conocidas)"""
    on = wifi_on()
    r = (on, [], set()) if not on else (on, wifi_scan(), set(nm("-t", "-f", "NAME", "connection", "show").splitlines()))
    CACHE["wifi"] = r
    return r


# ---------------- bluetooth ----------------
GL_BT = {"audio-headset": "", "audio-headphones": "", "input-keyboard": "",
         "phone": "", "input-gaming": "", "audio-card": ""}


def btc(*a, t=6):
    return _run(["bluetoothctl", *a], t)


def _parse(out):
    return re.findall(r"^Device ((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}) (.+)$", out, flags=re.M)


def bt():
    """(encendido, dispositivos)"""
    on = "Powered: yes" in btc("show")
    devs = []
    if on:
        for mac, name in _parse(btc("devices", "Paired")) or _parse(btc("paired-devices")):
            info = btc("info", mac, t=3)
            bat = re.search(r"Battery Percentage: 0x[0-9a-fA-F]+ \((\d+)\)", info)
            ic = re.search(r"Icon: (\S+)", info)
            devs.append({"mac": mac, "name": name, "conn": "Connected: yes" in info,
                         "bat": bat.group(1) if bat else None,
                         "glyph": GL_BT.get(ic.group(1) if ic else "", "")})
        devs.sort(key=lambda d: (not d["conn"], d["name"].lower()))
    r = (on, devs)
    CACHE["bt"] = r
    return r


# ---------------- volumen ----------------
def _pct(o):
    vals = []
    for ch in o.get("volume", {}).values():
        try:
            vals.append(int(str(ch.get("value_percent", "0%")).strip("%")))
        except ValueError:
            pass
    return max(vals) if vals else 0


def vol():
    """{'vol', 'mute', 'dest', 'apps': [(indice, nombre, icono, vol, mute)]} con 3 llamadas a pactl."""
    dflt = _run(["pactl", "get-default-sink"], 3).strip()
    try:
        sinks = json.loads(_run(["pactl", "-f", "json", "list", "sinks"], 3) or "[]")
    except ValueError:
        sinks = []
    try:
        ins = json.loads(_run(["pactl", "-f", "json", "list", "sink-inputs"], 3) or "[]")
    except ValueError:
        ins = []
    k = next((s for s in sinks if s.get("name") == dflt), sinks[0] if sinks else {})
    port = (k.get("active_port") or "").lower()
    dest = "AURICULARES" if ("headphone" in port or "headset" in port) else "HDMI" if "hdmi" in port else "ALTAVOCES"
    apps = []
    for a in ins:
        p = a.get("properties", {})
        name = p.get("application.name") or p.get("media.name") or "App"
        icon = p.get("application.icon_name") or p.get("application.process.binary") or name.lower()
        apps.append((a["index"], name, icon, _pct(a), bool(a.get("mute", False))))
    r = {"vol": _pct(k), "mute": bool(k.get("mute", False)), "dest": dest, "apps": apps}
    CACHE["vol"] = r
    return r


# ---------------- comun ----------------
def refrescar(fn, listo):
    """fn() en un hilo; listo(resultado) en el hilo de GTK."""
    from gi.repository import GLib

    def work():
        r = fn()
        GLib.idle_add(lambda: listo(r) and False)
    threading.Thread(target=work, daemon=True).start()


def precargar():
    for fn in (wifi, bt, vol, bateria):
        threading.Thread(target=fn, daemon=True).start()


# ---------------- bateria ----------------
def bateria():
    """dict de /sys/class/power_supply/BAT0/uevent (una lectura: el kernel tarda ~35 ms)."""
    try:
        with open(BAT + "/uevent") as f:
            r = {k[13:].lower(): v for k, v in (l.strip().split("=", 1) for l in f if "=" in l)
                 if k.startswith("POWER_SUPPLY_")}
    except OSError:
        r = {}
    CACHE["bat"] = r
    return r
