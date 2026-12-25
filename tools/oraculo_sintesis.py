#!/usr/bin/env python3 -I
"""Oraculo independiente de la sintesis continua en doble-doble (docs/20, seccion "doble-doble").

Calcula, con `decimal` a 90 digitos (solo biblioteca estandar de Python), la funcion de la sintesis continua en n nucleo 0
para unos tonos de prueba y escribe:
  tests/data/oraculo_sintesis.nava   los tonos (el test de C++ los lee)
  tests/data/oraculo_sintesis.txt    cuadro n, izquierda y derecha como pares (alto, bajo) de doubles en hexadecimal

Es INDEPENDIENTE del codigo de C++: otro lenguaje, otra aritmetica, y la integral de la fase del vibrato se hace con
cuadratura de Gauss-Legendre compuesta (nodos propios por Newton), no con los paneles de Chebyshev del programa.
Definicion que implementa (la misma de src/synthesis.cc, con los parametros del documento tomados como exactos):
  x(t) = gan(t) * env(t) * 1/sqrt(U) * sum_copias sum_n Im[ c_n H(n f(t)) e^{i 2 pi n Fase_c(t)} ]  (+ sub), por el panorama.
Uso:  python3 -I tools/oraculo_sintesis.py        (tarda unos segundos)
"""
import math
import os
import sys
from decimal import Decimal as D, getcontext, ROUND_FLOOR
from fractions import Fraction as Fr

getcontext().prec = 90
EPS = D(10) ** -88
FS = 44100
BAND = 8000.0   # Hz: banda de la exportacion de prueba (el test usa la misma)

# ---------------------------------------------------------------------------------------------- constantes y funciones
def _atan_inv(n):
    x = D(1) / n; x2 = x * x; term = x; s = x; k = 1
    while abs(term) > EPS:
        term = -term * x2; k += 2; s += term / k
    return s
PI = 16 * _atan_inv(5) - 4 * _atan_inv(239)
TWO_PI = 2 * PI
LN2 = D(2).ln()
LN10 = D(10).ln()
KAPPA = LN2 / 1200   # 2^(cents/1200) = exp(KAPPA * cents)

def floor_d(x):
    return x.to_integral_value(rounding=ROUND_FLOOR)

def sincos2pi(x):
    """(sin 2 pi x, cos 2 pi x), x en vueltas, Taylor tras reducir a [-1/2, 1/2)."""
    x = x - floor_d(x)
    if x >= D("0.5"):
        x -= 1
    a = TWO_PI * x; a2 = a * a
    s = ts = a; c = tc = D(1); k = 1
    while True:
        tc = -tc * a2 / ((2 * k - 1) * (2 * k)); ts = -ts * a2 / ((2 * k) * (2 * k + 1))
        s += ts; c += tc; k += 1
        if abs(ts) < EPS and abs(tc) < EPS:
            return s, c

def frac(x):
    return x - floor_d(x)

def fr(x):   # Fraction -> Decimal
    return D(x.numerator) / D(x.denominator)

def gauss_legendre(n):
    xs, ws = [], []
    for i in range(1, n + 1):
        x = D(math.cos(math.pi * (i - 0.25) / (n + 0.5)))
        for _ in range(8):
            p0, p1 = D(1), x
            for k in range(2, n + 1):
                p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1)
            x -= p1 / dp
        p0, p1 = D(1), x
        for k in range(2, n + 1):
            p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
        dp = n * (x * p1 - p0) / (x * x - 1)
        xs.append(x); ws.append(2 / ((1 - x * x) * dp * dp))
    return xs, ws
GLX, GLW = gauss_legendre(20)

