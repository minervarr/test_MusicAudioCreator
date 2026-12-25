#!/usr/bin/env python3 -I
"""Oraculo INDEPENDIENTE de la referencia fiel del DSD (docs/21, punto 1).

Calcula con `decimal` (45 digitos, solo biblioteca estandar) la entrada del modulador
    u_n = integral de x(t) B_3(t - n + 3/2) dt      (t en bits, B_3 el B-spline cuadratico)
de la funcion COMPLETA del .nava (todos los armonicos, sin banda) para unos bits elegidos a DSD64, DSD128 y DSD256, y escribe
    tests/data/oraculo_referencia.nava   el documento de prueba (el test de C++ lo lee)
    tests/data/oraculo_referencia.txt    fs, bit, izquierda y derecha como pares (alto, bajo) de doubles en hexadecimal

Por que es independiente del programa (src/reference.cc, SynthTone::complete_dd):
  - el filtro: aqui se usa la RESPUESTA AL IMPULSO de libro de texto de cada filtro de segundo orden (e^{-a t} (A cos b t + B sin b t),
    o t e^{-w0 t} con el polo doble), periodizada, y la convolucion con la onda se integra NUMERICAMENTE (Gauss-Legendre de 24 nodos
    en tramos cortos); el programa usa fracciones parciales y la primitiva exacta, sin cuadratura.
  - los saltos de la onda se buscan por biseccion en la fase; el programa usa secante.
  - el B-spline se escribe por tramos (x^2/2, (-2x^2+6x-3)/2, (3-x)^2/2); el programa usa la formula de potencias truncadas.
  - la fase del vibrato y el resto de la definicion se toman de tools/oraculo_sintesis.py (otro lenguaje y otra aritmetica que el
    programa; ya comprobado a 1.2e-29 contra el doble-doble).
Uso:  python3 -I tools/oraculo_referencia.py          (tarda varios minutos)
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
import oraculo_sintesis as O  # noqa: E402
from decimal import Decimal as D, getcontext  # noqa: E402
from fractions import Fraction as Fr  # noqa: E402

getcontext().prec = 45
O.EPS = D(10) ** -47
PI, TWO_PI, KAPPA, LN2, LN10 = O.PI, O.TWO_PI, O.KAPPA, O.LN2, O.LN10
GLX, GLW = O.gauss_legendre(24)

NAVA = """NAVA 1
# Tonos de prueba del oraculo de la referencia DSD (funcion completa). Generado por tools/oraculo_referencia.py; no editar.
unidad 1
tono inicio=1/50 duracion=1/5 frecuencia=220.5 volumen=-7.25 posicion=0.3
     onda=sierra unison=3 desafinacion=11 sub=0.8 filtro=pasabajos corte=900 resonancia=1.6 curva=corte:1/30,1/20,0.5,1/15:1.5 lfo=tono:5:9 envolvente=1/60,1/40,0.85,1/15
tono inicio=3/10 duracion=1/5 frecuencia=330 volumen=-12 posicion=-0.5
     onda=cuadrada ancho=0.4 unison=2 desafinacion=7 filtro=pasabanda corte=1500 resonancia=2.5 lfo=ancho:3:0.14 lfo=tono:4.4:10 lfo=volumen:30:2:cuadrada lfo=posicion:2:0.4 envolvente=1/40,1/40,0.85,1/15
tono inicio=6/10 duracion=1/5 frecuencia=165 volumen=-9 posicion=0.8
     onda=triangular filtro=pasaaltos corte=300 resonancia=0.9 curva=tono:1/50,1/25,0.3,1/20:50 lfo=tono:3:12:triangular envolvente=1/100,1/50,0.7,1/25
tono inicio=9/10 duracion=1/8 frecuencia=440 volumen=-6 posicion=0
     onda=senoidal sub=0.5 filtro=pasabanda corte=400 resonancia=3 envolvente=1/250,1/100,0.8,1/50
