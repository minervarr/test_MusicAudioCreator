#!/usr/bin/env python3
"""Diagnostico guardado (docs/17, 2.2): el error de 1 bit NO es blanco y el lazo realiza el H diseñado.
DSD64, orden 7, ceros 20k, seno ~1,1 kHz amplitud 0,5, 2^20 bits.
Uso: python3 -I tools/modulador/diagnostico_error.py"""
import math
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir
import modular as m

fs, nseg, nb, ci = m.parametros_medida(64)
orden = 7
a, b, _ = m.disenar_lazo(orden, fs, 20e3)
u = m.entrada_seno_punto(0.5, ci, nseg, 1 << 20)
c = [b[k] - a[k] for k in range(1, orden + 1)]
ak = a[1:]
eh = [0.0] * orden
sh = [0.0] * orden
es = []
for un in u:
    s = sum(x * y for x, y in zip(c, eh)) - sum(x * y for x, y in zip(ak, sh))
    w = un + s
    y = 1.0 if w >= 0 else -1.0
    e = y - w
    eh.insert(0, e); eh.pop(); sh.insert(0, s); sh.pop()
    es.append(e)
print("# DIAGNOSTICO MEDIDO: DSD64 orden 7 ceros 20k, amp 0,5, 2^20 bits")
print("varianza del error: %.4f (modelo 1/3 = 0.3333)" % (sum(x * x for x in es) / len(es)))
esp = medir.Espectro(es, fs, nseg)
f_ton = fs * ci / nseg
r = esp.radio_tono()
for f1, f2 in ((0, 20e3), (20e3, 100e3), (100e3, 500e3), (500e3, fs / 2)):
    d = esp.potencia_banda(f1, f2, (f_ton,), r) * 0.5 / ((f2 - f1) / (fs / 2))
    print("densidad de e en %6.0f-%7.0f Hz (sin el tono): %.4f" % (f1, f2, d))
print("tono en e: %.1f dB re seno unidad" % medir.db(esp.potencia_tono(f_ton, r)))
pred = 0.0
for k in range(1, int(20e3 / esp.df) + 1):
    if abs(k - int(round(f_ton / esp.df))) <= r:
        continue
    pred += abs(m.respuesta_ntf(a, b, 2 * math.pi * k * esp.df / fs)) ** 2 * esp.P[k]
print("ruido 0-20k predicho por |H|^2 * P_e: %.1f dB (el medido en E2: -147.8 dB)" % medir.db(2 / esp.nseg * pred / 0.5))
