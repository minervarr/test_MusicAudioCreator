#!/usr/bin/env python3
"""Oraculo INDEPENDIENTE de la viola digital (docs/26). Python decimal a 70 digitos, solo biblioteca estandar.
No usa las formas cerradas del programa: la fase es la integral de la frecuencia por Gauss-Legendre propio (no la
primitiva cerrada) y la onda es la serie sum rho^(n-1) sin(n phi) / n sumada parcial por parcial (no el atan2).
Escribe tests/data/oraculo_viola.txt (n Lhi Llo Rhi Rlo, instante n/44100 s) para tests/data/oraculo_viola.nava.
Uso (desde la raiz): python3 -I instrumentos/viola/oraculo.py"""
# ---- decimal math (own copy in each oracle: nothing shared between instruments)
from decimal import Decimal as D, getcontext
getcontext().prec = 70
def pi_d():
    getcontext().prec += 4
    three = D(3); lasts, t, s, n, na, d, da = 0, three, 3, 1, 0, 0, 24
    while s != lasts:
        lasts = s; n, na = n + na, na + 8; d, da = d + da, da + 32; t = (t * n) / d; s += t
    getcontext().prec -= 4
    return +s
PI = pi_d()
def exp_d(x):
    x = D(x); k = 0
    while abs(x) > 1: x /= 2; k += 1
    s = t = D(1); n = 1
    while True:
        t = t * x / n; n += 1
        if abs(t) < D(10) ** -75: break
        s += t
    for _ in range(k): s = s * s
    return s
def ln_d(x):
    x = D(x); y = D(float(x)).ln() if False else x.ln()
    return y
def sincos_cycles(c):
    c = D(c); c = c - (c // 1)
    a = 2 * PI * c
    if a > PI: a -= 2 * PI
    s = t = a; n = 1
    while True:
        t = -t * a * a / ((2 * n) * (2 * n + 1)); n += 1
        if abs(t) < D(10) ** -75: break
        s += t
    co = t = D(1); n = 1
    while True:
        t = -t * a * a / ((2 * n - 1) * (2 * n)); n += 1
        if abs(t) < D(10) ** -75: break
        co += t
    return s, co
def pow10_20(db): return exp_d(D(db) / 20 * D(10).ln())
def dd(v):
    hi = float(v); lo = float(v - D(hi)); return hi, lo
def frac(s):
    if '/' in s: a, b = s.split('/'); return D(int(a)) / D(int(b))
    return D(s)
def gauss_legendre(n):
    xs, ws = [], []
    import math
    for i in range(1, n + 1):
        x = D(math.cos(math.pi * (i - 0.25) / (n + 0.5)))
        for _ in range(100):
            p0, p1 = D(1), x
            for k in range(2, n + 1): p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1)
            dx = p1 / dp; x -= dx
            if abs(dx) < D(10) ** -66: break
        p0, p1 = D(1), x
        for k in range(2, n + 1): p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
        dp = n * (x * p1 - p0) / (x * x - 1)
        xs.append(x); ws.append(D(2) / ((1 - x * x) * dp * dp))
    return xs, ws
def integra(f, a, b, piezas=8, nodos=None):
    xs, ws = nodos
    tot = D(0); h = (b - a) / piezas
    for k in range(piezas):
        c = a + h * k + h / 2
        for x, w in zip(xs, ws): tot += h / 2 * w * f(c + h / 2 * x)
    return tot
def pan(pos):
    s, c = sincos_cycles((D(pos) + 1) / 8); return c, s

FS = 44100
NOD = gauss_legendre(30)

def voz(t, ini, dur, f, p0, p1, a0, a1, cents, nu, R, L, fd, att, rel, pos, vol):
    tau = t - ini
    if tau < 0 or tau >= dur + rel: return D(0), D(0)
    if tau < dur: e = tau / att if (att > 0 and tau < att) else D(1)
    else: e = 1 - (tau - dur) / rel
    u = tau / dur if tau < dur else D(1)
    p = p0 + (p1 - p0) * u; a = a0 + (a1 - a0) * u
    rho = D(0.3) + D(0.6) * p
    dmax = exp_d(D(cents) / 1200 * D(2).ln()) - 1 if cents else D(0)
    def F(s):
        B = fd + (f - fd) * s / L if (L and s < L) else f
        dl = dmax * s / R if (R and s < R) else dmax
        sn, _ = sincos_cycles(D(nu) * s)
        return B * (1 + dl * sn)
    cortes = sorted({x for x in (L, R) if x and 0 < x < tau})
    pts = [D(0)] + cortes + [tau]
    Phi = sum(integra(F, pts[i], pts[i + 1], 16, NOD) for i in range(len(pts) - 1))
    tot = D(0); n = 1; pw = D(1)
    while pw / n > D(10) ** -52:
        s, _ = sincos_cycles(Phi * n)
        tot += pw * s / n; pw *= rho; n += 1
    x = tot * e * a * pow10_20(vol)
    c, s = pan(pos)
    return x * c, x * s

voces = [
    (D(0), frac('1/2'), D(440), D(0.4), D(0.9), D(0.5), D(1), 20.0, 5.5, frac('1/5'), frac('1/10'), D(392), frac('1/20'), frac('1/10'), D(-0.5), -6),
    (frac('1/5'), frac('3/10'), D(110), D(1), D(1), D(1), D(1), 10.0, 5.5, D(0), D(0), D(110), frac('1/20'), frac('3/25'), D(0), -12),
]
tiempos = [0.004, 0.02, 0.05, 0.08, 0.1, 0.15, 0.2, 0.21, 0.27, 0.33, 0.4, 0.49, 0.5, 0.55, 0.6, 0.615]
with open('tests/data/oraculo_viola.txt', 'w') as out:
    out.write('# n Lhi Llo Rhi Rlo  (instrumentos/viola/oraculo.py, decimal 70 digitos)\n')
    for tt in tiempos:
        n = round(tt * FS); t = D(n) / FS
        L = R = D(0)
        for v in voces:
            l, r = voz(t, *v); L += l; R += r
        out.write('%d %r %r %r %r\n' % ((n,) + dd(L) + dd(R)))
print('oraculo de la viola: %d valores' % len(tiempos))
