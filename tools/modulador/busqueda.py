#!/usr/bin/env python3
"""Busqueda hacia adelante (docs/16, 4.3 y etapa E4). Solo biblioteca estandar.

Derivacion propia (busqueda en haz): cada camino candidato lleva el estado del
lazo (historias de e y s), un costo y sus ultimos D+1 bits (en un entero).
En cada paso cada camino se extiende con los dos bits, +-1 (el 'voluntarioso'
signo(w) primero) y se conservan los M de menor costo. Costo del camino =
suma de w_i^2 hasta el paso actual (docs/16: castiga acercarse a la
inestabilidad). Como el costo de un hijo NO incluye aun su propio w siguiente,
los dos hijos de un mismo padre empatan y el desempate favorece a signo(w):
con M = 1 se recupera EXACTAMENTE el lazo de modular.py (prueba obligatoria).
El bit del paso n-D se emite desde el mejor camino y se descartan los caminos
que no coinciden con el bit emitido. Un camino con |s| > umbral se descarta:
asi la busqueda puede esquivar ramas inestables.

Uso:
    python3 -I tools/modulador/busqueda.py prueba     # M = 1 identico a E2, bit a bit
    python3 -I tools/modulador/busqueda.py e4         # mediciones (tarda; ver docs/16)
"""
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from operator import mul

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir                      # noqa: E402
import modular as mod             # noqa: E402


def modular_busqueda(u, a, b, M, D, umbral=mod.UMBRAL_S):
    """Igual interfaz que modular.modular: (bits, inestable, max_s)."""
    orden = len(a) - 1
    c = [b[k] - a[k] for k in range(1, orden + 1)]
    ak = a[1:]
    completo = (1 << (D + 1)) - 1
    caminos = [(0.0, (0.0,) * orden, (0.0,) * orden, 0)]    # (costo, eh, sh, bits)
    bits = []
    max_s = 0.0
    nu = 0
    for n, un in enumerate(u):
        nu = n + 1
        hijos = []
        for costo, eh, sh, bm in caminos:
            s = sum(map(mul, c, eh)) - sum(map(mul, ak, sh))
            if s > umbral or s < -umbral:
                continue
            if abs(s) > max_s:
                max_s = abs(s)
            w = un + s
            costo2 = costo + w * w
            yg = 1.0 if w >= 0.0 else -1.0
            sh2 = (s,) + sh[:-1]
            hijos.append((costo2, 0, (yg - w,) + eh[:-1], sh2, ((bm << 1) | (yg > 0.0)) & completo))
            hijos.append((costo2, 1, (-yg - w,) + eh[:-1], sh2, ((bm << 1) | (yg < 0.0)) & completo))
        if not hijos:
            return bits, n, max_s
        hijos.sort(key=lambda h: (h[0], h[1]))
        if n >= D:
            emitido = (hijos[0][4] >> D) & 1
            bits.append(1.0 if emitido else -1.0)
            hijos = [h for h in hijos if ((h[4] >> D) & 1) == emitido]
        base = hijos[0][0]
        caminos = [(h[0] - base, h[2], h[3], h[4]) for h in hijos[:M]]
    # vaciado: los ultimos bits salen del mejor camino
    mejor = caminos[0][3]
    restantes = nu - len(bits)
    for j in range(restantes - 1, -1, -1):
        bits.append(1.0 if (mejor >> j) & 1 else -1.0)
    return bits, None, max_s


# --------------------------------------------------------------- pruebas -----
def prueba():
    fs, nseg, nbits, ciclos = mod.parametros_medida(64)
    ok = True
    for orden, banda in ((5, None), (7, 20e3), (9, 20e3)):
        a, b, _ = mod.disenar_lazo(orden, fs, banda)
        u = mod.entrada_seno_punto(0.5, ciclos, nseg, 1 << 15)
        ref, i1, _ = mod.modular(u, a, b)
        for D in (1, 32, 128):
            got, i2, _ = modular_busqueda(u, a, b, 1, D)
            igual = i1 == i2 and got == ref
            ok &= igual
            print("M=1 D=%-3d orden %d: %d bits, %s" % (D, orden, len(got), "IDENTICO a E2" if igual else "DIFIERE"))
    print("PRUEBA M=1:", "APROBADA" if ok else "FALLIDA")
    return ok


def _tarea(args):
    M, D, orden, amp = args
    fs, nseg, nbits, ciclos = mod.parametros_medida(64)
    a, b, _ = mod.disenar_lazo(orden, fs, 20e3)
    u = mod.entrada_seno_punto(amp, ciclos, nseg, nbits)
    t0 = time.perf_counter()
    if M == 0:                                   # 0 = el lazo simple de E2 (referencia de tiempo)
        bits, inest, max_s = mod.modular(u, a, b)
    else:
        bits, inest, max_s = modular_busqueda(u, a, b, M, D)
    dt = time.perf_counter() - t0
    res = {"M": M, "D": D, "orden": orden, "amp": amp, "inestable": inest, "t": dt, "max_s": max_s}
    if inest is None:
        m, _ = mod.medir_bits(bits, fs, nseg, ciclos, amp)
        res.update(m)
    return res