tono inicio=11/10 duracion=1/5 frecuencia=147 volumen=-10 posicion=-0.2
     onda=sierra unison=2 desafinacion=23 lfo=tono:20:30:cuadrada envolvente=1/150,1/50,0.9,1/30
tono inicio=14/10 duracion=1/5 frecuencia=196 volumen=-8 posicion=0.1
     onda=cuadrada ancho=0.3 filtro=pasabajos corte=2000 resonancia=0.5 lfo=corte:2:0.7:sierra envolvente=1/100,1/50,0.9,1/30
tono inicio=17/10 duracion=1/5 frecuencia=261.6255653 volumen=-9 posicion=-0.4 armonicos=1:1,2:1/2,3:1/3,4:1/4,7:1/7 envolvente=1/20,1/10,0.8,1/6
"""

# ------------------------------------------------------------------------------------------- analizador (tonos clasicos tambien)
def parse(text):
    tones = O.parse_nava(text.replace(" armonicos=1:1,2:1/2,3:1/3,4:1/4,7:1/7", ""))
    # the classic tone (last): its harmonics are read here (oraculo_sintesis only knows the synthesis keys)
    for line in text.splitlines():
        if "armonicos=" in line:
            spec = line.split("armonicos=")[1].split()[0]
            hs = []
            for item in spec.split(","):
                n, a = item.split(":")
                hs.append((int(n), D(float(Fr(a)))))   # the program keeps the amplitude as a double: the same number here
            tones[-1]["classic"] = hs
    return tones

# ------------------------------------------------------------------------------------------- la onda tal cual y el filtro
def wave(t, psi, d):
    psi = psi - O.floor_d(psi)
    w = t["wave"]
    if w == "saw": return 2 * psi - 1
    if w == "square": return D(1) if psi < d else D(-1)
    if w == "tri": return 1 - 4 * psi if psi < D("0.5") else 4 * psi - 3
    raise ValueError(w)

def knots(t, d):
    w = t["wave"]
    if w == "saw": return [D(0)]
    if w == "square": return [D(0), d]
    return [D(0), D("0.5")]

def impulse(kind, w0, q):
    """Real impulse response without the delta, as a list of (coef, kind) to be periodized: returns a function h(tau) and the
    periodized version hT(tau, T) (sum over m >= 0 of h(tau + m T))."""
    alpha = w0 / (2 * q)
    if q > D("0.5"):
        beta = (w0 * w0 - alpha * alpha).sqrt()
        if kind == "lp": A, B = D(0), w0 * w0 / beta
        elif kind == "hp": A, B = -2 * alpha, -(w0 * w0 - 2 * alpha * alpha) / beta
        else: A, B = 2 * alpha, -2 * alpha * alpha / beta
        def hT(tau, T):
            # sum_m e^{-alpha (tau + m T)} (A cos + B sin)(beta (tau + m T)) = Re[(A - iB) e^{p tau} / (1 - e^{p T})], p = -alpha + i beta
            ea = (-alpha * tau).exp(); s, c = sincos(beta * tau)
            eT = (-alpha * T).exp(); sT, cT = sincos(beta * T)
            # 1 / (1 - eT (cT + i sT))
            dr, di = 1 - eT * cT, -eT * sT
            nrm = dr * dr + di * di
            ir, ii = dr / nrm, -di / nrm
            # (A - iB) (ea (c + i s)) (ir + i ii)
            xr, xi = A * ea * c + B * ea * s, A * ea * s - B * ea * c
            return xr * ir - xi * ii
        return hT
    # double pole -w0: h = a0 e^{-w0 t} + a1 t e^{-w0 t}
    if kind == "lp": a0, a1 = D(0), w0 * w0
    elif kind == "hp": a0, a1 = -2 * w0, w0 * w0
    else: a0, a1 = 2 * w0, -2 * w0 * w0
    def hT(tau, T):
        e = (-w0 * tau).exp(); E = (-w0 * T).exp()
        return a0 * e / (1 - E) + a1 * e * (tau / (1 - E) + T * E / ((1 - E) ** 2))
    return hT

def sincos(x):
    return O.sincos2pi(x / TWO_PI)

def copy_value(t, phi, fi, d, fc, q):
    """Steady state of the filtered wave at phase phi (cycles) of a copy of fundamental fi."""
    kind = t["filt"]
    if t["wave"] == "sine":
        return None
    if kind == "none":
        return wave(t, phi, d)
    w0 = TWO_PI * fc
    T = 1 / fi
    hT = impulse(kind, w0, q)
    # y(t) = [delta part] + int_0^T hT(tau) u(phi - fi tau) dtau ; pieces where phi - fi tau crosses a knot of the wave
    cuts = [D(0), T]
    for k in knots(t, d):
        s = phi - k
        s = s - O.floor_d(s)           # phase lag in (0, 1] where the knot is crossed
        if s > 0 and s < 1: cuts.append(s / fi)
    cuts = sorted(set(cuts))
    total = D(0)
    rate = abs(w0) / 4                 # pieces of 4 / w0: the exponentials vary by a few units over each
    for lo, hi in zip(cuts, cuts[1:]):
        if hi <= lo: continue
        pieces = max(1, int(math.ceil(float((hi - lo) * rate))))
        h = (hi - lo) / pieces
        for p in range(pieces):
            mid = lo + (p + D("0.5")) * h; hw = h / 2
            s = D(0)
            for x, w in zip(GLX, GLW):
                tau = mid + hw * x
                s += w * hT(tau, T) * wave(t, phi - fi * tau, d)
            total += hw * s
    if kind == "hp":
        total += wave(t, phi, d)
    return total

def H(kind, w, w0, q):
    if kind == "none": return D(1), D(0)
    return O.response(kind, w, w0, q)

# ------------------------------------------------------------------------------------------- valor puntual completo
class Tone:
    def __init__(self, t):
        self.t = t
        self.dur = O.fr(t["dur"]); self.end = self.dur + O.fr(t["env"][3])
        self.start = t["start"]
        self.classic = t.get("classic")
        if not self.classic:
            U = max(1, t["unison"])
            golden = (D(5).sqrt() - 1) / 2
            self.ratio, self.off = [], []
            for c in range(U):
                cents = D(0) if U == 1 else -D(t["detune"]) + 2 * D(t["detune"]) * c / (U - 1)
                self.ratio.append((KAPPA * cents).exp())
                self.off.append(O.frac(c * golden))
        self.ref_tau = None; self.ref_phase = None

    def phase0(self, tau):
        """f0 * int_0^tau 2^(P/1200): full integral once per bit (oraculo_sintesis), then a short Gauss-Legendre leg from it."""
        t = self.t
        if not any(m["dest"] == "tono" for m in t["mods"]):
            return O.fr(t["freq"]) * tau
        if self.ref_tau is None:
            self.ref_tau = tau; self.ref_phase = O.pitch_cycles(t, tau)
            return self.ref_phase
        a, b = self.ref_tau, tau
        if a == b: return self.ref_phase
        # the leg is a few microseconds: split at the modulator corners inside it and use 24 nodes per piece
        cuts = [a, b]
        lo, hi = min(a, b), max(a, b)
        for s in self.specials():
            if lo < s < hi: cuts.append(s)
        cuts = sorted(set(cuts))
        acc = D(0)
        for x0, x1 in zip(cuts, cuts[1:]):
            mid = (x0 + x1) / 2; hw = (x1 - x0) / 2
            s = D(0)
            for x, w in zip(GLX, GLW):
                s += w * (KAPPA * O.mod_sum(t, "tono", mid + hw * x)).exp()
            acc += hw * s
        if b < a: acc = -acc
        return self.ref_phase + O.fr(t["freq"]) * acc

    def specials(self):
        t = self.t; out = []
        for m in t["mods"]:
            if m["lfo"]:
                if m["shape"] == "sine": continue
                half = D("0.5") / D(m["freq"]); k = 1
                while k * half < self.end:
                    out.append(k * half); k += 1
            else:
                a, d, _, r = m["env"]
                for x in (min(O.fr(a), self.dur), min(O.fr(a) + O.fr(d), self.dur), self.dur, self.dur + O.fr(r)):
                    out.append(x)
        return out

    def params(self, tau):
        t = self.t
        pm = any(m["dest"] == "tono" for m in t["mods"])
        pr = (KAPPA * O.mod_sum(t, "tono", tau)).exp() if pm else D(1)
        fc = D(t["cutoff"])
        if any(m["dest"] == "corte" for m in t["mods"]): fc = fc * (LN2 * O.mod_sum(t, "corte", tau)).exp()
        fc = min(max(fc, D(5)), D(10) ** 9)
        d = D(t["width"])
        if any(m["dest"] == "ancho" for m in t["mods"]):
            d = min(max(d + O.mod_sum(t, "ancho", tau), D("0.05")), D("0.95"))
        return pr, fc, D(max(t["res"], 0.5)), d

    def value(self, tau, n_abs_time):
        """(left, right) at tone time tau (absolute time n_abs_time in seconds for the classic phase)."""
        t = self.t
        if tau < 0 or tau >= self.end: return D(0), D(0)
        env = O.env_level(t["env"], tau, t["dur"])
        if env == 0: return D(0), D(0)
        if self.classic:
            f0 = O.fr(t["freq"])
            s = D(0)
            for n, a in self.classic:
                s += a * O.sincos2pi(f0 * n * n_abs_time)[0]
            g = (D(t["vol"]) * LN10 / 20).exp()
            sn, cs = O.sincos2pi((D(t["pos"]) + 1) / 8)
            v = s * env * g
            return v * cs, v * sn
        pr, fc, q, d = self.params(tau)
        phase0 = self.phase0(tau)
        f0 = O.fr(t["freq"])
        U = len(self.ratio)
        total = D(0)
        for c in range(U):
            phi = O.frac(self.ratio[c] * phase0 + self.off[c])
            fi = f0 * self.ratio[c] * pr
            if t["wave"] == "sine":
                hr, hi = H(t["filt"], TWO_PI * fi, TWO_PI * fc, q)
                sn, cs = O.sincos2pi(phi)
                y = hr * sn + hi * cs
            else:
                y = copy_value(t, phi, fi, d, fc, q)
            total += y / D(U).sqrt()
        if t["sub"] > 0:
            hr, hi = H(t["filt"], TWO_PI * f0 * pr / 2, TWO_PI * fc, q)
            sn, cs = O.sincos2pi(O.frac(phase0 / 2))
            total += D(t["sub"]) * (hr * sn + hi * cs)
        v = total * env * O.gain(t, tau)
        gl, gr = O.pan(t, tau)
        return v * gl, v * gr

    def wave_breaks(self, tau0, tau1):
        """Tone times in (tau0, tau1) where a copy's wave jumps or bends: bisection on the phase."""
        t = self.t
        if self.classic or t["wave"] == "sine": return []
        out = []
        for c in range(len(self.ratio)):
            def g(tau, fam):
                pr, fc, q, d = self.params(tau)
                v = self.ratio[c] * self.phase0(tau) + self.off[c]
                if fam == 1: v -= d if t["wave"] == "square" else D("0.5")
                return v
            for fam in ((0,) if t["wave"] == "saw" else (0, 1)):
                g0, g1 = g(tau0, fam), g(tau1, fam)
                j = O.floor_d(g0) + 1
                while j <= g1:
                    lo, hi = tau0, tau1
                    for _ in range(140):
                        mid = (lo + hi) / 2
                        if g(mid, fam) < j: lo = mid
                        else: hi = mid
                    out.append((lo + hi) / 2)
                    j += 1
        return out

