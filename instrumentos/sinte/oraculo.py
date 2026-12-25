#!/usr/bin/env python3
"""Oraculo INDEPENDIENTE del sinte digital (docs/28). Python decimal a 70 digitos, solo biblioteca estandar.
No usa las formas cerradas del programa: la sierra es la serie sum rho^(n-1) sin(2 pi n x) / n sumada parcial por parcial
(no el atan2), el pulso es la resta de dos de esas series, y la fase es la integral de la frecuencia por Gauss-Legendre propio.
Los parametros que el programa lee como numeros de 53 bits (brillo, ancho, sostenido, posicion, abrir) se toman con el valor
exacto de ese double, igual que el programa.
Escribe tests/data/oraculo_sinte.txt (n Lhi Llo Rhi Rlo, instante n/44100 s) para tests/data/oraculo_sinte.nava.
Uso (desde la raiz): python3 -I instrumentos/sinte/oraculo.py"""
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

def fase(tau, f, L, fd, cents, nu, R):
    dmax = exp_d(D(cents) / 1200 * D(2).ln()) - 1 if cents else D(0)
    def F(s):
        B = fd + (f - fd) * s / L if (L and s < L) else f
        dl = dmax * s / R if (R and s < R) else dmax
        sn, _ = sincos_cycles(D(nu) * s)
        return B * (1 + dl * sn)
    cortes = sorted({x for x in (L, R) if x and 0 < x < tau})
    pts = [D(0)] + cortes + [tau]
    return sum(integra(F, pts[i], pts[i + 1], 16, NOD) for i in range(len(pts) - 1))

def sierra(x, rho):
    # the series summed partial by partial: sum rho^(n-1) sin(2 pi n x) / n (sin(n a) by the three-term recurrence)
    s1, c1 = sincos_cycles(x)
    if rho == 0: return s1
    tot = D(0); sp, sn = D(0), s1; n = 1; pw = D(1)
    while pw / n > D(10) ** -54:
        tot += pw * sn / n
        sp, sn = sn, 2 * c1 * sn - sp
        pw *= rho; n += 1
    return tot

def env(tau, dur, att, dec, S, rel):
    if tau < dur:
        if tau < att: return tau / att
        if dec and tau < att + dec: return 1 - (1 - S) * (tau - att) / dec
        return S
    if dur < att: su = dur / att
    elif dec and dur < att + dec: su = 1 - (1 - S) * (dur - att) / dec
    else: su = S
    k = 1 - (tau - dur) / rel
    return su * k if k > 0 else D(0)

def nota(t, v):
    tau = t - v['ini']
    if tau < 0 or tau >= v['dur'] + v['rel']: return D(0), D(0)
    e = env(tau, v['dur'], v['att'], v['dec'], v['S'], v['rel'])
    Phi = fase(tau, v['f'], v['L'], v['fd'], v['cents'], v['nu'], v['R'])
    Tb = v['Tb'] or v['dur']
    rho = v['b0'] + (v['b1'] - v['b0']) * tau / Tb if tau < Tb else v['b1']
    d = v['d0'] + (v['d1'] - v['d0']) * tau / v['dur'] if tau < v['dur'] else v['d1']
    N = v['N']; L = R = D(0)
    g = pow10_20(v['vol']) / D(N).sqrt()
    for k in range(N):
        sp = D(2 * k) / (N - 1) - 1 if N > 1 else D(0)
        m = exp_d(D(v['cents_u']) * sp / 1200 * D(2).ln()) if N > 1 else D(1)
        x = m * Phi + D(k) / N
        if v['onda'] == 'seno': w, _ = sincos_cycles(x)
        elif v['onda'] == 'sierra': w = sierra(x, rho)
        else: w = (sierra(x, rho) - sierra(x - d, rho)) / 2
        pos = D(min(max(float(v['pos']) + float(v['abrir']) * float(sp), -1.0), 1.0))   # computed in double, like the program
        c, s = pan(pos)
        L += g * e * w * c; R += g * e * w * s
    if v['sub'] is not None:
        w, _ = sincos_cycles(Phi / 2)
        c, s = pan(D(v['pos']))
        gs = pow10_20(D(v['vol']) + D(v['sub']))
        L += gs * e * w * c; R += gs * e * w * s
    return L, R

base = dict(L=D(0), fd=D(0), cents=0, nu=5.5, R=D(0), Tb=D(0), d0=D(0.5), d1=D(0.5), N=1, cents_u=0, abrir=0, sub=None, dec=D(0), S=D(1))
voces = [
    dict(base, ini=D(0), dur=frac('1/2'), f=D(440), onda='sierra', N=3, cents_u=12, abrir=D(0.5), b0=D(0.3), b1=D(0.9), Tb=frac('1/5'),
         L=frac('1/10'), fd=D(330), cents=15, nu=D(5.5), R=frac('1/5'), sub=-6, att=frac('1/50'), dec=frac('1/10'), S=D(0.6),
         rel=frac('1/10'), vol=-9, pos=D(-0.2)),
    dict(base, ini=frac('1/4'), dur=frac('3/10'), f=frac('1309/3'), onda='pulso', d0=D(0.5), d1=D(0.1), b0=D(0.95), b1=D(0.95),
         att=frac('1/100'), rel=frac('1/20'), vol=-12, pos=D(0.5)),
    dict(base, ini=frac('1/10'), dur=frac('1/5'), f=D(55), onda='seno', b0=D(0.7), b1=D(0.7), att=frac('1/20'), dec=frac('1/20'),
         S=D(0.5), rel=frac('1/5'), vol=-6, pos=D(0)),
]
for v in voces:
    if v['fd'] == 0: v['fd'] = v['f']
tiempos = [0.004, 0.015, 0.03, 0.06, 0.1, 0.13, 0.2, 0.22, 0.26, 0.3, 0.35, 0.42, 0.5, 0.53, 0.56, 0.59]
with open('tests/data/oraculo_sinte.txt', 'w') as out:
    out.write('# n Lhi Llo Rhi Rlo  (instrumentos/sinte/oraculo.py, decimal 70 digitos)\n')
    for tt in tiempos:
        n = round(tt * FS); t = D(n) / FS
        L = R = D(0)
        for v in voces:
            l, r = nota(t, v); L += l; R += r
        out.write('%d %r %r %r %r\n' % ((n,) + dd(L) + dd(R)))
print('oraculo del sinte: %d valores' % len(tiempos))
