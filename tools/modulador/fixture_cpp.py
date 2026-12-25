#!/usr/bin/env python3
"""Genera tests/data/modulador_python.txt: coeficientes y bits del modelo de Python (modular.py) como referencia
BIT A BIT de la implementacion C++ (tests/dsd_test.cc). Solo biblioteca estandar.

    python3 -I tools/modulador/fixture_cpp.py
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modular as mod  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def hx(v):
    return float(v).hex()


def main():
    fs = 44100.0 * 64
    nbits = 1 << 15
    nseg = 1 << 14
    while fs / nseg > 170.0:
        nseg <<= 1
    ciclos = int(round(1000.0 * nseg / fs))
    if ciclos % 2 == 0:
        ciclos += 1
    amp = 0.45
    out = []
    for orden, banda in ((5, 0.0), (7, 20e3)):
        a, b, wc = mod.disenar_lazo(orden, fs, banda or None, 1.4)
        secs, _ = mod.disenar_lazo_sos(orden, fs, banda or None, 1.4)
        u = mod.entrada_seno_punto(amp, ciclos, nseg, nbits)
        bd, i1, _ = mod.modular(u, a, b)
        bs, i2, _ = mod.modular_sos(u, secs)
        if i1 is not None or i2 is not None:
            raise SystemExit("la prueba exige lazos estables")
        out.append("caso %d %s %s" % (orden, hx(fs), hx(banda)))
        out.append("corte " + hx(wc))
        out.append("entrada %s %d %d %d" % (hx(amp), ciclos, nseg, nbits))
        out.append("a " + " ".join(hx(v) for v in a))
        out.append("b " + " ".join(hx(v) for v in b))
        out.append("sos " + " ".join(hx(v) for s in secs for v in s))
        out.append("directo " + "".join("1" if v > 0 else "0" for v in bd))
        out.append("cascada " + "".join("1" if v > 0 else "0" for v in bs))
    ruta = os.path.join(RAIZ, "tests", "data", "modulador_python.txt")
    with open(ruta, "w") as f:
        f.write("\n".join(out) + "\n")
    print("escrito", ruta, os.path.getsize(ruta), "bytes")


if __name__ == "__main__":
    main()
