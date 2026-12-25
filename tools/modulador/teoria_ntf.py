#!/usr/bin/env python3
"""Modelo LINEAL TEORICO del ruido de un modulador sigma-delta de 1 bit (DSD).

NO es una medicion: es la teoria contra la que se comparara el modulador real
(docs/16, experimento E0). Solo biblioteca estandar de Python. Uso:

    python3 -I tools/modulador/teoria_ntf.py

Modelo
------
* Salida de 1 bit en +-1; el error de cuantizacion se modela como ruido blanco
  de varianza Delta^2/12 = 1/3 (Delta = 2), repartido en [0, fs/2].
  Para 1 bit el modelo lineal es aproximado (unos dB): por eso hay que medir.
* Funcion de transferencia del ruido (NTF):
      H(z) = prod(ceros) / prod(1 - p_k z^-1)
  - ceros: todos en continua (z = 1) o "optimizados" para una banda B
    (raices del polinomio de Legendre de orden L escaladas a B: minimizan el
    ruido integrado en [0, B]);
  - polos: Butterworth paso-alto analogico llevado con la transformacion
    bilineal; el corte se busca para que max|H| = 1.5 (criterio de Lee,
    heuristica clasica de estabilidad para 1 bit; NO garantia).
  Con numerador y denominador monicos en z^-1, h0 = 1 (causalidad).
* Referencia de nivel: seno de amplitud 1 (100 % de modulacion), potencia 1/2.
  (El SACD usa 0 dB = 50 %: restar 6 dB a todos los margenes en ese convenio.)
* Referencia fisica: ruido termico (Johnson) de una resistencia de 1 kOhm a
  300 K frente a una salida de 2 V rms: 4kTR/(2 V)^2 -> -173.8 dB/Hz.
  Ningun conversor real es mas silencioso que eso; los buenos estan unos dB
  por encima.
"""
import cmath
import math

K_BOLTZMANN = 1.380649e-23
TEMP = 300.0
R_REF = 1000.0
V_FS_RMS = 2.0
SIGMA2 = 1.0 / 3.0          # varianza del error de 1 bit (modelo lineal)
P_SENO = 0.5                 # potencia de un seno de amplitud 1
H_INF = 1.5

TASAS = [("DSD64", 64), ("DSD128", 128), ("DSD256", 256), ("DSD512", 512), ("DSD1024", 1024)]


def db(x):
    return 10.0 * math.log10(x) if x > 0 else -999.0


def legendre_raices(n):
    """Raices del polinomio de Legendre P_n (Newton sobre la recurrencia)."""
    raices = []
    for i in range(1, n + 1):
        x = math.cos(math.pi * (i - 0.25) / (n + 0.5))
        for _ in range(100):
            p0, p1 = 1.0, x
            for k in range(2, n + 1):
                p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1.0)
            dx = p1 / dp
            x -= dx
            if abs(dx) < 1e-15:
                break
        raices.append(x)
    return sorted(raices)


def polos_butterworth_hp(orden, wc):
    """Polos digitales de un Butterworth paso-alto (bilineal, T = 1)."""
    polos = []
    for k in range(orden):
        ang = math.pi * (2 * k + 1 + orden) / (2 * orden)
        p_lp = cmath.exp(1j * ang)          # polo paso-bajo de corte 1
        s = wc / p_lp                        # paso-alto
        polos.append((1 + s / 2) / (1 - s / 2))
    return polos


def ntf(orden, ceros_theta, wc):
    polos = polos_butterworth_hp(orden, wc)

    def h(theta):                            # theta = 2 pi f / fs
        zi = cmath.exp(-1j * theta)          # z^-1
        num = 1.0 + 0j
        for c in ceros_theta:
            num *= 1 - cmath.exp(1j * c) * zi
        den = 1.0 + 0j
        for p in polos:
            den *= 1 - p * zi
        return abs(num / den)
    return h


def disenar(orden, ceros_theta):
    """NTF (funcion de |H|) para el diseno que da disenar_corte()."""
    return ntf(orden, ceros_theta, disenar_corte(orden, ceros_theta))


