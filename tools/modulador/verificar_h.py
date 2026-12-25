#!/usr/bin/env python3
"""Comprueba que el lazo REALIZA el H diseñado (docs/16 4.2; pendiente de la revision de Opus).

Para cada caso modula con la forma directa y con la cascada de secciones,
registra el error e y compara el ruido medido n = y - u con la prediccion
|H(theta)|^2 * P_e[k] bin a bin (mismo procedimiento de exclusion del tono).
Diferencias de mas de ~1 dB indican que la forma pierde precision (polos junto a z=1).
Uso: python3 -I tools/modulador/verificar_h.py
"""
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from operator import mul

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir                      # noqa: E402
import modular as mod             # noqa: E402


def lazo_directo(u, a, b):
    orden = len(a) - 1
    c = [b[k] - a[k] for k in range(1, orden + 1)]
    ak = a[1:]
    eh = [0.0] * orden
    sh = [0.0] * orden
    y, es = [], []
    for un in u:
        s = sum(map(mul, c, eh)) - sum(map(mul, ak, sh))
        if abs(s) > mod.UMBRAL_S:
            return y, es, len(y)
        w = un + s
        yy = 1.0 if w >= 0.0 else -1.0
        e = yy - w
        eh.insert(0, e); eh.pop(); sh.insert(0, s); sh.pop()
        y.append(yy); es.append(e)
    return y, es, None


def lazo_sos(u, sec):
    m = len(sec)
    z1 = [0.0] * m
    z2 = [0.0] * m
    y, es = [], []
    for un in u:
        s = sum(z1)
        if abs(s) > mod.UMBRAL_S:
            return y, es, len(y)
        w = un + s
        yy = 1.0 if w >= 0.0 else -1.0
        x = yy - w
        e = x
        for i in range(m):
            b1, b2, a1, a2 = sec[i]
            out = x + z1[i]
            z1[i] = b1 * x - a1 * out + z2[i]
            z2[i] = b2 * x - a2 * out
            x = out
        y.append(yy); es.append(e)
    return y, es, None


def tarea(args):
    mult, orden, forma, amp = args
    fs, nseg, nbits, ciclos = mod.parametros_medida(mult)
    banda = 100e3
    a, b, _ = mod.disenar_lazo(orden, fs, banda, 1.3)
    u = mod.entrada_seno_punto(amp, ciclos, nseg, nbits)
    sec, _ = mod.disenar_lazo_sos(orden, fs, banda, 1.3)
    if forma == "directa":
        y, es, inest = lazo_directo(u, a, b)
    else:
        y, es, inest = lazo_sos(u, sec)
    if inest is not None:
        return args, None
    n = [yy - uu for yy, uu in zip(y, u)]
    en = medir.Espectro(n, fs, nseg)
    ee = medir.Espectro(es, fs, nseg)
    r = en.radio_tono()
    f_ton = ciclos * fs / nseg
    c = int(round(f_ton / en.df))
    out = []
    for etiq, f1, f2 in (("0-20k", 0.0, 20e3), ("20-50k", 20e3, 50e3), ("50-100k", 50e3, 100e3)):
        k1, k2 = en._bines(f1, f2)
        suma = 0.0
        suma2 = 0.0
        cuenta = 0
        for k in range(k1, k2 + 1):
            if abs(k - c) <= r:
                continue
            th = 2 * math.pi * k * en.df / fs
            suma += abs(mod.respuesta_ntf(a, b, th)) ** 2 * ee.P[k]
            suma2 += abs(mod.respuesta_sos(sec, th)) ** 2 * ee.P[k]
            cuenta += 1
        esc = 2.0 / nseg * (k2 - k1 + 1) / cuenta / medir.P_SENO
        out.append((etiq, medir.db(en.potencia_banda(f1, f2, (f_ton,), r)), medir.db(suma * esc), medir.db(suma2 * esc)))
    return args, out


def main():
    casos = [(m, o, f, 0.3) for m in (512, 1024) for o in (5, 7) for f in ("directa", "cascada")]
    print("# H REALIZADO vs DISENADO (medido): ruido n=y-u frente a |H|^2 * P_e; DSD512/1024, ceros 100k, max|H|=1,3, amp 0,3")
    print("%-8s %-5s %-8s %s" % ("tasa", "orden", "forma", "banda: medido | prediccion con H en polinomios (dif) | prediccion con H en secciones (dif), dB"))
    with ProcessPoolExecutor() as ex:
        for args, out in ex.map(tarea, casos):
            nombre = "DSD%d" % args[0]
            if out is None:
                print("%-8s %-5d %-8s INESTABLE" % (nombre, args[1], args[2]))
                continue
            print("%-8s %-5d %-8s " % (nombre, args[1], args[2]) + " | ".join(
                "%s %.1f | polin %.1f (%+.2f) | secc %.1f (%+.2f)" % (e, m, p, m - p, q, m - q) for e, m, p, q in out))
            sys.stdout.flush()


if __name__ == "__main__":
    main()
