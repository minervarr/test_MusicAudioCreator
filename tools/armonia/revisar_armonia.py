#!/usr/bin/env python3
"""Revisor de armonia: lee notas (.mid o .nava) y escribe CONSEJOS de teoria musical. Solo biblioteca estandar.

NUNCA cambia ni bloquea nada: un artista puede romper una regla a proposito. Cada mensaje dice que vio, cuantas veces, donde y
por que podria ser un error (de transcripcion o de escritura) o una decision valida. Siempre sale con codigo 0.

Uso:  python3 -I tools/armonia/revisar_armonia.py ARCHIVO.mid|ARCHIVO.nava [--bpm 129] [--fase 0.004] [--max-ejemplos 5]
  --bpm/--fase : con ellos los tiempos se dan como compas:pulso y se revisan los acordes por compas (4/4).
  .nava: se leen las lineas con inicio=, duracion= y frecuencia= (unidad = la linea `unidad 1/N`); se ignoran las de glisando
         `desde=` (percusion) y las fuera de 27-4200 Hz (hi-hats). Para revisar solo una parte, pasarle un .mid de esa parte.
Revisa: tonalidad y modo, notas fuera de la escala, duplicados armonicos (sobretonos tomados por notas), fragmentacion,
disonancias largas, quintas/octavas paralelas entre las voces extremas, saltos melodicos y acordes por compas.
"""
import argparse, math, os, re, sys, collections

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'transcripcion'))
from midi_a_nava import leer_midi

NOM = ['Do', 'Do#', 'Re', 'Mib', 'Mi', 'Fa', 'Fa#', 'Sol', 'Lab', 'La', 'Sib', 'Si']
ESCALAS = {'mayor': [0, 2, 4, 5, 7, 9, 11], 'menor natural': [0, 2, 3, 5, 7, 8, 10], 'dorico': [0, 2, 3, 5, 7, 9, 10],
           'frigio': [0, 1, 3, 5, 7, 8, 10], 'lidio': [0, 2, 4, 6, 7, 9, 11], 'mixolidio': [0, 2, 4, 5, 7, 9, 10],
           'locrio': [0, 1, 3, 5, 6, 8, 10], 'menor armonica': [0, 2, 3, 5, 7, 8, 11], 'frigio dominante': [0, 1, 4, 5, 7, 8, 10]}
ACORDES = {'': (0, 4, 7), 'm': (0, 3, 7), 'dim': (0, 3, 6), 'aug': (0, 4, 8), 'sus2': (0, 2, 7), 'sus4': (0, 5, 7),
           '7': (0, 4, 7, 10), 'maj7': (0, 4, 7, 11), 'm7': (0, 3, 7, 10), '5': (0, 7)}
SOBRETONOS = {12: 2, 19: 3, 24: 4, 28: 5, 31: 6}   # semitonos sobre la nota fundamental -> numero de armonico


def cargar(path):
    """-> lista de (inicio_s, fin_s, altura_midi, fuerza 1..127)"""
    if path.lower().endswith(('.mid', '.midi')):
        return [(s, e, n, v) for s, e, n, v in leer_midi(path)]
    texto = open(path, encoding='utf-8').read()
    m = re.search(r'^unidad\s+(\d+)\s*/\s*(\d+)', texto, re.M)
    u = int(m.group(1)) / int(m.group(2)) if m else 1.0
    crudas = []
    for l in texto.splitlines():
        if l.startswith('#') or 'desde=' in l: continue
        kv = dict(re.findall(r'(\w+)=(\S+)', l.split('#')[0]))
        if not {'inicio', 'duracion', 'frecuencia'} <= kv.keys(): continue
        try:
            ini, dur, f = float(eval(kv['inicio'])) * u, float(eval(kv['duracion'])) * u, float(kv['frecuencia'])
            vol = float(kv.get('volumen', '-12').split('>')[0])
        except Exception: continue
        if not 27 <= f <= 4200: continue
        crudas.append((ini, ini + dur, round(69 + 12 * math.log2(f / 440)), 10 ** (vol / 20)))
    mx = max((c[3] for c in crudas), default=1.0)
    return [(s, e, p, max(1, round(127 * v / mx))) for s, e, p, v in crudas]


def peso_clases(notas):
    h = [0.0] * 12
    for s, e, p, v in notas: h[p % 12] += (e - s) * v
    t = sum(h) or 1.0
    return [x / t for x in h]


