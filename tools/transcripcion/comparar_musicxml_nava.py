#!/usr/bin/env python3
"""Ayuda de verificacion (no es parte del producto): compara la lectura de la
edicion de Andre (assets/lacrimosa_andre.musicxml) con examples/lacrimosa/v1-fiel.nava,
voz por voz, y lista cada diferencia (inicio, duracion, altura).
Uso: python3 -I comparar_musicxml_nava.py assets/lacrimosa_andre.musicxml examples/lacrimosa/v1-fiel.nava
Solo biblioteca estandar de Python."""
import math, re, sys
import xml.etree.ElementTree as ET

STEP = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
NOMBRE = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B']

def nombre(m): return '%s%d' % (NOMBRE[m % 12], m // 12 - 1)

def leer_xml(ruta):
    partes = []
    for p in ET.parse(ruta).getroot().iter('part'):
        notas, pend, rojo = [], {}, set()
        for m in p.iter('measure'):
            base = (int(m.get('number')) - 1) * 12
            t = 0
            for n in m.findall('note'):
                d = int(n.find('duration').text)
                pt = n.find('pitch')
                if pt is not None:
                    alter = int(pt.findtext('alter', '0'))
                    midi = 12 * (int(pt.findtext('octave')) + 1) + STEP[pt.findtext('step')] + alter
                    ties = {x.get('type') for x in n.findall('tie')}
                    ini = base + t
                    if 'stop' in ties and midi in pend:
                        i0, d0 = pend.pop(midi); notas.append((i0, d0 + d, midi));
                        if 'start' in ties: pend[midi] = (i0, d0 + d); notas.pop()
                    elif 'start' in ties: pend[midi] = (ini, d)
                    else: notas.append((ini, d, midi))
                    if n.get('color'): rojo.add((ini, midi))
                t += d
        partes.append((p.get('id'), sorted(notas), rojo))
    return partes

def leer_nava(ruta):
    partes, actual = [], None
    for l in open(ruta, encoding='utf-8'):
        if l.startswith('# ---'):
            actual = []; partes.append(actual)
        elif l.startswith('tono ') and actual is not None:
            c = dict(x.split('=', 1) for x in l.split('#')[0].split()[1:])
            midi = round(69 + 12 * math.log2(float(c['frecuencia']) / 440))
            actual.append((int(c['inicio']), int(c['duracion']), midi))
    return [sorted(p) for p in partes]

def main():
    xml, nava = [x for x in leer_xml(sys.argv[1]) if not x[0].startswith('B')], leer_nava(sys.argv[2])   # B* = pautas en blanco
    total = 0
    for (pid, a, rojo), b in zip(xml, nava):
        solo_a = [x for x in a if x not in b]; solo_b = [x for x in b if x not in a]
        print('%s: %d notas en la partitura leida, %d en el .nava; %d distintas' % (pid, len(a), len(b), len(solo_a) + len(solo_b)))
        for i, d, m in solo_a: print('   partitura: c.%d corchea %d dur %d %s%s' % (i // 12 + 1, i % 12, d, nombre(m), '  (DUDOSA)' if (i, m) in rojo else ''))
        for i, d, m in solo_b: print('   .nava:     c.%d corchea %d dur %d %s' % (i // 12 + 1, i % 12, d, nombre(m)))
        total += len(solo_a) + len(solo_b)
    print('Diferencias en total: %d' % total)

if __name__ == '__main__':
    main()