# ---------------------------------------------------------------------------------------------- los tonos de prueba
# (el texto .nava es la fuente unica: el oraculo lo lee con su propio analizador minimo y el test de C++ con el del programa)
NAVA = """NAVA 1
# Tonos de prueba del oraculo de la sintesis en doble-doble. Generado por tools/oraculo_sintesis.py; no editar.
unidad 1
tono inicio=1/3 duracion=2/3 frecuencia=220.5 volumen=-7.25 posicion=0.3
     onda=sierra unison=3 desafinacion=11 sub=0.8 filtro=pasabajos corte=900 resonancia=1.6 curva=corte:1/6,2/5,0.5,1/3:1.5 lfo=tono:5:9 envolvente=1/12,1/8,0.85,1/3
tono inicio=0 duracion=1/2 frecuencia=330 volumen=-12 posicion=-0.5
     onda=cuadrada ancho=0.4 unison=2 desafinacion=7 filtro=pasabanda corte=1500 resonancia=2.5 lfo=ancho:0.3:0.14 lfo=tono:4.4:10 lfo=volumen:3:2 lfo=posicion:2:0.4 envolvente=1/8,1/8,0.85,1/3
tono inicio=1/10 duracion=3/5 frecuencia=165 volumen=-9 posicion=0.8
     onda=triangular filtro=pasaaltos corte=300 resonancia=0.9 curva=tono:1/10,1/5,0.3,1/4:50 lfo=tono:3:12:triangular envolvente=1/20,1/10,0.7,1/5
tono inicio=1 duracion=1/4 frecuencia=440 volumen=-6 posicion=0
     onda=senoidal sub=0.5 envolvente=1/50,1/20,0.8,1/10
tono inicio=1/2 duracion=1/2 frecuencia=147 volumen=-10 posicion=-0.2
     onda=sierra unison=5 desafinacion=23 lfo=tono:6:30:cuadrada lfo=corte:2:0.7:sierra filtro=pasabajos corte=2000 resonancia=3 envolvente=1/30,1/10,0.9,1/6
"""

def parse_rat(s):
    return Fr(s)

def parse_nava(text):
    toks = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if line:
            toks += line.split()
    tones = []
    i = 0
    while i < len(toks):
        w = toks[i]
        if w in ("NAVA",):
            i += 2; continue
        if w == "unidad":
            i += 2; continue
        assert w == "tono", w
        i += 1
        t = dict(start=Fr(0), dur=Fr(1), freq=Fr(440), vol=-6.0, pos=0.0, env=(Fr(0), Fr(0), 1.0, Fr(0)),
                 wave="sine", width=0.5, unison=1, detune=0.0, sub=0.0, filt="none", cutoff=1000.0, res=0.7071, mods=[])
        while i < len(toks) and toks[i] != "tono":
            k, v = toks[i].split("=", 1); i += 1
            if k == "inicio": t["start"] = parse_rat(v)
            elif k == "duracion": t["dur"] = parse_rat(v)
            elif k == "frecuencia": t["freq"] = parse_rat(v)
            elif k == "volumen": t["vol"] = float(v)
            elif k == "posicion": t["pos"] = float(v)
            elif k == "envolvente":
                a, d, s, r = v.split(","); t["env"] = (parse_rat(a), parse_rat(d), float(parse_rat(s)), parse_rat(r))
            elif k == "onda": t["wave"] = {"senoidal": "sine", "sierra": "saw", "cuadrada": "square", "triangular": "tri"}[v]
            elif k == "ancho": t["width"] = float(v)
            elif k == "unison": t["unison"] = int(v)
            elif k == "desafinacion": t["detune"] = float(v)
            elif k == "sub": t["sub"] = float(v)
            elif k == "filtro": t["filt"] = {"pasabajos": "lp", "pasaaltos": "hp", "pasabanda": "bp"}[v]
            elif k == "corte": t["cutoff"] = float(v)
            elif k == "resonancia": t["res"] = float(v)
            elif k == "lfo":
                p = v.split(":")
                shape = {"senoidal": "sine", "triangular": "tri", "cuadrada": "sq", "sierra": "saw"}[p[3]] if len(p) == 4 else "sine"
                t["mods"].append(dict(dest=p[0], lfo=True, freq=float(p[1]), depth=float(p[2]), shape=shape))
            elif k == "curva":
                dest, e, depth = v.split(":")
                a, d, s, r = e.split(",")
                t["mods"].append(dict(dest=dest, lfo=False, env=(parse_rat(a), parse_rat(d), float(parse_rat(s)), parse_rat(r)), depth=float(depth)))
            else:
                raise SystemExit("clave desconocida " + k)
        tones.append(t)
    return tones