def disenar_corte(orden, ceros_theta, h_inf=None):
    """Busca el corte para que max|H| = H_INF (docs/16, E2 lo reutiliza).

    La busqueda biseccional supone que max|H| crece con el corte. Eso vale con
    los ceros en continua; con ceros desplazados deja de valer para cortes
    diminutos (los polos caen sobre la banda de los ceros y resuenan). Por eso
    primero se disena con ceros en continua y luego se reajusta en un rango
    estrecho alrededor de ese corte.
    """
    if h_inf is None:
        h_inf = H_INF
    malla = [math.pi * i / 4096 for i in range(1, 4097)]

    def biseccion(zs, lo, hi):
        for _ in range(80):
            mid = math.sqrt(lo * hi)
            h = ntf(orden, zs, mid)
            if max(h(t) for t in malla) > h_inf:
                hi = mid
            else:
                lo = mid
        return lo

    wc = biseccion([0.0] * orden, 1e-6, 3.0)
    if any(ceros_theta):
        wc = biseccion(ceros_theta, wc / 2, wc * 2)
    return wc


def ceros(orden, fs, banda_opt):
    if banda_opt is None:
        return [0.0] * orden
    th_b = 2 * math.pi * banda_opt / fs
    return [r * th_b for r in legendre_raices(orden)]


def densidad(h, fs, f):
    """Ruido del modulador por Hz, relativo a un seno de amplitud 1."""
    return SIGMA2 * (2.0 / fs) * h(2 * math.pi * f / fs) ** 2 / P_SENO


def ruido_banda(h, fs, f1, f2, n=4000):
    """Ruido integrado en [f1, f2] (Simpson), relativo al seno de amplitud 1."""
    if n % 2:
        n += 1
    paso = (f2 - f1) / n
    s = densidad(h, fs, f1) + densidad(h, fs, f2)
    for i in range(1, n):
        s += (4 if i % 2 else 2) * densidad(h, fs, f1 + i * paso)
    return s * paso / 3.0


def cruce_termico(h, fs, umbral):
    """Primera frecuencia donde la densidad del modulador supera al umbral."""
    f = 1000.0
    while f < fs / 2:
        if densidad(h, fs, f) > umbral:
            lo, hi = f / 1.02, f
            for _ in range(50):
                mid = 0.5 * (lo + hi)
                if densidad(h, fs, mid) > umbral:
                    hi = mid
                else:
                    lo = mid
            return lo
        f *= 1.02
    return fs / 2


def main():
    termico = 4 * K_BOLTZMANN * TEMP * R_REF / V_FS_RMS ** 2
    print("Referencia termica (1 kOhm, 300 K, 2 V rms): %.1f dB/Hz" % db(termico))
    print("  integrada en 20 kHz: %.1f dB; en 100 kHz: %.1f dB" % (db(termico * 2e4), db(termico * 1e5)))
    print("Modelo lineal TEORICO, max|H| = %.1f. Nada medido.\n" % H_INF)
    cab = "%-8s %-5s %-10s %9s %9s %9s %9s %11s %11s" % (
        "tasa", "orden", "ceros", "0-20k", "20-50k", "50-100k", "0-100k", "cruce_term", "cruce_+10dB")
    print(cab)
    print("-" * len(cab))
    for nombre, mult in TASAS:
        fs = 44100.0 * mult
        for orden in (5, 7, 9):
            for etiqueta, banda in (("continua", None), ("opt20k", 20e3), ("opt50k", 50e3), ("opt100k", 100e3)):
                if banda is not None and banda > fs / 16:
                    continue
                h = disenar(orden, ceros(orden, fs, banda))
                r20 = ruido_banda(h, fs, 0.0, 20e3)
                r50 = ruido_banda(h, fs, 20e3, 50e3)
                r100 = ruido_banda(h, fs, 50e3, 100e3)
                cx = cruce_termico(h, fs, termico)
                cx10 = cruce_termico(h, fs, termico * 10)
                print("%-8s %-5d %-10s %9.1f %9.1f %9.1f %9.1f %9.1fk %9.1fk" % (
                    nombre, orden, etiqueta, db(r20), db(r50), db(r100), db(r20 + r50 + r100),
                    cx / 1e3, cx10 / 1e3))
        print()


if __name__ == "__main__":
    main()
