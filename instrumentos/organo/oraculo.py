#!/usr/bin/env python3
"""Oraculo INDEPENDIENTE del organo digital (docs/26). Python decimal a 70 digitos, solo biblioteca estandar.
No usa las formas cerradas del programa: suma la serie de cada registro parcial por parcial hasta que el resto
queda bajo 1e-50. Escribe tests/data/oraculo_organo.txt: n Lhi Llo Rhi Rlo (instante n/44100 s) para
tests/data/oraculo_organo.nava. Uso (desde la raiz): python3 -I instrumentos/organo/oraculo.py"""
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
def serie(rho, phi_c, impares):
    # norma * sum rho^(n-1) sin(n phi)  o  norma * sum rho^n sin((2n+1) phi)
    tot = D(0); n = 1; p = D(1)
    while p > D(10) ** -55:
        k = (2 * n - 1) if impares else n
        s, _ = sincos_cycles(phi_c * k)
        tot += p * s; p *= rho; n += 1
    return (1 - rho * rho).sqrt() * tot

def voz(t, ini, dur, f, vol, pos, att, rel, regs, caja):
    tau = t - ini
    if tau < 0 or tau >= dur + rel: return D(0), D(0)
    if tau < dur: e = tau / att if (att > 0 and tau < att) else D(1)
    else: e = 1 - (tau - dur) / rel
    # the box as the polyline through the points of its stretches (docs/26): flat before the first point and after the
    # last one, straight between any two consecutive points (inside a stretch and across a gap alike)
    pts = []
    for (a, b, a0, a1) in sorted(caja):
        pts += [(a, a0), (b, a1)]
    if not pts: cj = D(1)
    elif t <= pts[0][0]: cj = pts[0][1]
    elif t >= pts[-1][0]: cj = pts[-1][1]
    else:
        for (ta, va), (tb, vb) in zip(pts, pts[1:]):
            if ta <= t < tb:
                cj = va + (vb - va) * (t - ta) / (tb - ta); break
    u = tau / dur if tau < dur else D(1)
    x = D(0)
    for (m, rho, impares, l0, l1) in regs:
        lv = l0 + (l1 - l0) * u
        if lv == 0: continue
        x += lv * serie(rho, f * m * tau, impares)
    x *= e * cj * pow10_20(vol)
    c, s = pan(pos)
    return x * c, x * s

caja = [(frac('1/8'), frac('3/8'), pow10_20(-12), D(1)), (frac('1/2'), frac('9/16'), pow10_20(-6), pow10_20(-3))]
v1 = (D(0), frac('1/2'), D(440), -6, D(-0.3), frac('1/20'), frac('1/10'),
      [(D(1), D(0.6), False, D(1), D(1)),
       (D(2), D(0.3), False, pow10_20(-6), pow10_20(-20)),
       (frac('1/2'), D(0.5), True, D(0), D(1)),
       (D(3), D(0.7), False, pow10_20(-12), pow10_20(-12))])
v2 = (frac('1/4'), frac('3/10'), frac('1309/3'), -9, D(0.5), frac('1/50'), frac('1/20'),
      [(D(1), D(0.85), False, D(1), D(1)), (D(32), D(0.3), False, pow10_20(-3), pow10_20(-3))])
tiempos = [0.004, 0.01, 0.03, 0.05, 0.1, 0.13, 0.2, 0.26, 0.3, 0.37, 0.45, 0.5, 0.52, 0.56, 0.59]
with open('tests/data/oraculo_organo.txt', 'w') as out:
    out.write('# n Lhi Llo Rhi Rlo  (instrumentos/organo/oraculo.py, decimal 70 digitos)\n')
    for tt in tiempos:
        n = round(tt * FS); t = D(n) / FS
        L = R = D(0)
        for v in (v1, v2):
            l, r = voz(t, *v, caja); L += l; R += r
        out.write('%d %r %r %r %r\n' % ((n,) + dd(L) + dd(R)))
print('oraculo del organo: %d valores' % len(tiempos))
