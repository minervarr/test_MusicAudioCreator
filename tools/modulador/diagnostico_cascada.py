#!/usr/bin/env python3
"""Diagnostico guardado (docs/17, 2.3): forma directa frente a cascada de secciones.
Compara el instante de inestabilidad y el primer bit en que las dos formas difieren.
Uso: python3 -I tools/modulador/diagnostico_cascada.py"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import modular as m


def tarea(c):
    mult, orden, banda = c
    fs, nseg, nb, ci = m.parametros_medida(mult)
    a, b, _ = m.disenar_lazo(orden, fs, banda)
    sec, _ = m.disenar_lazo_sos(orden, fs, banda)
    u = m.entrada_seno_punto(0.5, ci, nseg, nb)
    b1, i1, _ = m.modular(u, a, b)
    b2, i2, _ = m.modular_sos(u, sec)
    d = next((k for k, (x, y) in enumerate(zip(b1, b2)) if x != y), None)
    return c, i1, i2, d


if __name__ == "__main__":
    cfg = [(64, 7, 20e3), (256, 7, 20e3), (256, 7, 50e3), (256, 9, 20e3), (512, 7, 20e3), (512, 9, 100e3), (128, 9, 20e3)]
    print("# DIAGNOSTICO MEDIDO: amp 0,5, entrada por punto, bits de parametros_medida")
    with ProcessPoolExecutor() as ex:
        for c, i1, i2, d in ex.map(tarea, cfg):
            print("DSD%d orden %d ceros %dk: directa inestable en %s, cascada en %s, primer bit distinto %s" % (
                c[0], c[1], c[2] / 1e3, i1, i2, d))