# ---------------------------------------------------------------------------------------------- la definicion
def env_level(env, t, dur):
    a, d, sus, r = env
    a, d, r, dur = fr(a), fr(d), fr(r), fr(dur)
    def sp(x):
        if x < a: return x / a if a > 0 else D(1)
        if x < a + d: return 1 - (1 - D(sus)) * ((x - a) / d)
        return D(sus)
    if t < dur: return sp(t)
    if r <= 0: return D(0)
    lvl = sp(dur)
    k = 1 - (t - dur) / r
    return lvl * k if k > 0 else D(0)

def lfo_val(shape, ph):
    if shape == "sine": return sincos2pi(ph)[0]
    p = frac(ph)
    if shape == "tri": return 4 * abs(p - D("0.5")) - 1
    if shape == "sq": return D(1) if p < D("0.5") else D(-1)
    return 2 * p - 1   # saw

def mod_sum(tone, dest, t):
    v = D(0)
    for m in tone["mods"]:
        if m["dest"] != dest: continue
        lv = lfo_val(m["shape"], D(m["freq"]) * t) if m["lfo"] else env_level(m["env"], t, tone["dur"])
        v += D(m["depth"]) * lv
    return v

def pitch_cycles(tone, tau):
    """f0 * integral_0^tau exp(KAPPA * M(x)) dx, cuadratura de Gauss-Legendre compuesta entre las rupturas."""
    f0 = fr(tone["freq"])
    pm = [m for m in tone["mods"] if m["dest"] == "tono"]
    if not pm: return f0 * tau
    cuts = [D(0)]
    fmax = D(0)
    for m in pm:
        if m["lfo"]:
            fmax = max(fmax, D(m["freq"]))
            if m["shape"] != "sine":
                half = D("0.5") / D(m["freq"]); k = 1
                while k * half < tau:
                    cuts.append(k * half); k += 1
        else:
            a, d, _, r = m["env"]
            dur = fr(tone["dur"])
            for x in (min(fr(a), dur), min(fr(a) + fr(d), dur), dur, dur + fr(r)):
                if 0 < x < tau: cuts.append(x)
    cuts.append(tau)
    cuts = sorted(set(cuts))
    total = D(0)
    for lo, hi in zip(cuts, cuts[1:]):
        if hi <= lo: continue
        pieces = max(1, int(math.ceil(float((hi - lo) * fmax * 8)))) if fmax > 0 else max(1, int(math.ceil(float(hi - lo) * 4)))
        h = (hi - lo) / pieces
        for p in range(pieces):
            mid = lo + (p + D("0.5")) * h; hw = h / 2
            s = D(0)
            for x, w in zip(GLX, GLW):
                s += w * (KAPPA * mod_sum(tone, "tono", mid + hw * x)).exp()
            total += hw * s
    return f0 * total

def response(kind, w, w0, q):
    if kind == "none": return D(1), D(0)
    dr = w0 * w0 - w * w; di = w * w0 / q
    m2 = dr * dr + di * di
    if kind == "lp": nr, ni = w0 * w0, D(0)
    elif kind == "hp": nr, ni = -(w * w), D(0)
    else: nr, ni = D(0), w * w0 / q
    return (nr * dr + ni * di) / m2, (ni * dr - nr * di) / m2   # (nr + i ni) / (dr + i di)

