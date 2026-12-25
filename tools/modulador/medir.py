#!/usr/bin/env python3
"""Banco de medicion (docs/16, etapa E1). Solo biblioteca estandar de Python.

Que hace
--------
* FFT propia (radix 2, recursiva por rebanadas) y estimador de densidad de
  potencia por segmentos solapados (Welch) con una ventana de suma de cosenos
  de lobulos muy bajos: la ventana de Hann elevada a la potencia p (sus
  coeficientes son binomiales; derivado aqui, sin tablas ajenas).
* Nivel de un tono, ruido integrado por bandas (excluyendo el entorno del
  tono), tonos espurios.
* Todo nivel se da en dB respecto de un seno de amplitud 1 (potencia 1/2).

Validacion (obligatoria antes de dar nada por medido):
    python3 -I tools/modulador/medir.py
  (1) un seno puro de amplitud conocida da su nivel con error < 0,01 dB;
  (2) ruido con varianza conocida da su nivel con error < 0,5 dB;
  (3) el suelo numerico de la propia FFT queda por debajo de -250 dB.
"""
import cmath
import math

P_SENO = 0.5          # potencia (varianza) de un seno de amplitud 1
POTENCIA_HANN = 4     # ventana = Hann^4 (cos^8): decae 54 dB/octava


def db(x):
    return 10.0 * math.log10(x) if x > 0 else -999.0


# ---------------------------------------------------------------- FFT --------
_TW = {}


def _twiddle(n):
    t = _TW.get(n)
    if t is None:
        t = [cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)]
        _TW[n] = t
    return t


def fft(x):
    """FFT radix 2 (longitud potencia de 2), devuelve lista de complejos."""
    n = len(x)
    if n == 1:
        return [complex(x[0])]
    if n == 2:
        a, b = x
        return [a + b, a - b]
    par = fft(x[0::2])
    impar = fft(x[1::2])
    tw = _twiddle(n)
    t = [w * o for w, o in zip(tw, impar)]
    return [e + u for e, u in zip(par, t)] + [e - u for e, u in zip(par, t)]


_VENTANAS = {}


def ventana(n, p=POTENCIA_HANN):
    """Hann^p periodica y su suma de cuadrados."""
    clave = (n, p)
    v = _VENTANAS.get(clave)
    if v is None:
        w = [math.sin(math.pi * i / n) ** (2 * p) for i in range(n)]
        v = (w, sum(a * a for a in w))
        _VENTANAS[clave] = v
    return v


