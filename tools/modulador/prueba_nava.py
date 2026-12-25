#!/usr/bin/env python3
"""Prueba del modulador con un .nava real (docs/17, seccion 7). Solo biblioteca estandar.

La funcion del .nava se evalua A LA TASA DSD en flujo (nava_render pide cuadros n..m a cualquier
tasa, sin estado oculto) y cada trozo entra al lazo sin guardarse: no hay PCM intermedio (mensaje 37).
Entrada por PUNTO: el .nava v1-fiel es de clase A (armonicos hasta ~4,2 kHz), asi que no hay nada
sobre fs/2 que replegar y el punto es exacto (docs/16, 4.1).

Necesita libnava.so (se compila fuera del repo; ver el modo de uso). Uso:
  g++ -std=c++23 -O2 -shared -fPIC -Iinclude src/*.cc -o /ruta/libnava.so   # sin tools/ ni tests/
  python3 -I tools/modulador/prueba_nava.py sonda  /ruta/libnava.so examples/lacrimosa/v1-fiel.nava
  python3 -I tools/modulador/prueba_nava.py completa /ruta/libnava.so examples/lacrimosa/v1-fiel.nava GAN H
"""
import ctypes
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from operator import mul

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir                      # noqa: E402
import modular as mod             # noqa: E402

FS = 44100.0 * 64
RATE = 2822400
TROZO = 1 << 20


class Nava:
    def __init__(self, so, ruta):
        L = ctypes.CDLL(so)
        L.nava_open.restype = ctypes.c_void_p
        L.nava_open.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        L.nava_duration_frames.restype = ctypes.c_uint64
        L.nava_duration_frames.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        L.nava_render.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_void_p]
        self.L = L
        d = open(ruta, "rb").read()
        err = ctypes.create_string_buffer(256)
        self.doc = L.nava_open(d, len(d), err, 256)
        if not self.doc:
            raise RuntimeError(err.value)

    def frames(self, rate):
        return self.L.nava_duration_frames(self.doc, rate)

    def canal(self, rate, first, count, ch):
        buf = (ctypes.c_double * (2 * count))()
        self.L.nava_render(self.doc, rate, first, count, buf)
        return list(buf[ch::2])


class Lazo:
    """Lazo de modular.py con estado entre trozos (forma directa)."""

    def __init__(self, a, b):
        self.orden = len(a) - 1
        self.c = [b[k] - a[k] for k in range(1, self.orden + 1)]
        self.ak = a[1:]
        self.eh = [0.0] * self.orden
        self.sh = [0.0] * self.orden
        self.max_s = 0.0

    def pasar(self, u, g):
        """Devuelve (bits, indice_inestable_o_None, u_escalada)."""
        c, ak, eh, sh = self.c, self.ak, self.eh, self.sh
        bits = []
        ug = []
        lim = mod.UMBRAL_S
        for i, un in enumerate(u):
            s = sum(map(mul, c, eh)) - sum(map(mul, ak, sh))
            if s > lim or s < -lim:
                return bits, i, ug
            if abs(s) > self.max_s:
                self.max_s = abs(s)
            x = un * g
            w = x + s
            y = 1.0 if w >= 0.0 else -1.0
            eh.insert(0, y - w); eh.pop(); sh.insert(0, s); sh.pop()
            bits.append(y)
            ug.append(x)
        return bits, None, ug


def tarea_sonda(args):
    so, ruta, canal, desde_s, g, h = args
    nv = Nava(so, ruta)
    total = nv.frames(RATE)
    a, b, _ = mod.disenar_lazo(7, FS, 20e3, h)
    lazo = Lazo(a, b)
    pos = int(desde_s * RATE)
    while pos < total:
        n = min(TROZO, total - pos)
        _, inest, _ = lazo.pasar(nv.canal(RATE, pos, n, canal), g)
        if inest is not None:
            return args, pos + inest, lazo.max_s
        pos += n
    return args, None, lazo.max_s


def sonda(so, ruta):
    """Estabilidad en los ultimos 10 s (lo mas fuerte; pico 0,95) segun ganancia constante g y max|H|."""
    tareas = [(so, ruta, ch, 29.7, g, h) for g in (1.0, 0.8, 0.65, 0.5) for h in (1.5, 1.4, 1.3, 1.2) for ch in (0, 1)]
    print("# SONDA MEDIDA: Lacrimosa v1-fiel, DSD64, orden 7, ceros 20k, desde 29,7 s hasta el final (10 s, 28 M bits), ambos canales")
    res = {}
    with ProcessPoolExecutor() as ex:
        for args, inest, ms in ex.map(tarea_sonda, tareas):
            res.setdefault((args[4], args[5]), []).append((args[2], inest, ms))
    for (g, h), lst in sorted(res.items(), key=lambda kv: (-kv[0][0], -kv[0][1])):
        print("ganancia %.2f (%+.1f dB) max|H| %.2f: %s | max|s| %s" % (
            g, 20 * math.log10(g), h,
            " ".join("%s:%s" % ("LR"[c], "ok" if i is None else "CAE en %.3f s" % (i / RATE)) for c, i, _ in sorted(lst)),
            " ".join("%.1f" % m for _, _, m in sorted(lst))))
        sys.stdout.flush()


