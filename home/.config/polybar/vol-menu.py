#!/usr/bin/env python3
import json, os, signal, subprocess, html

PID = "/tmp/vol-menu-rofi.pid"

# Si ESTE menú ya está abierto, ciérralo (sin tocar otros Rofi)
try:
    pid = int(open(PID).read().strip())
    if open(f"/proc/{pid}/comm").read().strip() == "rofi":
        os.kill(pid, signal.SIGTERM)
        raise SystemExit
except (FileNotFoundError, ValueError, ProcessLookupError, PermissionError):
    pass

THEME = r'''
* { font: "JetBrainsMono Nerd Font 12.5"; }
window { location: north east; anchor: north east; x-offset: -300px; y-offset: 32px; width: 380px; background-color: #000000; border: 0; border-radius: 14px; padding: 9px; }
mainbox { background-color: transparent; spacing: 7px; children: [ message, listview ]; }
message { background-color: transparent; border: 0; padding: 7px 11px; }
textbox { background-color: transparent; text-color: #8a8a8a; }
listview { fixed-height: true; scrollbar: false; spacing: 5px; background-color: transparent; }
element normal.normal, element alternate.normal { background-color: #000000; text-color: #ff6a00; padding: 11.5px 14px; border-radius: 9px; }
element selected.normal { background-color: #ff6a00; text-color: #ffffff; padding: 11.5px 14px; border-radius: 9px; }
element-text { background-color: transparent; text-color: inherit; }
'''

def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout

def apps():
    try:
        return json.loads(sh("pactl", "-f", "json", "list", "sink-inputs") or "[]")
    except ValueError:
        return []

def pct(o):
    for ch in o.get("volume", {}).values():
        return int(str(ch.get("value_percent", "0%")).strip("%"))
    return 0

def name(o):
    p = o.get("properties", {})
    return (p.get("application.name") or p.get("media.name") or "App")[:18]

def bar(o):
    if o.get("mute"):
        return "▱▱▱▱▱▱▱▱  mute"
    v = pct(o)
    n = min(8, round(v / 100 * 8))
    return "▰" * n + "▱" * (8 - n) + f"  {v}%"

def rofi(rows, msg):
    n = min(max(len(rows), 1), 10)
    p = subprocess.run(
        ["rofi", "-no-config", "-dmenu", "-i", "-format", "i",
         "-pid", PID, "-p", "", "-mesg", html.escape(msg),
         "-theme-str", THEME, "-theme-str", f"listview {{ lines: {n}; }}"],
        input="\n".join(rows), capture_output=True, text=True)
    out = p.stdout.strip()
    return int(out) if p.returncode == 0 and out else None

def adjust(idx, title):
    while True:
        o = next((a for a in apps() if a["index"] == idx), None)
        if o is None:
            return
        cur, muted = pct(o), o.get("mute")
        rows = ["\uf067  Subir 5%", "\uf068  Bajar 5%",
                ("\uf028  Activar sonido" if muted else "\uf026  Silenciar"),
                "\uf028  Poner al 100%", "\uf060  Volver"]
        i = rofi(rows, f"{title}   {bar(o)}")
        if i is None:
            raise SystemExit
        if i == 4:
            return
        if i == 0:
            subprocess.run(["pactl", "set-sink-input-volume", str(idx), f"{min(cur + 5, 100)}%"])
        elif i == 1:
            subprocess.run(["pactl", "set-sink-input-volume", str(idx), f"{max(cur - 5, 0)}%"])
        elif i == 2:
            subprocess.run(["pactl", "set-sink-input-mute", str(idx), "toggle"])
        elif i == 3:
            subprocess.run(["pactl", "set-sink-input-volume", str(idx), "100%"])

while True:
    lst = apps()
    if not lst:
        rofi(["Ninguna aplicación suena ahora"], "Mezclador")
        break
    rows = [f"\uf001  {name(a):<18}  {bar(a)}" for a in lst]
    i = rofi(rows, "Mezclador")
    if i is None:
        break
    adjust(lst[i]["index"], name(lst[i]))