def b3(x):
    if x <= 0 or x >= 3: return D(0)
    if x < 1: return x * x / 2
    if x < 2: return (-2 * x * x + 6 * x - 3) / 2
    return (3 - x) ** 2 / 2

def u_bit(tones, fs, n):
    """u_n = sum over tones of the integral of x against B_3 over the window [n - 3/2, n + 3/2] bits."""
    L = R = D(0)
    FS = D(fs)
    for T in tones:
        s0 = O.fr(T.start)
        tau_c = D(n) / FS - s0                    # tone time at the window centre
        tau_a, tau_b = tau_c - D("1.5") / FS, tau_c + D("1.5") / FS
        if tau_b <= 0 or tau_a >= T.end: continue
        T.ref_tau = None
        T.phase0(tau_c)                           # anchor of the short phase legs
        cuts = {tau_a, tau_b, tau_c - D("0.5") / FS, tau_c + D("0.5") / FS}
        env_c = [D(0), min(O.fr(T.t["env"][0]), T.dur), min(O.fr(T.t["env"][0]) + O.fr(T.t["env"][1]), T.dur), T.dur, T.end]
        for x in env_c + (T.specials() if not T.classic else []):
            if tau_a < x < tau_b: cuts.add(x)
        for x in T.wave_breaks(max(tau_a, D(0)), min(tau_b, T.end)):
            if tau_a < x < tau_b: cuts.add(x)
        cuts = sorted(cuts)
        for lo, hi in zip(cuts, cuts[1:]):
            mid = (lo + hi) / 2; hw = (hi - lo) / 2
            for x, w in zip(GLX, GLW):
                tau = mid + hw * x
                th = (tau - tau_c) * FS               # offset in bits from n
                kb = b3(th + D("1.5"))
                if kb == 0: continue
                l, r = T.value(tau, tau + s0)
                L += w * hw * FS * kb * l
                R += w * hw * FS * kb * r
    return L, R

