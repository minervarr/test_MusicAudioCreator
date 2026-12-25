#!/usr/bin/env python3
"""Entrada por integral exacta (docs/16, 4.1 y etapa E3). Solo biblioteca estandar.

Para el bit n (centrado en t_n = n/fs) la entrada del lazo es

    u_n = integral x(t_n + tau) K_k(tau) d tau

con K_1 = promedio sobre el intervalo del bit (rectangulo de ancho T, area 1)
y K_k = K_1 convolucionado k veces consigo mismo (B-spline cardinal de orden k,
ancho kT, polinomico por tramos). Su respuesta en frecuencia es sinc^k(fT).
k = 0 es el PUNTO (evaluar x en t_n): es muestrear, y se deja para comparar.

Clase A (suma de senos): forma cerrada, u_n = A sinc(fT)^k sin(2 pi f t_n + phi).
Clase B (banda infinita, p. ej. tanh(g sierra)): cuadratura de Gauss-Legendre
adaptativa por tramo del nucleo, partiendo en los saltos de x; el error se
estima comparando 4 y 8 nodos y se subdivide hasta la tolerancia declarada.

Uso:
    python3 -I tools/modulador/integral.py e3
"""
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir                      # noqa: E402
import modular as mod             # noqa: E402
import teoria_ntf as teo          # noqa: E402

TOLERANCIA = 1e-13                # relativa, de la cuadratura (declarada)
PROF_MAX = 14
SIN_CONVERGER = [0]               # cuantas veces se llego a PROF_MAX sin cumplir la tolerancia


# ------------------------------------------------------------ nucleo ---------
def _comb(n, k):
    return math.comb(n, k)


def bspline(k, x):
    """B-spline cardinal de orden k (soporte [0, k], area 1)."""
    if x <= 0.0 or x >= k:
        return 0.0
    suma = 0.0
    for j in range(k + 1):
        d = x - j
        if d <= 0.0:
            break
        suma += (-1) ** j * _comb(k, j) * d ** (k - 1)
    return suma / math.factorial(k - 1)


def sinc(x):
    return 1.0 if x == 0.0 else math.sin(math.pi * x) / (math.pi * x)


# ----------------------------------------------------------- clase A ---------
def entrada_clase_a(componentes, k, fs, nseg, nbits):
    """componentes = [(amplitud, ciclos_por_nseg, fase)]; frecuencias coherentes.

    Forma cerrada. La fase se reduce con enteros (exacto).
    """
    fac = [(a * (sinc(c * fs / nseg / fs) ** k if k else 1.0), c, ph) for a, c, ph in componentes]
    return [sum(a * math.sin(2 * math.pi * ((c * i) % nseg) / nseg + ph) for a, c, ph in fac)
            for i in range(nbits)]


# ----------------------------------------------------------- clase B ---------
def _gauss_legendre(m):
    xs = teo.legendre_raices(m)
    ws = []
    for x in xs:
        p0, p1 = 1.0, x
        for k in range(2, m + 1):
            p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
        dp = m * (x * p1 - p0) / (x * x - 1.0)
        ws.append(2.0 / ((1.0 - x * x) * dp * dp))
    return xs, ws


_GL4 = _gauss_legendre(4)
_GL8 = _gauss_legendre(8)


def _gl(f, a, b, gl):
    xs, ws = gl
    c, h = 0.5 * (a + b), 0.5 * (b - a)
    return h * sum(w * f(c + h * x) for x, w in zip(xs, ws))


def integrar(f, a, b, tol=TOLERANCIA, prof=0):
    """Gauss-Legendre adaptativo en [a, b] (f suave dentro)."""
    i4 = _gl(f, a, b, _GL4)
    i8 = _gl(f, a, b, _GL8)
    if abs(i8 - i4) <= tol * max(1.0, abs(i8)):
        return i8
    if prof >= PROF_MAX:
        SIN_CONVERGER[0] += 1
        return i8
    m = 0.5 * (a + b)
    return integrar(f, a, m, tol, prof + 1) + integrar(f, m, b, tol, prof + 1)


def sierra_tanh(c, nseg, g):
    """Devuelve (x, saltos): x(i, th) = tanh(g (2 frac(fase) - 1)) con fase = (c i + c th)/nseg.

    th = desplazamiento en bits desde t_i. saltos(i, a, b) = posiciones th en (a, b) de los saltos.
    """
    def x(i, th):
        ph = (((c * i) % nseg) + c * th) / nseg
        ph -= math.floor(ph)
        return math.tanh(g * (2.0 * ph - 1.0))

    def saltos(i, a, b):
        base = (c * i) % nseg
        lo = math.ceil((a * c + base) / nseg - 1e-12)
        hi = math.floor((b * c + base) / nseg + 1e-12)
        out = []
        for m in range(lo, hi + 1):
            th = (m * nseg - base) / c
            if a < th < b:
                out.append(th)
        return out
    return x, saltos