def tarea_completa(args):
    so, ruta, canal, g, h = args
    nv = Nava(so, ruta)
    total = nv.frames(RATE)
    a, b, _ = mod.disenar_lazo(7, FS, 20e3, h)
    lazo = Lazo(a, b)
    nseg = 1 << 14
    ventanas = []                                 # (t_s, senal_db, ruido_0_20k_db, ruido_20_50k, ruido_50_100k)
    # el espectro se acumula POR TROZO (los trozos analizados no son contiguos: unirlos metia discontinuidades)
    acc_n = [0.0] * (nseg // 2 + 1)
    acc_u = [0.0] * (nseg // 2 + 1)
    seg_n = 0
    t0 = time.time()
    pos = 0
    k = 0
    while pos < total:
        n = min(TROZO, total - pos)
        u = nv.canal(RATE, pos, n, canal)
        bits, inest, ug = lazo.pasar(u, g)
        if inest is not None:
            return args, {"inestable_s": (pos + inest) / RATE, "max_s": lazo.max_s}
        if k % 4 == 0 and n == TROZO:            # se analiza 1 de cada 4 trozos (25 %) para acotar el coste de FFT
            ruido = [y - x for y, x in zip(bits, ug)]
            e_n = medir.Espectro(ruido, FS, nseg)
            e_u = medir.Espectro(ug, FS, nseg)
            ventanas.append((pos / RATE, medir.db(e_u.potencia_banda(0, 20e3)),
                             medir.db(e_n.potencia_banda(0, 20e3)), medir.db(e_n.potencia_banda(20e3, 50e3)),
                             medir.db(e_n.potencia_banda(50e3, 100e3))))
            for kk in range(len(acc_n)):
                acc_n[kk] += e_n.P[kk] * e_n.n_seg
                acc_u[kk] += e_u.P[kk] * e_u.n_seg
            seg_n += e_n.n_seg
        pos += n
        k += 1
    en = medir.Espectro(None, FS, nseg, [v / seg_n for v in acc_n], seg_n)
    eu = medir.Espectro(None, FS, nseg, [v / seg_n for v in acc_u], seg_n)
    return args, {"inestable_s": None, "max_s": lazo.max_s, "ventanas": ventanas, "seg": time.time() - t0,
                  "n_0_20": medir.db(en.potencia_banda(0, 20e3)), "n_20_50": medir.db(en.potencia_banda(20e3, 50e3)),
                  "n_50_100": medir.db(en.potencia_banda(50e3, 100e3)), "u_0_20": medir.db(eu.potencia_banda(0, 20e3))}


def completa(so, ruta, g, h):
    print("# COMPLETA MEDIDA: Lacrimosa v1-fiel, DSD64, orden 7, ceros 20k, max|H| %.2f, ganancia constante %.3f (%+.2f dB)" % (
        h, g, 20 * math.log10(g)))
    print("# se modulan los 112 M bits de cada canal; el espectro se mide en 1 de cada 4 trozos de 2^20 bits (25 por ciento)")
    with ProcessPoolExecutor(2) as ex:
        for args, r in ex.map(tarea_completa, [(so, ruta, c, g, h) for c in (0, 1)]):
            canal = "LR"[args[2]]
            if r["inestable_s"] is not None:
                print("canal %s: INESTABLE a los %.3f s (max|s| %.1f)" % (canal, r["inestable_s"], r["max_s"]))
                continue
            snr = r["u_0_20"] - r["n_0_20"]
            print("canal %s: completo en %.0f s de calculo; max|s| %.1f" % (canal, r["seg"], r["max_s"]))
            print("   senal 0-20k %.1f dB | ruido 0-20k %.1f dB | 20-50k %.1f dB | 50-100k %.1f dB | SNR 0-20k (promedio) %.1f dB" % (
                r["u_0_20"], r["n_0_20"], r["n_20_50"], r["n_50_100"], snr))
            snrs = sorted(v[1] - v[2] for v in r["ventanas"])
            print("   SNR por ventana de 0,37 s (%d ventanas): minimo %.1f, mediana %.1f, maximo %.1f dB" % (
                len(snrs), snrs[0], snrs[len(snrs) // 2], snrs[-1]))
            peor = min(r["ventanas"], key=lambda v: v[1] - v[2])
            print("   peor ventana: a los %.1f s, senal %.1f dB, ruido %.1f dB" % (peor[0], peor[1], peor[2]))
            sys.stdout.flush()


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "sonda":
        sonda(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 6 and sys.argv[1] == "completa":
        completa(sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]))
    else:
        print(__doc__)
        raise SystemExit(2)