def escala_probable(notas):
    """-> (tonica, nombre, cobertura, lista de las otras escalas con las mismas notas). El modo se desempata por el bajo."""
    h = peso_clases(notas)
    bajo = [0.0] * 12
    for s, e, p, v in notas:
        if p <= 47: bajo[p % 12] += (e - s) * v
    tb = sum(bajo) or 1.0
    bajo = [x / tb for x in bajo]
    primera = min(notas)[2] % 12 if notas else 0
    cand = []
    for t in range(12):
        for nom, ev in ESCALAS.items():
            cob = sum(h[(t + g) % 12] for g in ev)
            cand.append((cob + 0.5 * bajo[t] + 0.15 * bajo[(t + 7) % 12] + (0.05 if primera == t else 0), cob, t, nom))
    cand.sort(reverse=True)
    mejor = cand[0]
    iguales = [(NOM[t] + ' ' + n) for sc, cob, t, n in cand[1:6] if abs(cob - mejor[1]) < 1e-9]
    return mejor[2], mejor[3], mejor[1], iguales


def fuera_de_escala(notas, tonica, nombre):
    ev = {(tonica + g) % 12 for g in ESCALAS[nombre]}
    return [n for n in notas if n[2] % 12 not in ev]


def duplicados_armonicos(notas, tol_ini=0.04, tol_fin=0.06, factor=0.8):
    """Notas que estan a 12/19/24/28/31 semitonos sobre otra mas fuerte que suena a la vez: pueden ser sobretonos tomados por notas."""
    ns = sorted(notas); out = []
    for i, (s, e, p, v) in enumerate(ns):
        for s2, e2, p2, v2 in ns:
            if s2 > s + tol_ini: break
            if p - p2 in SOBRETONOS and s2 >= s - 5 and e2 >= e - tol_fin and v2 >= v * factor and (s2, e2, p2, v2) != (s, e, p, v):
                out.append((s, e, p, v, p2)); break
    return out


def repetidas_fragmentadas(notas, hueco=0.04):
    """Misma altura repetida con un hueco menor a `hueco` s: una nota larga cortada en pedazos."""
    por = collections.defaultdict(list)
    for n in sorted(notas): por[n[2]].append(n)
    out = []
    for p, l in por.items():
        for a, b in zip(l, l[1:]):
            if 0 <= b[0] - a[1] < hueco: out.append((a, b))
    return out


def disonancias(notas, minimo=0.15):
    """Pares que suenan juntos >= `minimo` s a segunda menor / septima mayor (clase 1) o tritono (clase 6)."""
    ns = sorted(notas); out = []
    for i, a in enumerate(ns):
        for b in ns[i + 1:]:
            if b[0] >= a[1] - minimo: break
            ov = min(a[1], b[1]) - b[0]
            if ov < minimo or a[2] == b[2]: continue
            ic = abs(a[2] - b[2]) % 12
            if ic in (1, 11, 6): out.append((b[0], ov, a[2], b[2], 'segunda menor/septima mayor' if ic in (1, 11) else 'tritono'))
    return out


def voces_extremas(notas):
    """En cada ataque: (tiempo, nota mas grave sonando, nota mas aguda sonando)."""
    ns = sorted(notas); out = []
    for t in sorted({n[0] for n in ns}):
        vivas = [n[2] for n in ns if n[0] <= t + 1e-9 < n[1]]
        if vivas: out.append((t, min(vivas), max(vivas)))
    return out


def paralelas(notas):
    ex = voces_extremas(notas); out = []
    for (t0, b0, a0), (t1, b1, a1) in zip(ex, ex[1:]):
        if (b1 - b0) * (a1 - a0) <= 0 or b0 == b1: continue       # no se mueven en la misma direccion
        i0, i1 = (a0 - b0) % 12, (a1 - b1) % 12
        if i0 == i1 and i0 in (0, 7) and a0 - b0 >= 7: out.append((t1, 'octavas' if i0 == 0 else 'quintas', b0, b1, a0, a1))
    return out


def saltos(notas):
    """Linea aguda (la nota mas aguda en cada ataque): pasos, saltos y saltos mayores que una octava."""
    ex = voces_extremas(notas); lin = [a for _, _, a in ex]
    d = [abs(y - x) for x, y in zip(lin, lin[1:]) if y != x]
    if not d: return 0, 0, 0, 0
    return len(d), sum(1 for x in d if x <= 2), sum(1 for x in d if x > 7), sum(1 for x in d if x > 12)


