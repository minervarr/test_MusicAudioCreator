#!/usr/bin/env python3
"""Receptor de espectro amplio (mensaje 61): el ruido del modulador visto en bandas mas anchas
que 0-20 kHz. Mide el SNR de un seno de amplitud 0,5 (1 kHz) acumulando el ruido en 0-B para varias B,
con el lazo optimizado para distintas bandas. Solo biblioteca estandar.
Uso: python3 -I tools/modulador/amplio_espectro.py"""
import os, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir, modular as mod

AMP = 0.5


def tarea(args):
    mult, orden, banda = args
    fs, nseg, nbits, ciclos = mod.parametros_medida(mult)
    banda = min(banda, fs / 4)
    a, b, _ = mod.disenar_lazo(orden, fs, banda, 1.5)
    u = mod.entrada_seno_punto(AMP, ciclos, nseg, nbits)
    bits, inest, _ = mod.modular(u, a, b)
    if inest is not None:
        return args, banda, None
    f_ton = fs * ciclos / nseg
    esp = medir.Espectro(bits, fs, nseg)
    r = esp.radio_tono()
    ptono = AMP * AMP / 2 / medir.P_SENO
    out = []
    for B in (20e3, 100e3, 300e3, 1e6, fs / 2):
        B = min(B, fs / 2)
        n = medir.db(esp.potencia_banda(0.0, B, (f_ton,), r))
        out.append((B, n, -n + medir.db(ptono)))
    return args, banda, out


if __name__ == "__main__":
    tareas = [(m, o, b) for m in (64, 128, 256) for o in (5, 7) for b in (20e3, 100e3, 300e3, 1e9)]
    print("# RECEPTOR AMPLIO MEDIDO: seno 1 kHz amp %.2f, max|H|=1,5, ruido acumulado 0-B (dB re seno unidad) y SNR" % AMP)
    with ProcessPoolExecutor() as ex:
        for args, banda, out in ex.map(tarea, tareas):
            m, o, bq = args
            et = "ceros opt %.0f kHz" % (banda / 1e3)
            if out is None:
                print("DSD%-4d orden %d %-22s INESTABLE" % (m, o, et)); continue
            print("DSD%-4d orden %d %-22s " % (m, o, et) + " | ".join("0-%g k: %.0f dB (SNR %.0f)" % (B / 1e3, n, s) for B, n, s in out))
            sys.stdout.flush()