def osc(tone, tau, e):
    f0 = fr(tone["freq"])
    pm = any(m["dest"] == "tono" for m in tone["mods"])
    pr = (KAPPA * mod_sum(tone, "tono", tau)).exp() if pm else D(1)
    fc = D(tone["cutoff"])
    if any(m["dest"] == "corte" for m in tone["mods"]): fc = fc * (LN2 * mod_sum(tone, "corte", tau)).exp()
    fc = min(max(fc, D(5)), D(10) ** 9)
    w0 = TWO_PI * fc; q = D(max(tone["res"], 0.5))
    width = D(tone["width"])
    if any(m["dest"] == "ancho" for m in tone["mods"]):
        width = min(max(width + mod_sum(tone, "ancho", tau), D("0.05")), D("0.95"))
    phase0 = pitch_cycles(tone, tau)
    U = max(1, tone["unison"])
    golden = (D(5).sqrt() - 1) / 2
    def coef(f):
        hr, hi = response(tone["filt"], TWO_PI * f, w0, q)
        return hr * e, hi * e
    total = D(0)
    for c in range(U):
        cents = D(0) if U == 1 else -D(tone["detune"]) + 2 * D(tone["detune"]) * c / (U - 1)
        ratio = (KAPPA * cents).exp()
        off = frac(c * golden)
        ph = frac(ratio * phase0 + off)
        fi = f0 * ratio * pr
        nmax = math.floor((BAND - 1e-9) / float(fi))
        if tone["wave"] == "sine": nmax = min(nmax, 1)
        part = D(0)
        for n in range(1, int(nmax) + 1):
            zs, zc = sincos2pi(n * ph)
            A = B = D(0)
            if tone["wave"] == "sine": B = D(1)
            elif tone["wave"] == "saw": B = -2 / (PI * n)
            elif tone["wave"] == "square":
                ws, wc = sincos2pi(n * width)
                A = 2 * ws / (PI * n); B = 2 * (1 - wc) / (PI * n)
            else:
                if n & 1: A = 8 / (PI * PI * n * n)
            if A == 0 and B == 0: continue
            cr, ci = coef(fi * n)
            tr, ti = B * cr - A * ci, B * ci + A * cr
            part += tr * zs + ti * zc          # Im[(B + iA) c z],  z = zc + i zs
        if tone["wave"] == "square":
            part += (2 * width - 1) * coef(D(0))[0]
        total += part / D(U).sqrt()
    if tone["sub"] > 0:
        fsub = f0 * pr / 2
        if float(fsub) < BAND:
            zs, zc = sincos2pi(phase0 / 2)
            cr, ci = coef(fsub)
            total += D(tone["sub"]) * (cr * zs + ci * zc)
    return total

def gain(tone, tau):
    g = (D(tone["vol"]) * LN10 / 20).exp()
    if any(m["dest"] == "volumen" for m in tone["mods"]):
        g *= (mod_sum(tone, "volumen", tau) * LN10 / 20).exp()
    return g

def pan(tone, tau):
    pos = D(tone["pos"])
    if any(m["dest"] == "posicion" for m in tone["mods"]):
        pos = min(max(pos + mod_sum(tone, "posicion", tau), D(-1)), D(1))
    s, c = sincos2pi((pos + 1) / 8)
    return c, s

def sample(tone, n):
    tau = D(n) / D(FS) - fr(tone["start"])      # exacto: n / fs - inicio
    env = env_level(tone["env"], tau, tone["dur"])
    if env == 0: return None
    val = osc(tone, tau, env * gain(tone, tau))
    gl, gr = pan(tone, tau)
    return val * gl, val * gr

def to_pair(v):
    hi = float(v)
    return hi, float(v - D(hi))

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))
    outdir = os.path.join(root, "tests", "data")
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "oraculo_sintesis.nava"), "w", encoding="utf-8") as f:
        f.write(NAVA)
    tones = parse_nava(NAVA)
    spans = [(int(math.floor(t["start"] * FS)), int(math.ceil((t["start"] + t["dur"] + t["env"][3]) * FS))) for t in tones]
    frames = set()
    for n0, n1 in spans:
        for frac_pos in (0.03, 0.19, 0.37, 0.55, 0.71, 0.88, 0.97):
            frames.add(n0 + int((n1 - n0) * frac_pos))
    lines = ["# n_cuadro izquierda_alto izquierda_bajo derecha_alto derecha_bajo (hex float): SUMA de todos los tonos activos; fs=%d banda=%s" % (FS, BAND)]
    for n in sorted(frames):
        L = R = D(0); activos = 0
        for t, (n0, n1) in zip(tones, spans):
            if not (n0 <= n < n1): continue      # igual que el programa: cada tono solo en su intervalo de cuadros
            r = sample(t, n)
            if r is None: continue
            L += r[0]; R += r[1]; activos += 1
        (lh, ll), (rh, rl) = to_pair(L), to_pair(R)
        lines.append("%d %s %s %s %s" % (n, lh.hex(), ll.hex(), rh.hex(), rl.hex()))
        print("cuadro %d (%d tonos)  L=%.20e  R=%.20e" % (n, activos, float(L), float(R)), flush=True)
    with open(os.path.join(outdir, "oraculo_sintesis.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

if __name__ == "__main__":
    main()