def entrada_clase_b(c, nseg, g, k, nbits):
    """u_n de tanh(g sierra) con nucleo de orden k (k = 0 es el punto)."""
    x, saltos = sierra_tanh(c, nseg, g)
    if k == 0:
        return [x(i, 0.0) for i in range(nbits)]
    u = []
    for i in range(nbits):
        total = 0.0
        for j in range(k):                               # un tramo polinomico del nucleo
            a, b = -k / 2.0 + j, -k / 2.0 + j + 1.0
            cortes = [a] + saltos(i, a, b) + [b]

            def f(th, i=i):
                return x(i, th) * bspline(k, th + k / 2.0)
            for p in range(len(cortes) - 1):
                total += integrar(f, cortes[p], cortes[p + 1])
        u.append(total)
    return u


def exacto_k1(c, nseg, g, i):
    """Promedio exacto (k = 1) de tanh(g sierra) sobre el bit i, en forma cerrada.

    En un tramo sin salto la fase sube con pendiente c/nseg por bit y
    integral tanh(g (2 ph - 1)) d th = ln cosh(g (2 ph - 1)) * nseg / (2 g c).
    """
    x, saltos = sierra_tanh(c, nseg, g)
    cortes = [-0.5] + saltos(i, -0.5, 0.5) + [0.5]
    total = 0.0
    for p in range(len(cortes) - 1):
        a, b = cortes[p], cortes[p + 1]
        pa = ((((c * i) % nseg) + c * a) / nseg)
        pb = ((((c * i) % nseg) + c * b) / nseg)
        # la fase de este tramo es pa..pb sin cruzar enteros: reducir juntos
        fl = math.floor(0.5 * (pa + pb))
        la = g * (2.0 * (pa - fl) - 1.0)
        lb = g * (2.0 * (pb - fl) - 1.0)
        total += (math.log(math.cosh(lb)) - math.log(math.cosh(la))) * nseg / (2.0 * g * c)
    return total


def validar_cuadratura(mult=64):
    """La cuadratura del nucleo B-spline (k = 1, 2, 3) frente a la forma cerrada A sinc^k sin(...)
    sobre un seno: NO usa el factor sinc dentro de la cuadratura (a diferencia de entrada_clase_a)."""
    fs, nseg, _, _ = mod.parametros_medida(mult)
    peor = {}
    for c in (13, int(round((fs - 10e3) * nseg / fs)) | 1):
        f = c * fs / nseg
        for k in (1, 2, 3):
            err = 0.0
            for i in range(0, 3000, 7):
                total = 0.0
                for j in range(k):
                    a, b = -k / 2.0 + j, -k / 2.0 + j + 1.0
                    total += integrar(lambda th, i=i: math.sin(2 * math.pi * (((c * i) % nseg) + c * th) / nseg)
                                      * bspline(k, th + k / 2.0), a, b)
                esperado = sinc(f / fs) ** k * math.sin(2 * math.pi * ((c * i) % nseg) / nseg)
                err = max(err, abs(total - esperado))
            peor[(c, k)] = err
    return peor


# ------------------------------------------------------------------ E3 -------
def _alias_a(args):
    """Clase A: seno de 1 kHz + interferente en fs-10 kHz; nivel del alias a 10 kHz."""
    mult, k = args
    fs, nseg, nbits, ciclos = mod.parametros_medida(mult)
    cint = int(round((fs - 10e3) * nseg / fs))
    if cint % 2 == 0:
        cint += 1                                       # impar: no coincide con el tono ni con DC
    f_int = cint * fs / nseg
    f_alias = fs - f_int                                # frecuencia a la que se repliega (>0)
    amp1, amp2 = 0.2, 0.2
    u = entrada_clase_a([(amp1, ciclos, 0.0), (amp2, cint, 0.0)], k, fs, nseg, nbits)
    esp = medir.Espectro(u, fs, nseg)
    r = esp.radio_tono()
    f_ton = ciclos * fs / nseg
    ref = amp2 * amp2 / 2 / medir.P_SENO
    res = {
        "mult": mult, "k": k, "f_alias": f_alias,
        "tono_db": medir.db(esp.potencia_tono(f_ton, r) / (amp1 * amp1 / 2 / medir.P_SENO)),
        "alias_u_db": medir.db(esp.potencia_tono(f_alias, r) / ref),
        "alias_esperado_db": 20.0 * k * math.log10(abs(sinc(f_int / fs))) if k else 0.0,
    }
    # a traves del modulador (orden 7, ceros optimizados a 20k en DSD64/128, 100k mas arriba)
    a, b, _ = mod.disenar_lazo(7, fs, mod._banda_por_tasa(mult))
    bits, inest, _ = mod.modular(u, a, b)
    if inest is None:
        eb = medir.Espectro(bits, fs, nseg)
        res["alias_bits_db"] = medir.db(eb.potencia_tono(f_alias, r) / ref)
        res["suelo_bits_db"] = medir.db(eb.potencia_banda(0.0, 20e3, (f_ton, f_alias), r)
                                        * (2 * r + 1) / (20e3 / eb.df) / ref)
    else:
        res["alias_bits_db"] = None
    return res