def psd(x, nseg, p=POTENCIA_HANN):
    """Densidad de potencia por segmentos solapados al 50 %.

    Devuelve (P, n_seg_usados) con P[k] = media de |X_k|^2 / sum(w^2) para
    k = 0..nseg/2. Con esa normalizacion el ruido blanco de varianza s2 da
    P[k] = s2 en todos los k, y la potencia (varianza) en un conjunto S de bines
    positivos es 2/nseg * sum(P[k] para k en S).
    Dos segmentos reales por FFT compleja.
    """
    w, sw2 = ventana(nseg, p)
    hop = nseg // 2
    segs = []
    i = 0
    while i + nseg <= len(x):
        segs.append(i)
        i += hop
    if len(segs) < 2:
        raise ValueError("senal demasiado corta para nseg=%d" % nseg)
    acc = [0.0] * (nseg // 2 + 1)
    usados = 0
    for a in range(0, len(segs) - 1, 2):
        s1, s2 = segs[a], segs[a + 1]
        z = [complex(x[s1 + i] * w[i], x[s2 + i] * w[i]) for i in range(nseg)]
        zz = fft(z)
        for k in range(nseg // 2 + 1):
            zk = zz[k]
            zc = zz[(nseg - k) % nseg].conjugate()
            x1 = (zk + zc) * 0.5
            x2 = (zk - zc) * (-0.5j)
            acc[k] += x1.real * x1.real + x1.imag * x1.imag + x2.real * x2.real + x2.imag * x2.imag
        usados += 2
    if len(segs) % 2:
        s1 = segs[-1]
        zz = fft([complex(x[s1 + i] * w[i]) for i in range(nseg)])
        for k in range(nseg // 2 + 1):
            acc[k] += zz[k].real ** 2 + zz[k].imag ** 2
        usados += 1
    return [v / (usados * sw2) for v in acc], usados


class Espectro:
    """Espectro medido de una senal real muestreada a fs."""

    def __init__(self, x, fs, nseg, P=None, n_seg=0):
        self.fs = fs
        self.nseg = nseg
        if P is None:
            self.P, self.n_seg = psd(x, nseg)
        else:                                   # espectro ya acumulado (ver PsdFlujo)
            self.P, self.n_seg = P, n_seg
        self.df = fs / nseg

    def _bines(self, f1, f2):
        k1 = max(0, int(math.ceil(f1 / self.df)))
        k2 = min(self.nseg // 2, int(math.floor(f2 / self.df)))
        return k1, k2

    def potencia_banda(self, f1, f2, excluir=(), radio=0):
        """Potencia (varianza) en [f1, f2] Hz, relativa a un seno de amplitud 1.

        'excluir' son frecuencias cuyo entorno de +-radio bines se omite; la
        potencia omitida se repone con la densidad media del resto (supone
        ruido de fondo liso alli, por eso 'radio' debe ser pequeno).
        """
        k1, k2 = self._bines(f1, f2)
        malos = set()
        for fe in excluir:
            c = int(round(fe / self.df))
            for k in range(c - radio, c + radio + 1):
                malos.add(k)
        suma = 0.0
        cuenta = 0
        for k in range(k1, k2 + 1):
            if k in malos:
                continue
            suma += self.P[k]
            cuenta += 1
        total = k2 - k1 + 1
        if cuenta == 0:
            return 0.0
        suma *= total / cuenta
        return 2.0 / self.nseg * suma / P_SENO

    def potencia_tono(self, f, radio):
        """Potencia de un tono (suma de bines alrededor de f), relativa a un seno de amplitud 1."""
        c = int(round(f / self.df))
        suma = sum(self.P[k] for k in range(max(0, c - radio), min(self.nseg // 2, c + radio) + 1))
        return 2.0 / self.nseg * suma / P_SENO

    def espurios(self, f1, f2, f_tono, radio, ancho_mediana=64):
        """Picos de la banda [f1, f2] que sobresalen de la mediana local.

        Devuelve una lista (frecuencia, dB sobre la mediana local) ordenada de
        mayor a menor; el entorno del tono (radio bines) se ignora.
        """
        k1, k2 = self._bines(f1, f2)
        c = int(round(f_tono / self.df))
        picos = []
        for k in range(k1, k2 + 1):
            if abs(k - c) <= radio:
                continue
            # la ventana de la mediana puede salir de la banda: recortarla alli
            # falsea los picos del borde, donde el ruido modelado sube de pendiente
            lo = max(1, k - ancho_mediana)
            hi = min(self.nseg // 2, k + ancho_mediana)
            vec = sorted(self.P[j] for j in range(lo, hi + 1) if abs(j - k) > 3)
            if not vec:
                continue
            med = vec[len(vec) // 2]
            if med > 0 and self.P[k] > 0:
                picos.append((k * self.df, db(self.P[k] / med)))
        picos.sort(key=lambda t: -t[1])
        return picos

    def radio_tono(self):
        """Bines de exclusion que cubren el lobulo principal y los primeros lobulos de la ventana."""
        return 2 * POTENCIA_HANN + 6


class PsdFlujo:
    """Acumula la densidad de potencia de una senal que llega en trozos CONTIGUOS (sin guardarla entera).
    No sirve para trozos separados en el tiempo: unirlos mete discontinuidades (error corregido en prueba_nava.py)."""

    def __init__(self, nseg, fs):
        self.nseg, self.fs = nseg, fs
        self.buf = []
        self.acc = [0.0] * (nseg // 2 + 1)
        self.total = 0

    def agregar(self, trozo):
        self.buf.extend(trozo)
        hop = self.nseg // 2
        if len(self.buf) < self.nseg * 2:
            return
        P, m = psd(self.buf, self.nseg)
        # psd() usa segmentos que empiezan en 0, hop, 2 hop...: el siguiente trozo continua alli
        usados = (len(self.buf) - self.nseg) // hop + 1
        for k in range(len(self.acc)):
            self.acc[k] += P[k] * m
        self.total += m
        self.buf = self.buf[usados * hop:]

    def espectro(self):
        if self.total == 0:
            raise ValueError("sin segmentos")
        return Espectro(None, self.fs, self.nseg, [v / self.total for v in self.acc], self.total)


# ------------------------------------------------------- generador y pruebas --
class Congruencial:
    """Generador congruencial lineal de 64 bits (constantes de Knuth, MMIX)."""

    def __init__(self, semilla):
        self.s = semilla & 0xFFFFFFFFFFFFFFFF

    def uniforme(self):
        """Uniforme en [-1, 1): varianza 1/3."""
        self.s = (self.s * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
        return ((self.s >> 11) / 4503599627370496.0) - 1.0


def validar():
    ok = True
    nseg = 1 << 14
    n = nseg * 16
    fs = 2822400.0

    # (1) tono puro de amplitud conocida, coherente y no coherente
    for ciclos, etiqueta in ((357, "coherente"), (357.37, "no coherente")):
        f_ton = fs * ciclos / nseg
        amp = 0.5
        # la fase se reduce con enteros (exacto) para que el generador de la
        # prueba no meta su propio ruido de redondeo en el suelo medido
        x = [amp * math.sin(2 * math.pi * ((ciclos * i) % nseg) / nseg) for i in range(n)]
        e = Espectro(x, fs, nseg)
        r = e.radio_tono()
        med = db(e.potencia_tono(f_ton, r))
        esperado = db(amp * amp / 2 / P_SENO)
        err = med - esperado
        bien = abs(err) < 0.01
        ok &= bien
        print("(1) seno %-12s medido %.5f dB, esperado %.5f dB, error %+.5f dB  %s" % (
            etiqueta, med, esperado, err, "OK" if bien else "FALLA"))
        # (3) suelo numerico lejos del tono, solo con el tono coherente
        if etiqueta == "coherente":
            suelo = db(e.potencia_banda(100e3, 1000e3, (f_ton,), r) / (amp * amp / 2 / P_SENO))
            bien3 = suelo < -250.0
            ok &= bien3
            print("(3) suelo numerico FFT+ventana (100k-1M, relativo al tono): %.1f dB  %s" % (
                suelo, "OK" if bien3 else "FALLA"))

    # (2) ruido de varianza conocida (uniforme: 1/3), varias bandas
    g = Congruencial(12345)
    x = [g.uniforme() for _ in range(n)]
    e = Espectro(x, fs, nseg)
    for f1, f2 in ((0.0, 20e3), (20e3, 100e3), (100e3, fs / 2)):
        esperado = db((1.0 / 3.0) * (f2 - f1) / (fs / 2) / P_SENO)
        med = db(e.potencia_banda(f1, f2))
        err = med - esperado
        bien = abs(err) < 0.5
        ok &= bien
        print("(2) ruido blanco %7.0f-%7.0f Hz: medido %.2f dB, esperado %.2f dB, error %+.2f dB  %s" % (
            f1, f2, med, esperado, err, "OK" if bien else "FALLA"))
    print("VALIDACION:", "APROBADA" if ok else "FALLIDA")
    return ok


if __name__ == "__main__":
    raise SystemExit(0 if validar() else 1)
