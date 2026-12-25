#!/usr/bin/env python3
"""Modulador de referencia (docs/16, etapa E2). Solo biblioteca estandar.

Lazo de realimentacion del error (docs/16, 4.2). Con w_n = u_n + s_n,
y_n = signo(w_n), e_n = y_n - w_n y

    s_n = sum_k (b_k - a_k) e_{n-k}  -  sum_k a_k s_{n-k}

resulta  y = u + H e  con  H = B/A  (ambos monicos): la senal pasa intacta y
el error sale con la forma H. Los bits son +-1 (float).

La entrada u_n es SIEMPRE el valor que el llamador calcula de la funcion
continua; este modulo no guarda ni lee ningun PCM (mensaje 37).

Uso (cada subcomando imprime cifras MEDIDAS, nunca teoricas):
    python3 -I tools/modulador/modular.py calibrar
    python3 -I tools/modulador/modular.py e2 [DSD64 DSD128 ...]
"""
import cmath
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from operator import mul

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir                      # noqa: E402
import teoria_ntf as teo          # noqa: E402

FS_BASE = 44100.0
TASAS = {"DSD64": 64, "DSD128": 128, "DSD256": 256, "DSD512": 512, "DSD1024": 1024}
UMBRAL_S = 60.0                   # |s_n| mayor que esto = lazo inestable (ver 'calibrar')
F_TONO_OBJ = 1000.0               # tono de prueba, Hz (se ajusta a un bin coherente)


# --------------------------------------------------------------- diseno ------
def _poli_desde_raices(raices):
    """Coeficientes de prod(1 - r z^-1) (monico en z^-1), redondeados a reales."""
    c = [1.0 + 0j]
    for r in raices:
        nuevo = c + [0j]
        for i in range(len(c)):
            nuevo[i + 1] -= r * c[i]
        c = nuevo
    mx = max(abs(v.imag) for v in c)
    if mx > 1e-9:
        raise ValueError("el polinomio no es real (parte imaginaria %.2e)" % mx)
    return [v.real for v in c]


def disenar_lazo(orden, fs, banda_opt, h_inf=None):
    """Devuelve (a, b, wc): denominador y numerador de H y el corte elegido."""
    zs = teo.ceros(orden, fs, banda_opt)
    wc = teo.disenar_corte(orden, zs, h_inf)
    polos = teo.polos_butterworth_hp(orden, wc)
    a = _poli_desde_raices(polos)
    b = _poli_desde_raices([cmath.exp(1j * c) for c in zs])
    return a, b, wc


def respuesta_ntf(a, b, theta):
    zi = cmath.exp(-1j * theta)
    num = sum(bk * zi ** k for k, bk in enumerate(b))
    den = sum(ak * zi ** k for k, ak in enumerate(a))
    return num / den


def respuesta_sos(secciones, theta):
    """H(e^{j theta}) como producto de secciones (mejor condicionado que los polinomios expandidos)."""
    zi = cmath.exp(-1j * theta)
    h = 1.0 + 0j
    for b1, b2, a1, a2 in secciones:
        h *= (1 + b1 * zi + b2 * zi * zi) / (1 + a1 * zi + a2 * zi * zi)
    return h


# ---------------------------------------------------------------- lazo -------
def modular(u, a, b, umbral=UMBRAL_S):
    """Modula la lista u (valores de la entrada por bit).

    Devuelve (bits, inestable, max_s): 'inestable' es None o el indice en el
    que |s| supero el umbral (entonces los bits se cortan ahi: NUNCA se
    reinicia en silencio).
    """
    orden = len(a) - 1
    c = [b[k] - a[k] for k in range(1, orden + 1)]
    ak = a[1:]
    eh = [0.0] * orden
    sh = [0.0] * orden
    bits = []
    max_s = 0.0
    for n, un in enumerate(u):
        s = sum(map(mul, c, eh)) - sum(map(mul, ak, sh))
        if s > umbral or s < -umbral:
            return bits, n, max(max_s, abs(s))
        if abs(s) > max_s:
            max_s = abs(s)
        w = un + s
        y = 1.0 if w >= 0.0 else -1.0
        eh.insert(0, y - w)
        eh.pop()
        sh.insert(0, s)
        sh.pop()
        bits.append(y)
    return bits, None, max_s