def e4():
    orden = 7
    combos = [(0, 0), (1, 32), (8, 32), (8, 128), (32, 32), (32, 128)]
    amps = [round(0.50 + 0.05 * i, 2) for i in range(8)]       # 0,50 a 0,85
    tareas = [(M, D, orden, a) for M, D in combos for a in amps]
    print("# E4 MEDIDO: DSD64, orden %d, ceros optimizados 20k, seno 1 kHz, 2^20 bits, entrada por punto" % orden)
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(_tarea, tareas))
    por = {}
    for r in res:
        por.setdefault((r["M"], r["D"]), []).append(r)
    t_ref = None
    for (M, D), lista in sorted(por.items()):
        lista.sort(key=lambda r: r["amp"])
        estables = [r for r in lista if r["inestable"] is None]
        techo = None
        for r in lista:
            if r["inestable"] is not None:
                break
            techo = r["amp"]
        r05 = lista[0]
        t_med = sum(r["t"] for r in lista) / len(lista)
        if M == 0:
            t_ref = t_med
        etiqueta = "lazo simple (E2)" if M == 0 else "M=%d D=%d" % (M, D)
        print("%-18s techo estable %s | a 0,50: ruido 0-20k %s dB, SNR %s dB | tiempo x%.1f" % (
            etiqueta, "%.2f" % techo if techo else "ninguno",
            "%.1f" % r05["ruido_0_20k"] if r05["inestable"] is None else "INEST",
            "%.1f" % r05["snr_0_20k"] if r05["inestable"] is None else "-",
            t_med / t_ref if t_ref else 1.0))
        print("    amp:SNR " + " ".join("%.2f:%s" % (r["amp"], "INEST@%d" % r["inestable"] if r["inestable"] is not None
                                                   else "%.0f" % r["snr_0_20k"]) for r in lista))
        sys.stdout.flush()


def _tarea_larga(args):
    M, D, amp, tipo, pot = args
    import estabilidad as est
    fs, nseg, _, _ = mod.parametros_medida(64)
    a, b, _ = mod.disenar_lazo(7, fs, 20e3, 1.5)
    bits, inest, ms = modular_busqueda(est.flujo(tipo, amp, nseg, 1 << pot), a, b, M, D)
    return args, inest, ms


def e4_largo():
    """Estabilidad de la busqueda en corridas largas, varias senales; registra max|s| (margen al umbral)."""
    tareas = [(8, 128, amp, t, 22) for amp in (0.50, 0.55, 0.60, 0.65) for t in ("t13", "dos", "dc")]
    tareas += [(32, 128, amp, t, 21) for amp in (0.50, 0.55, 0.60, 0.65, 0.70) for t in ("t13", "dos", "dc")]
    print("# E4 LARGO MEDIDO: DSD64 orden 7 ceros 20k max|H|=1,5 (como E2/E4 cortos), D=128; umbral |s|=%g" % mod.UMBRAL_S)
    print("# M=8: 2^22 bits (1,5 s); M=32: 2^21 bits (0,74 s). Comparar con el lazo simple: a 0,45 aguanta 2^24 bits; a 0,50 cae en 3 de 6 senales")
    res = {}
    with ProcessPoolExecutor() as ex:
        for args, inest, ms in ex.map(_tarea_larga, tareas):
            res.setdefault((args[0], args[2]), []).append((args[3], inest, ms))
    for (M, amp), lst in sorted(res.items()):
        print("M=%-2d amp %.2f: %s | max|s|: %s" % (M, amp,
              " ".join("%s:%s" % (t, "ok" if i is None else "CAE@%d" % i) for t, i, _ in lst),
              " ".join("%.1f" % m for _, _, m in lst)))
        sys.stdout.flush()


def tiempos():
    """Coste de la busqueda en corridas COMPLETAS e iguales (2^15 bits, amp 0,3, sin inestabilidad)."""
    fs, nseg, _, ciclos = mod.parametros_medida(64)
    a, b, _ = mod.disenar_lazo(7, fs, 20e3, 1.3)
    u = mod.entrada_seno_punto(0.3, ciclos, nseg, 1 << 15)
    t0 = time.perf_counter()
    ref, inest, _ = mod.modular(u, a, b)
    base = time.perf_counter() - t0
    print("# TIEMPO MEDIDO (serie, un proceso), DSD64 orden 7 max|H|=1,3, 2^15 bits, amp 0,3. Lazo simple: %.3f s" % base)
    if inest is not None:
        print("lazo simple inestable: no se puede medir"); return
    for M, D in ((1, 32), (8, 32), (8, 128), (32, 32), (32, 128)):
        t0 = time.perf_counter()
        bits, inest, _ = modular_busqueda(u, a, b, M, D)
        print("M=%-2d D=%-3d: x%.1f %s" % (M, D, (time.perf_counter() - t0) / base, "" if inest is None else "INESTABLE"))


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "tiempos":
        tiempos()
    elif len(sys.argv) >= 2 and sys.argv[1] == "e4largo":
        e4_largo()
    elif len(sys.argv) >= 2 and sys.argv[1] == "prueba":
        raise SystemExit(0 if prueba() else 1)
    elif len(sys.argv) >= 2 and sys.argv[1] == "e4":
        e4()
    else:
        print(__doc__)
        raise SystemExit(2)
