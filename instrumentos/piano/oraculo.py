#!/usr/bin/env python3
"""Oraculo INDEPENDIENTE del piano digital (docs/26). Python decimal a 70 digitos, solo biblioteca estandar.
No usa las formas cerradas del programa: cada parcial con su propia exponencial (tasa r_k (0.85 + 0.15 n)) sumado uno
a uno; el apagador D integrado por Gauss-Legendre propio sobre los pedales; el halo H = 4 * integral e^{-4(t-s)} p(s) ds
por cuadratura. Escribe tests/data/oraculo_piano.txt (n Lhi Llo Rhi Rlo, instante n/44100 s) para
tests/data/oraculo_piano.nava. Uso (desde la raiz): python3 -I instrumentos/piano/oraculo.py"""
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

import math
FS = 44100
NOD = gauss_legendre(30)
LN1000 = 3 * D(10).ln()

def trapecio(a, b, su, ba, d):
    return [(a, a + su, D(0), d), (a + su, b - ba, d, d), (b - ba, b, d, D(0))]
def valor(pzs, s):
    for (a, b, v0, v1) in pzs:
        if a < b and a <= s < b: return v0 + (v1 - v0) * (s - a) / (b - a)
    return D(0)
def cortes(pzs): return sorted({x for (a, b, _, _) in pzs for x in (a, b)})

der = trapecio(frac('3/20'), frac('1/2'), frac('1/20'), frac('1/10'), D(0.9))      # 100..1000 Hz
ton = trapecio(frac('1/20'), frac('7/20'), frac('1/40'), D(0), D(1))
sua = trapecio(D(0), frac('1/5'), D(0), D(0), D(0.5))

def integral_trozos(f, a, b, bps):
    pts = [a] + sorted({x for x in bps if a < x < b}) + [b]
    return sum(integra(f, pts[i], pts[i + 1], 4, NOD) for i in range(len(pts) - 1))

def T_natural(f):
    q = 261.6256 / float(f)                    # the program: double division, correctly rounded pow, double product
    p = float(D(q) ** D(0.7))
    return D(15.0 * p)

def voz(t, ini, dur, f, v, vol, pos, caida, apag, captura):
    tau = t - ini
    if tau < 0: return D(0), D(0)
    fd = float(f)
    p_pz = der if 100 <= fd <= 1000 else []
    q_pz = ton if captura else []
    u0 = valor(sua, ini)
    rho0 = (D(0.35) + D(0.5) * v) * (1 - D(0.25) * u0)
    g0 = pow10_20(vol) * v * (1 - D(0.3) * u0)
    norma = (1 - rho0 * rho0).sqrt()
    T = D(caida) if caida else T_natural(f)
    r = LN1000 / T
    d = LN1000 / D(apag)
    ts = ini + dur
    if tau < dur: Dm = D(1)
    else:
        bps = cortes(p_pz) + cortes(q_pz)
        I = integral_trozos(lambda s: (1 - valor(p_pz, s)) * (1 - valor(q_pz, s)), ts, t, bps)
        Dm = exp_d(-d * I)
    H = 4 * integral_trozos(lambda s: exp_d(-4 * (t - s)) * valor(p_pz, s), ini, t, cortes(p_pz)) if t > ini else D(0)
    phi = f * tau
    cuerda = D(0)
    for (rk, w) in ((5 * r, D(0.6)), (r, D(0.4))):
        n = 1; term = D(1)
        while True:
            a = rho0 ** n * exp_d(-rk * (frac('17/20') + frac('3/20') * n) * tau)
            if a < D(10) ** -50: break
            s, _ = sincos_cycles(phi * n)
            cuerda += w * a * s / rho0
            n += 1
    halo = D(0)
    n = 1
    while True:
        a = (D(0.8) * rho0) ** n * exp_d(-r * (frac('17/20') + frac('3/20') * n) * tau)
        if a < D(10) ** -50: break
        _, c = sincos_cycles(phi * n)
        halo += a * c / rho0
        n += 1
    ch = D('0.25') * (PI * PI / 6 - 1)
    x = g0 * norma * Dm * (cuerda + ch * H * halo)
    c, s = pan(pos)
    return x * c, x * s

voces = [
    (D(0), frac('1/5'), D(220), D(0.8), -6, D(-0.4), 0, 0.12, True),
    (frac('1/10'), frac('1/10'), frac('1661/5'), D(0.5), -12, D(0.6), 3.0, 0.1, False),
    (frac('3/10'), frac('1/20'), D(55), D(1), -12, D(0), 0, 0.2, False),
]
tiempos = [0.001, 0.02, 0.06, 0.1, 0.12, 0.17, 0.2, 0.23, 0.3, 0.33, 0.36, 0.41, 0.48, 0.52, 0.6, 0.7]
with open('tests/data/oraculo_piano.txt', 'w') as out:
    out.write('# n Lhi Llo Rhi Rlo  (instrumentos/piano/oraculo.py, decimal 70 digitos)\n')
    for tt in tiempos:
        n = round(tt * FS); t = D(n) / FS
        L = R = D(0)
        for v in voces:
            l, r = voz(t, *v); L += l; R += r
        out.write('%d %r %r %r %r\n' % ((n,) + dd(L) + dd(R)))
print('oraculo del piano: %d valores' % len(tiempos))