# ------------------------------------------- forma en cascada (secciones) -----
def _secciones(raices):
    """Agrupa raices en secciones de orden 2 (conjugadas o dos reales) y 1."""
    complejas = [r for r in raices if r.imag > 1e-12]
    reales = sorted(r.real for r in raices if abs(r.imag) <= 1e-12)
    sec = [(-2.0 * r.real, abs(r) ** 2) for r in complejas]       # 1 + c1 z^-1 + c2 z^-2
    while len(reales) >= 2:
        r1, r2 = reales.pop(), reales.pop()
        sec.append((-(r1 + r2), r1 * r2))
    if reales:
        sec.append((-reales[0], 0.0))
    return sec


def disenar_lazo_sos(orden, fs, banda_opt, h_inf=None):
    """Lo mismo que disenar_lazo, pero como lista de secciones (b1, b2, a1, a2)."""
    zs = teo.ceros(orden, fs, banda_opt)
    wc = teo.disenar_corte(orden, zs, h_inf)
    polos = teo.polos_butterworth_hp(orden, wc)
    num = _secciones([cmath.exp(1j * c) for c in zs])
    den = _secciones(polos)
    if len(num) != len(den):
        raise ValueError("secciones de numerador y denominador no casan")
    # emparejar orden 2 con orden 2 y la de orden 1 con la de orden 1
    num.sort(key=lambda t: t[1] == 0.0)
    den.sort(key=lambda t: t[1] == 0.0)
    return [(n[0], n[1], d[0], d[1]) for n, d in zip(num, den)], wc


def modular_sos(u, secciones, umbral=UMBRAL_S):
    """Igual que modular(), pero con H en cascada de secciones (forma traspuesta 2).

    s_n es la suma de los primeros estados: H e = e + s porque cada seccion
    tiene ganancia directa 1. Mejor condicionada cuando los polos estan cerca de z = 1.
    """
    m = len(secciones)
    z1 = [0.0] * m
    z2 = [0.0] * m
    bits = []
    max_s = 0.0
    for n, un in enumerate(u):
        s = sum(z1)
        if s > umbral or s < -umbral:
            return bits, n, max(max_s, abs(s))
        if abs(s) > max_s:
            max_s = abs(s)
        w = un + s
        y = 1.0 if w >= 0.0 else -1.0
        x = y - w
        for i in range(m):
            b1, b2, a1, a2 = secciones[i]
            out = x + z1[i]
            z1[i] = b1 * x - a1 * out + z2[i]
            z2[i] = b2 * x - a2 * out
            x = out
        bits.append(y)
    return bits, None, max_s


# --------------------------------------------------------------- entradas ----
def parametros_medida(mult):
    """(fs, nseg, nbits, ciclos_tono) para una tasa DSD (multiplo de 44,1 kHz)."""
    fs = FS_BASE * mult
    nseg = 1 << 14
    while fs / nseg > 170.0:
        nseg <<= 1
    nbits = max(1 << 20, nseg * 16)
    ciclos = int(round(F_TONO_OBJ * nseg / fs))
    if ciclos % 2 == 0:
        ciclos += 1
    return fs, nseg, nbits, ciclos


def entrada_seno_punto(amp, ciclos, nseg, nbits):
    """x(t) = amp sin(2 pi f t) evaluada en t = n/fs, con fase reducida exacta."""
    return [amp * math.sin(2 * math.pi * ((ciclos * i) % nseg) / nseg) for i in range(nbits)]


def entrada_continua(valor, nbits):
    return [valor] * nbits


# ------------------------------------------------------------- mediciones ----
def medir_bits(bits, fs, nseg, ciclos, amp):
    """Cifras medidas de un tren de bits con un seno de prueba de amplitud amp."""
    f_ton = fs * ciclos / nseg
    esp = medir.Espectro(bits, fs, nseg)
    r = esp.radio_tono()
    p_ton = esp.potencia_tono(f_ton, r)
    out = {"f_tono": f_ton, "tono_db": medir.db(p_ton / (amp * amp / 2 / medir.P_SENO))}
    for etiq, f1, f2 in (("0_20k", 0.0, 20e3), ("20_50k", 20e3, 50e3), ("50_100k", 50e3, min(100e3, fs / 2))):
        out["ruido_" + etiq] = medir.db(esp.potencia_banda(f1, f2, (f_ton,), r))
    out["snr_0_20k"] = out["tono_db"] + medir.db(amp * amp / 2 / medir.P_SENO) - out["ruido_0_20k"]
    # frecuencia donde la densidad medida cruza el ruido termico (-173,8 dB/Hz)
    out["cruce_termico"] = cruce_medido(esp, f_ton, r, 4 * teo.K_BOLTZMANN * teo.TEMP * teo.R_REF / teo.V_FS_RMS ** 2)
    return out, esp


