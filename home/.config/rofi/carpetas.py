#!/usr/bin/env python3
import os, subprocess, sys

HOME = os.path.expanduser("~")
CACHE = os.path.join(HOME, ".cache", "rofi-carpetas.txt")
DEPTH = 5            # profundidad máxima de carpetas
FILES = False        # True = incluir también archivos (más lento)
SKIP = ["-name", ".*", "-o", "-name", "node_modules", "-o", "-name", "__pycache__", "-o", "-name", "snap"]
DN = subprocess.DEVNULL

def find(kind, depth):
    cmd = ["find", HOME, "-maxdepth", str(depth), "(", *SKIP, ")", "-prune", "-o", "-type", kind, "-print"]
    out = subprocess.run(cmd, capture_output=True, text=True, errors="replace").stdout
    return [l for l in out.splitlines() if l and l != HOME]

def build():
    rows = [("d", p) for p in find("d", DEPTH)]
    if FILES:
        rows += [("f", p) for p in find("f", 4)]
    rows.sort(key=lambda r: r[1].count("/"))      # lo más cercano a tu carpeta, primero
    rows = rows[:30000]
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE + ".tmp", "w", encoding="utf-8") as f:
        for t, p in rows:
            f.write(f"{t}\t{p}\n")
    os.replace(CACHE + ".tmp", CACHE)

if len(sys.argv) > 1 and sys.argv[1] == "--build":
    build()
    sys.exit(0)

if len(sys.argv) > 1:
    # Se ha elegido una entrada: abrirla
    path = os.environ.get("ROFI_INFO")
    if not path:
        path = sys.argv[1]
        i = min([x for x in (path.find("~"), path.find("/")) if x >= 0] or [0])
        path = path[i:]
    if path.startswith("~"):
        path = HOME + path[1:]
    subprocess.Popen(["xdg-open", path], stdout=DN, stderr=DN, start_new_session=True)
    sys.exit(0)

# Listado
try:
    old = (not os.path.exists(CACHE)) or (os.path.getmtime(CACHE) < __import__("time").time() - 600)
except OSError:
    old = True
if not os.path.exists(CACHE):
    build()
elif old:
    subprocess.Popen([sys.argv[0], "--build"], stdout=DN, stderr=DN, start_new_session=True)

out = sys.stdout.buffer
with open(CACHE, encoding="utf-8", errors="replace") as f:
    for line in f:
        t, _, p = line.rstrip("\n").partition("\t")
        d = "~" + p[len(HOME):] if p.startswith(HOME) else p
        ic = "folder" if t == "d" else "text-x-generic"
        out.write(f"{d}\0icon\x1f{ic}\x1finfo\x1f{p}\n".encode())
