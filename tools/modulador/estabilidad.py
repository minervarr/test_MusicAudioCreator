#!/usr/bin/env python3
"""Estabilidad en corridas LARGAS (docs/17, revision de Opus). Solo biblioteca estandar.

El barrido corto de E2 (2^20 bits, 0,37 s en DSD64) no prueba estabilidad. Aqui
cada caso corre 2^24 bits (~6 s en DSD64) con varios tipos de senal y se
informa el bit en que cae (o 'ok'). Estabilidad = 'sin caer en T segundos con
estas senales', nunca 'techo'. La entrada se genera en flujo (tabla de un
periodo, sin listas enormes).

Uso:
    python3 -I tools/modulador/estabilidad.py [potencia_bits=24] [max|H| separados por coma] [amplitudes] [ordenes]
"""
import itertools
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modular as mod             # noqa: E402

TIPOS = ["t3", "t13", "t61", "t173", "dos", "dc"]     # ciclos por segmento; dos = 13 y 173


def flujo(tipo, amp, nseg, nbits):
    if tipo == "dc":
        tabla = [amp]
    elif tipo == "dos":
        tabla = [0.5 * amp * (math.sin(2 * math.pi * ((13 * i) % nseg) / nseg)
                              + math.sin(2 * math.pi * ((173 * i) % nseg) / nseg)) for i in range(nseg)]
    else:
        c = int(tipo[1:])
        tabla = [amp * math.sin(2 * math.pi * ((c * i) % nseg) / nseg) for i in range(nseg)]
    return itertools.islice(itertools.cycle(tabla), nbits)


def tarea(args):
    mult, orden, banda, h_inf, amp, tipo, pot = args
    fs, nseg, _, _ = mod.parametros_medida(mult)
    a, b, _ = mod.disenar_lazo(orden, fs, banda, h_inf)
    bits, inest, ms = mod.modular(flujo(tipo, amp, nseg, 1 << pot), a, b)
    return args, inest, ms


def main():
    pot = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    hs = [float(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else [1.5, 1.3]
    amps = [float(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [0.30, 0.35, 0.40, 0.45, 0.50]
    ordenes = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else [5, 7, 9]
    tareas = [(64, o, 20e3, h, amp, t, pot) for o in ordenes for h in hs for amp in amps for t in TIPOS]
    print("# ESTABILIDAD LARGA MEDIDA: DSD64, ceros optimizados 20k, 2^%d bits (%.1f s de audio), tipos %s" % (
        pot, (1 << pot) / (44100.0 * 64), TIPOS))
    print("# celda = tipos que cayeron / 6 (primer bit de caida)")
    res = {}
    with ProcessPoolExecutor() as ex:
        for args, inest, ms in ex.map(tarea, tareas):
            res.setdefault(args[1:5], []).append((args[5], inest, ms))
    print("%-6s %-6s %-5s %-8s %s" % ("orden", "max|H|", "amp", "caen", "detalle (tipo:bit)"))
    for k in sorted(res, key=lambda k: (k[0], -k[2], k[3])):
        lst = res[k]
        caen = [(t, i) for t, i, _ in lst if i is not None]
        print("%-6d %-6.2f %-5.2f %d/6      %s" % (k[0], k[2], k[3], len(caen),
              " ".join("%s:%d" % (t, i) for t, i in caen) if caen else "todos ok"))
        sys.stdout.flush()


if __name__ == "__main__":
    main()