def pick_bits(tones, fs):
    """Bits worth checking: inside each tone, at a window that holds a wave jump, at the end of the attack, at the start."""
    bits = set()
    FS = D(fs)
    for T in tones:
        s0 = O.fr(T.start)
        for frac_pos in (D("0.31"), D("0.62")):
            bits.add(int((s0 + T.dur * frac_pos) * FS))
        bits.add(int(s0 * FS) + 1)
        bits.add(int((s0 + min(O.fr(T.t["env"][0]), T.dur)) * FS))
        if not T.classic and T.t["wave"] != "sine":
            # the first jump of a copy after 0.4 of the tone: the window around it
            tau0 = T.dur * D("0.4")
            br = T.wave_breaks(tau0, tau0 + D(4) / O.fr(T.t["freq"]))
            if br: bits.add(int(((s0 + min(br)) * FS).to_integral_value()))
        if not T.classic:
            sp = [x for x in T.specials() if 0 < x < T.dur]
            if sp: bits.add(int(((s0 + sp[len(sp) // 2]) * FS).to_integral_value()))
    return sorted(bits)

def to_pair(v):
    hi = float(v)
    return hi, float(v - D(hi))

def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))
    outdir = os.path.join(root, "tests", "data")
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "oraculo_referencia.nava"), "w", encoding="utf-8") as f:
        f.write(NAVA)
    tones = [Tone(t) for t in parse(NAVA)]
    lines = ["# fs bit izquierda_alto izquierda_bajo derecha_alto derecha_bajo (hex float); u_n de la funcion completa, nucleo B-spline 3"]
    for mult in (64, 128, 256):
        fs = 44100 * mult
        for n in pick_bits(tones, fs):
            L, R = u_bit(tones, fs, n)
            (lh, ll), (rh, rl) = to_pair(L), to_pair(R)
            lines.append("%d %d %s %s %s %s" % (fs, n, lh.hex(), ll.hex(), rh.hex(), rl.hex()))
            print("DSD%d bit %d  L=%.25e  R=%.25e" % (mult, n, L, R), flush=True)
    with open(os.path.join(outdir, "oraculo_referencia.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

if __name__ == "__main__":
    main()
