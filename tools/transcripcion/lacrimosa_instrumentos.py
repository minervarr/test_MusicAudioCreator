#!/usr/bin/env python3
"""Genera las versiones de la Lacrimosa con los instrumentos digitales (docs/26) desde la v1-fiel (las mismas notas,
leidas de examples/lacrimosa/v1-fiel.nava, que sale del MusicXML verificado). Ayuda del proyecto, no es el producto.
  v4-viola-organo: violines, viola y bajos en viola; coro y continuo en organo (cada voz con su registro y lugar).
  v5-piano: todo en piano, con pedal derecho por cada tiempo (negra con puntillo).
  v6-completa (msg 131): todos los instrumentos que hay: v4 entera mas el piano doblando la linea del continuo
    (Organo/Bassi, el papel historico del teclado), con pedal derecho por tiempo.
Uso (desde la raiz): python3 -I tools/transcripcion/lacrimosa_instrumentos.py <salida_v4.nava> <salida_v5.nava> [<salida_v6.nava>]
Solo biblioteca estandar."""
import re, sys

def leer_v1():
    sec, notas = None, []
    for l in open('examples/lacrimosa/v1-fiel.nava', encoding='utf-8'):
        m = re.match(r'# --- (.*) ---', l)
        if m: sec = m.group(1); continue
        if not l.startswith('tono'): continue
        kv = dict(re.findall(r'(\w+)=(\S+)', l.split('#')[0]))
        com = l.split('#', 1)[1].strip() if '#' in l else ''
        notas.append((sec, kv, com))
    return notas

def mitad(f):   # one octave below, exact decimal text
    from decimal import Decimal
    return str(Decimal(f) / 2)

CABEZA = """NAVA 1
# Lacrimosa (Requiem K. 626), compases 1-8, con los INSTRUMENTOS DIGITALES de docs/26 (no simulados).
# Las mismas notas que v1-fiel (edicion de Andre, assets/lacrimosa_andre.musicxml). La4 = 440 Hz, temperamento igual.
# Generado por tools/transcripcion/lacrimosa_instrumentos.py; no editar a mano.
unidad 5/12      # una corchea de 12/8
"""

def v4(notas):
    o = [CABEZA.replace('INSTRUMENTOS DIGITALES', 'VIOLA y ORGANO digitales')]
    o.append('# caja expresiva del organo: quieta en -6 dB y abierta hasta 0 dB en los compases 7 y 8 (el llanto mas fuerte)')
    o.append('expresion inicio=0 fin=72 desde=-6 hasta=-6')
    o.append('expresion inicio=72 fin=96 desde=-6 hasta=0\n')
    cuerdas = {'Violines I': ('violin', -0.6, '0.5>0.75'), 'Violines II': ('violin', -0.3, '0.45>0.7'), 'Viola': ('viola', 0.15, '0.45>0.65')}
    coro = {'Canto (soprano)': 'flauta:8,principal:4:-14', 'Alto': 'principal:8:-4,flauta:8:-8',
            'Tenor': 'tapada:8,flauta:4:-10', 'Bajo': 'principal:8,tapada:16:-8'}
    ultimo = None
    for sec, kv, com in notas:
        if sec != ultimo: o.append('\n# --- %s ---' % sec); ultimo = sec
        vol = float(kv['volumen']); pos = kv['posicion']
        base = 'inicio=%s duracion=%s frecuencia=%s' % (kv['inicio'], kv['duracion'], kv['frecuencia'])
        tarde = 'c.7' in com or 'c.8' in com
        if sec in cuerdas:
            tipo, p, pres = cuerdas[sec]
            o.append('viola %s tipo=%s presion=%s arco=0.7>1 vibrato=12 vibrato_retraso=1/4 ataque=1/25 liberacion=1/6 volumen=%.2f posicion=%s   # %s'
                     % (base, tipo, pres, vol - 3, p, com))
        elif sec in coro:
            reg = coro[sec]
            if tarde: reg += ',lengueta:8:-30>-12'   # c.7-8: a reed grows inside each note (a stop that transforms while it sounds)
            o.append('organo %s registros=%s ataque=1/12 liberacion=1/5 volumen=%.2f posicion=%s   # %s' % (base, reg, vol - 2, pos, com))
        else:   # organo y bajos: continuo en organo, bajos en viola (violonchelo a la nota, contrabajo una octava abajo)
            o.append('organo %s registros=principal:8:-6,tapada:16,flauta:4:-12 ataque=1/50 liberacion=1/10 volumen=%.2f posicion=0.55   # %s'
                     % (base, vol + 1, com))
            o.append('viola %s tipo=violonchelo presion=0.55 arco=0.8>1 vibrato=8 vibrato_retraso=1/4 ataque=1/25 liberacion=1/8 volumen=%.2f posicion=0.6'
                     % (base, vol + 1))
            o.append('viola inicio=%s duracion=%s frecuencia=%s tipo=contrabajo presion=0.5 arco=0.8>1 ataque=1/25 liberacion=1/8 volumen=%.2f posicion=0.65'
                     % (kv['inicio'], kv['duracion'], mitad(kv['frecuencia']), vol - 1))
    return '\n'.join(o) + '\n'

def v5(notas):
    o = [CABEZA.replace('INSTRUMENTOS DIGITALES', 'PIANO digital')]
    o.append('# pedal derecho en cada tiempo (negra con puntillo = 3 corcheas), levantado una decima de corchea entre tiempos')
    for k in range(32):
        o.append('pedal inicio=%s fin=%d subida=1/20 bajada=1/20' % ('%d.1' % (3 * k), 3 * k + 3))
    fuerza = {'Violines I': 0.75, 'Canto (soprano)': 0.75}
    ultimo = None
    for sec, kv, com in notas:
        if sec != ultimo: o.append('\n# --- %s ---' % sec); ultimo = sec
        f = fuerza.get(sec, 0.7 if sec.startswith(('Bajo', 'Organo')) else 0.6)
        o.append('piano inicio=%s duracion=%s frecuencia=%s fuerza=%s volumen=%.2f posicion=%s   # %s'
                 % (kv['inicio'], kv['duracion'], kv['frecuencia'], f, float(kv['volumen']) + 1, kv['posicion'], com))
    return '\n'.join(o) + '\n'

def v6(notas):
    o = v4(notas).replace('VIOLA y ORGANO digitales', 'VIOLA, ORGANO y PIANO digitales (todos los que hay)').rstrip('\n').split('\n')
    o.append('\n# --- Piano: dobla la linea del continuo (Organo / Bassi), con pedal derecho por tiempo ---')
    for k in range(32):
        o.append('pedal inicio=%s fin=%d subida=1/20 bajada=1/20' % ('%d.1' % (3 * k), 3 * k + 3))
    for sec, kv, com in notas:
        if not sec.startswith('Organo'): continue
        o.append('piano inicio=%s duracion=%s frecuencia=%s fuerza=0.6 volumen=%.2f posicion=0.45   # %s'
                 % (kv['inicio'], kv['duracion'], kv['frecuencia'], float(kv['volumen']) - 1, com))
    return '\n'.join(o) + '\n'

if __name__ == '__main__':
    n = leer_v1()
    open(sys.argv[1], 'w', encoding='utf-8').write(v4(n))
    open(sys.argv[2], 'w', encoding='utf-8').write(v5(n))
    if len(sys.argv) > 3: open(sys.argv[3], 'w', encoding='utf-8').write(v6(n))
    print('%d notas de la v1-fiel -> %s, %s' % (len(n), sys.argv[1], sys.argv[2]))
