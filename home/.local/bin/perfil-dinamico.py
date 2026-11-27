#!/usr/bin/env python3
"""Perfil de energia dinamico (2026-11-17).

Cambia power-profiles-daemon entre 'balanced' y 'performance' segun la carga:
  - sube a performance cuando hay trabajo de verdad (CPU >= SUBE % durante T_SUBE s)
  - baja a balanced cuando vuelve la calma (CPU < BAJA % durante T_BAJA s)
  - freno termico: si en performance el paquete pasa de T_MAX C durante T_CALOR s,
    vuelve a balanced y no sube en ENFRIAR s (evita el ciclo calentar/frenar).
Respeta un cambio manual a power-saver: mientras el usuario lo tenga puesto, no toca nada.
Sin root: powerprofilesctl lo permite a la sesion activa (polkit).
"""
import glob, subprocess, sys, time
from collections import deque

SUBE, T_SUBE = 50, 3          # % de CPU total (4 nucleos) y segundos seguidos
BAJA, T_BAJA = 25, 20
T_MAX, T_CALOR, ENFRIAR = 95, 8, 60
PASO = 1.0


def temp_sensor():
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        try:
            if open(f"{h}/name").read().strip() == "coretemp":
                return f"{h}/temp1_input"     # Package id 0
        except OSError:
            pass
    return None


def leer_cpu():
    with open("/proc/stat") as f:
        v = list(map(int, f.readline().split()[1:]))
    inactivo = v[3] + v[4]                    # idle + iowait
    return sum(v), inactivo


def perfil(nuevo=None):
    try:
        if nuevo:
            subprocess.run(["powerprofilesctl", "set", nuevo], check=True, timeout=5)
            return nuevo
        return subprocess.run(["powerprofilesctl", "get"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception as e:
        print("powerprofilesctl:", e, flush=True)
        return None


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def main():
    sensor = temp_sensor()
    hist = deque(maxlen=max(T_SUBE, T_BAJA))
    calor = 0
    bloqueo_hasta = 0.0
    actual = perfil()
    if actual == "performance":           # arrancar en reposo
        actual = perfil("balanced")
    log(f"inicio: {actual}")
    t0, i0 = leer_cpu()
    n = 0
    while True:
        n += 1
        time.sleep(PASO)
        t1, i1 = leer_cpu()
        dt = t1 - t0
        uso = 100.0 * (1 - (i1 - i0) / dt) if dt > 0 else 0.0
        t0, i0 = t1, i1
        hist.append(uso)

        # el usuario puede cambiarlo a mano (p. ej. power-saver): leerlo de vez en cuando
        if n % 10 == 0:
            real = perfil()
            if real and real != actual:
                log(f"cambio externo: {real}")
                actual = real
        if actual == "power-saver":
            continue

        temp = 0
        if sensor:
            try:
                temp = int(open(sensor).read()) / 1000
            except (OSError, ValueError):
                pass
        ahora = time.monotonic()

        if actual == "performance":
            calor = calor + 1 if temp >= T_MAX else 0
            if calor >= T_CALOR:
                actual = perfil("balanced") or actual
                bloqueo_hasta = ahora + ENFRIAR
                calor = 0
                log(f"freno termico ({temp:.0f} C) -> balanced {ENFRIAR}s")
            elif len(hist) >= T_BAJA and max(list(hist)[-T_BAJA:]) < BAJA:
                actual = perfil("balanced") or actual
                log("calma -> balanced")
        elif actual == "balanced" and ahora >= bloqueo_hasta:
            if len(hist) >= T_SUBE and min(list(hist)[-T_SUBE:]) >= SUBE:
                actual = perfil("performance") or actual
                log(f"carga {uso:.0f}% -> performance")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