def acordes_por_compas(notas, bpm, fase):
    per = 4 * 60.0 / bpm; barras = collections.defaultdict(lambda: [0.0] * 12); bajo = collections.defaultdict(lambda: [0.0] * 12)
    for s, e, p, v in notas:
        t = s
        while t < e - 1e-9:
            k = int(math.floor((t - fase) / per))
            if fase + (k + 1) * per <= t + 1e-9: k += 1          # el redondeo no debe dejar el tiempo parado en un limite de compas
            te = min(e, fase + (k + 1) * per)
            barras[k][p % 12] += (te - t) * v
            if p <= 47: bajo[k][p % 12] += (te - t) * v
            t = te
    res = []
    for k in sorted(barras):
        h = barras[k]; tot = sum(h) or 1.0
        mejor = None
        for r in range(12):
            for nom, iv in ACORDES.items():
                cob = sum(h[(r + g) % 12] for g in iv) / tot
                sc = cob - 0.04 * (len(iv) - 3) ** 2 + (0.06 if bajo[k][r] == max(bajo[k]) and max(bajo[k]) > 0 else 0)
                if mejor is None or sc > mejor[0]: mejor = (sc, r, nom, cob)
        res.append((k + 1, mejor[1], mejor[2], mejor[3], max(range(12), key=lambda c: bajo[k][c]) if max(bajo[k]) > 0 else None))
    return res


def clases_por_compas(notas, bpm, fase):
    """{compas: conjunto de clases de altura del acorde de ese compas}"""
    return {k: {(r + g) % 12 for g in ACORDES[n]} for k, r, n, _, _ in acordes_por_compas(notas, bpm, fase)}