def _banda_b(args):
    """Clase B: tanh(g sierra): potencia en 0-20k fuera de los armonicos legitimos."""
    mult, k, nbits_cap = args
    fs, nseg, nbits, _ = mod.parametros_medida(mult)
    nbits = min(nbits, nbits_cap)
    c = 61
    g = 4.0
    u = entrada_clase_b(c, nseg, g, k, nbits)
    esp = medir.Espectro(u, fs, nseg)
    r = esp.radio_tono()
    f0 = c * fs / nseg
    armonicos = [m * f0 for m in range(1, int(20e3 / f0) + 1)]
    res = {"mult": mult, "k": k, "f0": f0, "nbits": nbits,
           "fuera_armonicos_db": medir.db(esp.potencia_banda(0.0, 20e3, armonicos, r))}
    return res


def e3():
    mult = 64
    print("# E3 MEDIDO en DSD64: seno ~1,1 kHz (0,2) + interferente (0,2) en fs-10 kHz (clase A)")
    print("# alias_u = nivel en la banda de audio de lo replegado (dB re el interferente), medido sobre u_n")
    print("# alias_bits = igual, medido sobre los bits del modulador (orden 7); suelo_bits = ruido local")
    print("%-3s %12s %12s %14s %14s %14s" % ("k", "tono_dB", "alias_u", "esperado(sinc^k)", "alias_bits", "suelo_bits"))
    with ProcessPoolExecutor() as ex:
        for r in ex.map(_alias_a, [(mult, k) for k in (0, 1, 2, 3)]):
            esp = r["alias_esperado_db"]
            print("%-3d %12.6f %12.2f %14.2f %14s %14s" % (
                r["k"], r["tono_db"], r["alias_u_db"], esp,
                "%.2f" % r["alias_bits_db"] if r["alias_bits_db"] is not None else "INESTABLE",
                "%.1f" % r["suelo_bits_db"] if r["alias_bits_db"] is not None else "-"))
    print("# tono_dB = nivel del tono de 1 kHz respecto de su valor ideal: la caida sinc^k vale")
    print("#   -20 k log10(sinc(1 kHz/fs)) = %.6f dB por cada k (compensable: se conoce la frecuencia)" % (
        -20 * math.log10(sinc(1000.0 / (44100.0 * mult)))))

    print()
    print("# validacion NO circular de la cuadratura B-spline (k=1,2,3) contra A sinc^k sin(...) sobre un seno:")
    for (c, k), err in sorted(validar_cuadratura(mult).items()):
        print("#   %d ciclos/segmento, k=%d: error maximo %.2e" % (c, k, err))
    fs, nseg, nbits, _ = mod.parametros_medida(mult)
    # validacion de la cuadratura contra la forma cerrada (k = 1)
    peor = 0.0
    c, g = 61, 4.0
    x, saltos = sierra_tanh(c, nseg, g)
    u1 = entrada_clase_b(c, nseg, g, 1, 4000)
    for i in range(4000):
        peor = max(peor, abs(u1[i] - exacto_k1(c, nseg, g, i)))
    # y un bit que contiene un salto
    con_salto = [i for i in range(4000) if saltos(i, -0.5, 0.5)]
    print("# cuadratura (k=1) frente a forma cerrada: error maximo %.2e en 4000 bits (%d con salto dentro), tolerancia %.0e" % (
        peor, len(con_salto), TOLERANCIA))
    print("# E3 MEDIDO en DSD64, clase B: tanh(4 sierra), sierra de %.1f Hz; potencia en 0-20 kHz FUERA de los armonicos" % (c * fs / nseg))
    print("# (replegado de los armonicos sobre fs/2), dB re un seno unidad, %d bits" % (1 << 18))
    with ProcessPoolExecutor() as ex:
        for r in ex.map(_banda_b, [(mult, k, 1 << 18) for k in (0, 1, 2, 3)]):
            print("k=%d  fuera_armonicos = %.1f dB" % (r["k"], r["fuera_armonicos_db"]))
    print("# cuadratura que llego a la profundidad maxima sin cumplir la tolerancia (en este proceso): %d veces" % SIN_CONVERGER[0])


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "e3":
        e3()
    else:
        print(__doc__)
        raise SystemExit(2)