def cruce_medido(esp, f_ton, radio, umbral):
    """Primera frecuencia en la que la densidad de ruido (por Hz, relativa al seno unidad),
    suavizada en bandas de ~8 bines, supera 'umbral'. Es una MEDIDA del espectro real."""
    ancho = 8
    c = int(round(f_ton / esp.df))
    k = ancho
    top = esp.nseg // 2 - ancho
    while k < top:
        if abs(k - c) <= radio + ancho:
            k += ancho
            continue
        m = sum(esp.P[j] for j in range(k - ancho // 2, k + ancho // 2)) / ancho
        dens = m * (2.0 / esp.fs) / medir.P_SENO     # potencia por Hz
        if dens > umbral:
            return k * esp.df
        k += ancho
    return esp.fs / 2


def _una_medida(args):
    """Funcion de trabajo (se ejecuta en un proceso aparte)."""
    mult, orden, banda, amp = args
    fs, nseg, nbits, ciclos = parametros_medida(mult)
    a, b, wc = disenar_lazo(orden, fs, banda)
    u = entrada_seno_punto(amp, ciclos, nseg, nbits)
    bits, inest, max_s = modular(u, a, b)
    res = {"mult": mult, "orden": orden, "banda": banda, "amp": amp, "inestable": inest, "max_s": max_s}
    if inest is None:
        m, _ = medir_bits(bits, fs, nseg, ciclos, amp)
        res.update(m)
    return res


# ------------------------------------------------------------ subcomandos ----
def calibrar():
    """Mide |s| en regimen y justo antes de la inestabilidad para fijar UMBRAL_S."""
    print("Calibracion del umbral de inestabilidad (|s| maximo observado, sin umbral):")
    for nombre, mult in (("DSD64", 64), ("DSD256", 256)):
        fs, nseg, nbits, ciclos = parametros_medida(mult)
        for orden in (5, 7, 9):
            a, b, _ = disenar_lazo(orden, fs, 20e3 if mult == 64 else 100e3)
            for amp in (0.3, 0.5, 0.7, 0.9, 1.1):
                u = entrada_seno_punto(amp, ciclos, nseg, 1 << 17)
                bits, inest, ms = modular(u, a, b, umbral=1e6)
                print("  %-7s orden %d amp %.1f: max|s| = %8.2f %s" % (
                    nombre, orden, amp, ms, "" if inest is None else "INESTABLE"))


def e2(nombres):
    configs = []
    for nombre in nombres:
        mult = TASAS[nombre]
        fs = FS_BASE * mult
        for orden in (5, 7, 9):
            for banda in (None, 20e3, 50e3, 100e3):
                if banda is not None and banda > fs / 16:
                    continue
                configs.append((mult, orden, banda, 0.5))
    print("# E2 MEDIDO: seno de 1 kHz amplitud 0,5, entrada por punto, bits >= 2^20")
    print("%-8s %-5s %-9s %9s %9s %9s %9s %10s %6s" % (
        "tasa", "orden", "ceros", "0-20k", "20-50k", "50-100k", "SNR0-20k", "cruce_term", "max|s|"))
    with ProcessPoolExecutor() as ex:
        for r in ex.map(_una_medida, configs):
            nombre = [k for k, v in TASAS.items() if v == r["mult"]][0]
            et = "continua" if r["banda"] is None else "opt%dk" % (r["banda"] / 1e3)
            if r["inestable"] is not None:
                print("%-8s %-5d %-9s INESTABLE en el bit %d" % (nombre, r["orden"], et, r["inestable"]))
                continue
            cruce = "<=3.4k" if r["cruce_termico"] < 3.5e3 else "%.1fk" % (r["cruce_termico"] / 1e3)
            print("%-8s %-5d %-9s %9.1f %9.1f %9.1f %9.1f %10s %6.1f" % (
                nombre, r["orden"], et, r["ruido_0_20k"], r["ruido_20_50k"], r["ruido_50_100k"],
                r["snr_0_20k"], cruce, r["max_s"]))
            sys.stdout.flush()


def _banda_por_tasa(mult):
    return 20e3 if mult <= 128 else 100e3


def _tarea_nivel(args):
    mult, orden, amp = args
    return _una_medida((mult, orden, _banda_por_tasa(mult), amp))


def nivel(nombres):
    """Nivel maximo estable: barrido de amplitud 0,30 a 0,95 (pasos de 0,05).

    Se detiene en la primera amplitud inestable o cuando la SNR 0-20k cae 3 dB
    por debajo de su maximo del barrido (docs/16, E2).
    """
    amps = [round(0.30 + 0.05 * i, 2) for i in range(14)]
    tareas = [(TASAS[n], o, a) for n in nombres for o in (5, 7, 9) for a in amps]
    print("# E2 MEDIDO: nivel maximo estable (seno de 1 kHz, entrada por punto, ceros optimizados %s)" % (
        "20k (DSD64/128) o 100k (DSD256+)"))
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(_tarea_nivel, tareas))
    por = {}
    for r in res:
        por.setdefault((r["mult"], r["orden"]), []).append(r)
    for (mult, orden), lista in sorted(por.items()):
        lista.sort(key=lambda r: r["amp"])
        estables = [r for r in lista if r["inestable"] is None]
        snr_max = max((r["snr_0_20k"] for r in estables), default=None)
        amp_pico = max(estables, key=lambda r: r["snr_0_20k"])["amp"] if estables else None
        techo = None
        motivo = "sin caida ni inestabilidad hasta 0,95"
        for r in lista:
            if r["inestable"] is not None:
                motivo = "inestable en amp %.2f (bit %d)" % (r["amp"], r["inestable"])
                break
            # la SNR sube con la amplitud: la caida de 3 dB solo cuenta pasado el pico
            if r["amp"] > amp_pico and r["snr_0_20k"] < snr_max - 3.0:
                motivo = "SNR cae 3 dB en amp %.2f" % r["amp"]
                break
            techo = r["amp"]
        nombre = [k for k, v in TASAS.items() if v == mult][0]
        print("%-8s orden %d: nivel max estable %s (%s); SNR max %s dB" % (
            nombre, orden, "%.2f" % techo if techo else "ninguno", motivo,
            "%.1f" % snr_max if snr_max is not None else "-"))
        print("    " + " ".join("%.2f:%s" % (r["amp"], "INEST" if r["inestable"] is not None else "%.0f" % r["snr_0_20k"])
                                 for r in lista))
        sys.stdout.flush()


def _tarea_espurios(args):
    mult, orden, valor = args
    fs, nseg, nbits, ciclos = parametros_medida(mult)
    banda = _banda_por_tasa(mult)
    a, b, _ = disenar_lazo(orden, fs, banda)
    bits, inest, _ = modular(entrada_continua(valor, nbits), a, b)
    if inest is not None:
        return mult, orden, valor, None
    esp = medir.Espectro(bits, fs, nseg)
    # se omite el entorno de DC (la propia senal continua y la fuga de la ventana)
    pic = esp.espurios(esp.df * (esp.radio_tono() + 3), 20e3, 0.0, esp.radio_tono())[:3]
    # nivel absoluto de cada pico (potencia en +-3 bines, relativa al seno unidad)
    absolutos = [(f, d, medir.db(esp.potencia_tono(f, 3))) for f, d in pic]
    return mult, orden, valor, absolutos


def espurios(nombres):
    """Tonos espurios en 0-20k con entrada continua (0 y 0,001 a 0,1)."""
    tareas = [(TASAS[n], o, v) for n in nombres for o in (5, 7, 9) for v in (0.0, 0.001, 0.01, 0.1)]
    print("# E2 MEDIDO: tonos espurios 0-20 kHz con entrada continua (3 picos mayores:")
    print("#   frecuencia Hz, dB sobre la mediana local, nivel absoluto dB re seno unidad;")
    print("#   se omiten los ~%d primeros bines (la propia senal DC y su fuga de ventana))" % 20)
    with ProcessPoolExecutor() as ex:
        for mult, orden, valor, pics in ex.map(_tarea_espurios, tareas):
            nombre = [k for k, v in TASAS.items() if v == mult][0]
            if pics is None:
                print("%-8s orden %d dc=%-6g INESTABLE" % (nombre, orden, valor))
                continue
            print("%-8s orden %d dc=%-6g " % (nombre, orden, valor) + "; ".join(
                "%.0f Hz +%.1f dB (%.1f dB)" % t for t in pics))
            sys.stdout.flush()


def _tarea_costo_h(args):
    mult, orden, h, amp = args
    fs, nseg, nbits, ciclos = parametros_medida(mult)
    a, b, wc = disenar_lazo(orden, fs, _banda_por_tasa(mult), h)
    bits, inest, ms = modular(entrada_seno_punto(amp, ciclos, nseg, nbits), a, b)
    if inest is not None:
        return args, None
    m, _ = medir_bits(bits, fs, nseg, ciclos, amp)
    return args, m


def costo_h(nombres):
    """Ruido en banda (medido) segun max|H| del diseno: lo que cuesta ganar estabilidad."""
    amp = 0.3
    tareas = [(TASAS[n], o, h, amp) for n in nombres for o in (5, 7, 9) for h in (1.5, 1.45, 1.4, 1.3, 1.2, 1.1)]
    print("# MEDIDO: ruido en banda segun max|H| (seno ~1,1 kHz amp %.1f, ceros optimizados %s, 2^20+ bits)" % (
        amp, "20k (DSD64/128) o 100k"))
    print("%-8s %-5s %-6s %9s %9s %9s %9s" % ("tasa", "orden", "max|H|", "0-20k", "20-50k", "50-100k", "SNR0-20k"))
    with ProcessPoolExecutor() as ex:
        for (mult, orden, h, _), m in ex.map(_tarea_costo_h, tareas):
            nombre = [k for k, v in TASAS.items() if v == mult][0]
            if m is None:
                print("%-8s %-5d %-6.2f INESTABLE" % (nombre, orden, h))
                continue
            print("%-8s %-5d %-6.2f %9.1f %9.1f %9.1f %9.1f" % (
                nombre, orden, h, m["ruido_0_20k"], m["ruido_20_50k"], m["ruido_50_100k"], m["snr_0_20k"]))
            sys.stdout.flush()


def _tarea_espurios_bajos(args):
    mult, orden, valor = args
    fs = FS_BASE * mult
    nseg = 1 << 18                      # bines de ~10 Hz en DSD64: el entorno de DC omitido es de ~0,2 kHz
    nbits = nseg * 16
    a, b, _ = disenar_lazo(orden, fs, _banda_por_tasa(mult), 1.3)
    bits, inest, _ = modular(entrada_continua(valor, nbits), a, b)
    if inest is not None:
        return args, None
    esp = medir.Espectro(bits, fs, nseg)
    r = esp.radio_tono()
    pic = esp.espurios(esp.df * (r + 3), 20e3, 0.0, r)[:3]
    return args, [(f, d, medir.db(esp.potencia_tono(f, 3))) for f, d in pic]


def espurios_bajos(nombres):
    """Tonos de reposo con continuas de 0 a 1e-5, desde ~0,2 kHz (max|H| = 1,3)."""
    tareas = [(TASAS[n], o, v) for n in nombres for o in (5, 7) for v in (0.0, 1e-3, 1e-4, 1e-5)]
    print("# MEDIDO: tonos espurios desde ~0,2 kHz hasta 20 kHz, continua 0 a 1e-5, nseg=2^18, 2^22 bits, max|H|=1,3")
    with ProcessPoolExecutor() as ex:
        for (mult, orden, valor), pics in ex.map(_tarea_espurios_bajos, tareas):
            nombre = [k for k, v in TASAS.items() if v == mult][0]
            if pics is None:
                print("%-8s orden %d dc=%-6g INESTABLE" % (nombre, orden, valor))
                continue
            print("%-8s orden %d dc=%-6g " % (nombre, orden, valor) + "; ".join(
                "%.0f Hz +%.1f dB (%.1f dB)" % t for t in pics))
            sys.stdout.flush()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        raise SystemExit(2)
    if sys.argv[1] == "calibrar":
        calibrar()
    elif sys.argv[1] == "nivel":
        nivel(sys.argv[2:] or ["DSD64", "DSD128", "DSD256", "DSD512"])
    elif sys.argv[1] == "costo_h":
        costo_h(sys.argv[2:] or ["DSD64", "DSD128"])
    elif sys.argv[1] == "espurios_bajos":
        espurios_bajos(sys.argv[2:] or ["DSD64", "DSD128"])
    elif sys.argv[1] == "espurios":
        espurios(sys.argv[2:] or ["DSD64", "DSD128", "DSD256"])
    elif sys.argv[1] == "e2":
        e2(sys.argv[2:] or ["DSD64", "DSD128", "DSD256", "DSD512"])
    else:
        print(__doc__)
        raise SystemExit(2)