def periodo_del_bucle(acs, maximo=16, umbral=0.75):
    """Menor P tal que la fundamental del compas k es la del k+P en >= `umbral` de los compases (las variaciones puntuales no lo rompen); None si no hay bucle."""
    raices = [r for _, r, _, _, _ in acs]
    for P in range(1, min(maximo, len(raices) // 2) + 1):
        pares = list(zip(raices, raices[P:]))
        if pares and sum(a == b for a, b in pares) / len(pares) >= umbral: return P
    return None


def compas_pulso(t, bpm, fase):
    if bpm is None: return '%d:%04.1f s' % (int(t // 60), t % 60)
    b = (t - fase) * bpm / 60
    return 'c.%d p.%d' % (int(b // 4) + 1, int(b % 4) + 1)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('archivo'); a.add_argument('--bpm', type=float); a.add_argument('--fase', type=float, default=0.0)
    a.add_argument('--max-ejemplos', type=int, default=5)
    o = a.parse_args()
    notas = cargar(o.archivo)
    if not notas: raise SystemExit('no encontre notas en %s' % o.archivo)
    T = lambda t: compas_pulso(t, o.bpm, o.fase)
    ej = lambda lst, f: '; '.join(f(x) for x in lst[:o.max_ejemplos]) + (' ...' if len(lst) > o.max_ejemplos else '')
    msgs = []
    def nota(txt): msgs.append(('NOTA', txt))
    def aviso(txt): msgs.append(('AVISO', txt))
    dur = max(n[1] for n in notas) - min(n[0] for n in notas)
    print('%s: %d notas, %.1f s, alturas %d-%d (%s%d a %s%d)' % (os.path.basename(o.archivo), len(notas), dur, min(n[2] for n in notas), max(n[2] for n in notas),
          NOM[min(n[2] for n in notas) % 12], min(n[2] for n in notas) // 12 - 1, NOM[max(n[2] for n in notas) % 12], max(n[2] for n in notas) // 12 - 1))

    t, nom, cob, iguales = escala_probable(notas)
    nota('Tonalidad probable: %s %s (%.0f %% del tiempo dentro de la escala)%s.' % (NOM[t], nom, 100 * cob,
         ' Misma escala vista desde otra tonica: ' + ', '.join(iguales) + ' (el bajo decide).' if iguales else ''))
    fe = fuera_de_escala(notas, t, nom)
    just = []
    if o.bpm and fe:
        cl = clases_por_compas(notas, o.bpm, o.fase); per = 4 * 60.0 / o.bpm
        for n in list(fe):
            if n[2] % 12 in cl.get(int(math.floor((n[0] - o.fase) / per)) + 1, ()): just.append(n); fe.remove(n)
        if just:
            cuenta = collections.Counter(NOM[n[2] % 12] for n in just)
            nota('%d notas fuera de la escala estan JUSTIFICADAS por el acorde de su compas (%s): suele ser la sensible o una alteracion de la armonia, no un error.'
                 % (len(just), ', '.join('%d %s' % (v, k) for k, v in cuenta.items())))
    if fe:
        largo = [n for n in fe if n[1] - n[0] >= 0.25]
        (aviso if largo else nota)('%d notas (%.1f %% del tiempo) fuera de %s %s y de su acorde; %d duran >= 0.25 s. Si es cromatismo a proposito, ignora esto; si no, suelen ser errores de la transcripcion. Ejemplos: %s.'
            % (len(fe), 100 * sum(n[1] - n[0] for n in fe) / max(sum(n[1] - n[0] for n in notas), 1e-9), NOM[t], nom, len(largo),
               ej(sorted(fe, key=lambda n: -(n[1] - n[0])), lambda n: '%s%d en %s' % (NOM[n[2] % 12], n[2] // 12 - 1, T(n[0])))))
    elif not just:
        nota('Ninguna nota fuera de la escala.')

    d = duplicados_armonicos(notas)
    if d:
        aviso('%d notas (%.0f %%) estan 1, 1.5 o 2 octavas sobre otra mas fuerte que suena a la vez: pueden ser SOBRETONOS tomados por notas (comun al transcribir un sintetizador brillante). Si es una octava doblada a proposito, ignora esto. Ejemplos: %s.'
              % (len(d), 100 * len(d) / len(notas), ej(d, lambda x: '%s%d sobre %s%d en %s' % (NOM[x[2] % 12], x[2] // 12 - 1, NOM[x[4] % 12], x[4] // 12 - 1, T(x[0])))))
    fr = repetidas_fragmentadas(notas)
    cortas = [n for n in notas if n[1] - n[0] < 0.06]
    if fr or cortas:
        aviso('%d notas repetidas con un hueco < 40 ms (una nota larga cortada en pedazos) y %d notas de menos de 60 ms. Suena entrecortado, no continuo. Ejemplos: %s.'
              % (len(fr), len(cortas), ej(fr, lambda x: '%s%d en %s' % (NOM[x[0][2] % 12], x[0][2] // 12 - 1, T(x[0][0])))))
    ds = disonancias(notas)
    if ds:
        tot = sum(x[1] for x in ds); cuenta = collections.Counter(x[4] for x in ds)
        nota('%d choques largos (>= 0.15 s) de %s, %.1f s en total. En modos como el frigio la segunda menor es el color propio; si no, revisa. Ejemplos: %s.'
             % (len(ds), ' y '.join('%d de %s' % (v, k) for k, v in cuenta.items()), tot, ej(ds, lambda x: '%s%d con %s%d en %s' % (NOM[x[2] % 12], x[2] // 12 - 1, NOM[x[3] % 12], x[3] // 12 - 1, T(x[0])))))
    pq = paralelas(notas)
    if pq:
        nota('%d movimientos paralelos de quintas u octavas entre la voz mas grave y la mas aguda. Es un defecto en armonia clasica y un recurso comun en la musica electronica. Ejemplos: %s.'
             % (len(pq), ej(pq, lambda x: '%s en %s' % (x[1], T(x[0])))))
    n_p, n_g, n_s, n_o = saltos(notas)
    if n_p:
        t_msg = '%d pasos de la linea aguda: %.0f %% por grados conjuntos (<= 2 semitonos), %.0f %% saltos > 7 semitonos, %.0f %% mayores que una octava.' % (n_p, 100 * n_g / n_p, 100 * n_s / n_p, 100 * n_o / n_p)
        if n_o / n_p > 0.12 and d and len(d) / len(notas) > 0.2:
            aviso(t_msg + ' Con tantos posibles sobretonos, esos saltos probablemente no son melodia.')
        elif n_o / n_p > 0.12:
            nota(t_msg + ' Si es un arpegio, los saltos de octava son normales; si debia ser una melodia, revisalo.')
        else:
            nota(t_msg)
    if o.bpm:
        ac = acordes_por_compas(notas, o.bpm, o.fase)
        prog = ' '.join('%s%s' % (NOM[r], n) for _, r, n, _, _ in ac)
        nota('Acordes por compas (4/4, %.1f bpm): %s' % (o.bpm, prog))
        P = periodo_del_bucle(ac)
        if P: nota('Los acordes se REPITEN en un bucle de %d compases: %s.' % (P, ' '.join('%s%s' % (NOM[r], n) for _, r, n, _, _ in ac[:P])))
        dudosos = [x for x in ac if x[3] < 0.75]
        if dudosos: aviso('%d compases sin un acorde claro (< 75 %% de las notas en un acorde conocido): %s.' % (len(dudosos), ', '.join('c.%d' % x[0] for x in dudosos[:12])))
        inv = [x for x in ac if x[4] is not None and x[4] not in [(x[1] + g) % 12 for g in ACORDES[x[2]]]]
        if inv: aviso('%d compases donde el bajo no es una nota del acorde: %s.' % (len(inv), ', '.join('c.%d' % x[0] for x in inv[:12])))
    for nivel, txt in msgs: print('[%s] %s' % (nivel, txt))
    print('Estos mensajes son consejos, no reglas: nada se cambio ni se bloqueo.')


if __name__ == '__main__':
    main()
