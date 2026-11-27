#!/usr/bin/env python3
"""Pastilla de la barra del cronometro/temporizadores (modulo polybar, tail = true).

Muestra el temporizador que antes acaba (reloj de arena) o, si no hay, el cronometro en
marcha; "+N" = cuantos mas hay en marcha. Nada en marcha = no pinta nada.
Pastilla = glifos DuneBarra (DB_CR): oro con las cifras recortadas, igual que la bateria.
Se despierta solo cuando cambia el segundo que se ve; SIGUSR1 (cronolib.guardar) = al momento.
Cuando un temporizador llega a 0: aviso en la isla (notify-send) y sonido de alarma."""
import os, signal, subprocess, sys, time, math
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import cronolib as CL

D = os.path.dirname(os.path.realpath(__file__))
ORO = "#faac49"
SONIDO = "/usr/share/sounds/freedesktop/stereo/alarm-clock-elapsed.oga"


def glifos():
    for l in open(os.path.join(D, "dunebarra.sh"), encoding="utf-8"):
        if l.startswith("DB_CR=("):
            return l.split("(", 1)[1].split(")", 1)[0].split(" ")
    return None


G = glifos()
IZQ, DER, ESP = G[0], G[1], G[2]
CIF = dict(zip("0123456789", G[3:13]))
CIF[":"] = G[13]
CIF["+"] = G[14]
ARENA, CRONO = G[15], G[16]


ANCHO = {"izq": 6, "der": 6, "esp": 4, "ico": 14, "cif": 8, ":": 4, "+": 7}   # px reales (hacer_fuente.py)
HUECO = "--hueco" in sys.argv     # 2a copia a la izquierda del reloj: mismo ancho, invisible (el reloj no se mueve)


def pastilla(icono, txt, mas):
    if HUECO:
        w = 14 + ANCHO["izq"] + ANCHO["ico"] + ANCHO["esp"] + ANCHO["der"]
        w += sum(ANCHO[":"] if c == ":" else ANCHO["cif"] for c in txt)
        if mas:
            w += 2 * ANCHO["esp"] + ANCHO["+"] + ANCHO["cif"] * len(str(mas))
        return f"%{{O{w}}}"
    s = IZQ + icono + ESP + "".join(CIF[c] for c in txt)
    if mas:
        s += ESP + ESP + CIF["+"] + "".join(CIF[c] for c in str(mas))
    s += DER
    return (f"%{{A1:{D}/menu.sh crono:}}%{{O14}}%{{T12}}%{{F{ORO}}}{s}%{{F-}}%{{T-}}%{{A}}")


def avisar(t):
    subprocess.Popen(["notify-send", "-a", "Temporizador", "-u", "critical", "-i", "alarm-symbolic",
                      t["nombre"].capitalize(), f"Ha terminado ({CL.hms(t['total'])})"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(SONIDO):
        subprocess.Popen(["paplay", SONIDO], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def paso(prev):
    """pinta si hace falta y devuelve cuantos segundos dormir (None = hasta que avisen)"""
    e = CL.cargar()
    ahora = time.time()
    cambio = False
    for t in e["temps"]:                                   # terminados
        if CL.corre(t) and t["fin"] <= ahora and not HUECO:
            t["fin"], t["resto"] = None, 0.0
            if not t.get("avisado"):
                t["avisado"] = True
                avisar(t)
            cambio = True
    if cambio:
        CL.guardar(e)
    vivos = [t for t in e["temps"] if CL.corre(t)]
    cc = CL.crono_corre(e)
    espera = None
    if vivos:
        t = min(vivos, key=lambda t: t["fin"])
        r = t["fin"] - ahora
        txt = CL.hms_arriba(r)
        out = pastilla(ARENA, txt, len(vivos) - 1 + (1 if cc else 0))
        espera = r - math.floor(r - 1e-6) if r > 1 else r   # justo cuando cambia la cifra
    elif cc:
        x = CL.crono_t(e, ahora)
        out = pastilla(CRONO, CL.hms(x), 0)
        espera = 1 - (x % 1)
    else:
        out = ""
    if out != prev:
        print(out, flush=True)
    return out, (max(0.02, espera + 0.01) if espera is not None else None)


class Despierta(Exception):
    pass


def senal(*a):
    raise Despierta


def main():
    with open(CL.PID_HUECO if HUECO else CL.PID_BARRA, "w") as f:
        f.write(str(os.getpid()))
    signal.signal(signal.SIGUSR1, senal)
    prev = None
    while True:
        try:
            signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1})      # que no corte una escritura
            prev, espera = paso(prev)
            signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGUSR1})    # (si llego mientras, salta aqui)
            if espera is None:
                signal.pause()
            else:
                time.sleep(espera)
        except Despierta:
            pass
        except BrokenPipeError:
            return


if __name__ == "__main__":
    main()
