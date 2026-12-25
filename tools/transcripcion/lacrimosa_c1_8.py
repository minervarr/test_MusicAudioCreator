#!/usr/bin/env python3
"""Ayuda de transcripcion (no es parte del producto): tabla de notas de los
compases 1-8 del Lacrimosa de Mozart -> salida.nava   (v1-fiel esta congelada: no se sobrescribe; ver tools/versiones.py).

Fuente unica: assets/lacrimosa_andre.musicxml (lectura de la edicion de Andre,
verificada por medicion de pixeles; ver docs/09_lectura_andre.tex). Este script
ya no tiene tabla propia: lee el MusicXML, une las ligaduras de union y escribe
el .nava. Uso: python3 -I lacrimosa_c1_8.py assets/lacrimosa_andre.musicxml > salida.nava   (v1-fiel esta congelada: no se sobrescribe; ver tools/versiones.py)
Matices: p de entrada (ya incluido en el volumen base) y cresc. del compas 7
(5 voces): subida escalonada de CRESC_DB decibelios, de forma lineal por el
inicio de cada nota, entre el inicio del c.7 y el final del c.8. El valor es
provisional: el original no marca el punto de llegada. Los volumenes base
se bajaron 2 dB (-19, -17, -23) para que el pico del crescendo no pase de 1.0.
Unidad de tiempo: una corchea (12/8, 12 por compas), 5/12 s (negra con puntillo = 48).
Afinacion: temperamento igual, La4 = 440 Hz (decision provisional).
"""
import sys

SEMI = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}

def freq(name):
    n = SEMI[name[0]]; i = 1
    if name[i] == '#': n += 1; i += 1
    elif name[i] == 'b': n -= 1; i += 1
    midi = 12 * (int(name[i:]) + 1) + n
    f = 440 * 2 ** ((midi - 69) / 12)
    return f"{f:.6f}".rstrip('0').rstrip('.')

import xml.etree.ElementTree as ET

CRESC_DB = 6.0
STEP = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
NOM = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'G#', 'A', 'Bb', 'B']

# timbres: (armonicos, envolvente, volumen dB)
STR = ("1:1,2:1/2,3:1/3,4:1/4", "1/20,1/10,0.8,1/6", -19)
VOZ = ("1:1,2:1/3,3:1/6,4:1/12", "1/10,1/10,0.85,1/5", -17)
ORG = ("1:1,2:1/2,3:1/4,4:1/8", "1/50,0,1,1/10", -23)
# id del MusicXML -> (nombre, posicion, timbre, lleva crescendo)
PARTES = {"P1": ("Violines I", -0.6, STR, False), "P2": ("Violines II", -0.3, STR, False),
          "P3": ("Viola", 0.15, STR, False), "P4": ("Canto (soprano)", -0.4, VOZ, True),
          "P5": ("Alto", -0.15, VOZ, True), "P6": ("Tenor", 0.15, VOZ, True),
          "P7": ("Bajo", 0.4, VOZ, True), "P8": ("Organo y bajos (pauta propia)", 0.55, ORG, True)}

def freq(midi):
    f = 440 * 2 ** ((midi - 69) / 12)
    return f"{f:.6f}".rstrip('0').rstrip('.')

def nombre(m): return '%s%d' % (NOM[m % 12], m // 12 - 1)

def leer(ruta):
    """{id: [(inicio, duracion, midi)]} con las ligaduras de union ya unidas."""
    res = {}
    for p in ET.parse(ruta).getroot().iter('part'):
        notas, pend = [], {}
        for m in p.iter('measure'):
            base = (int(m.get('number')) - 1) * 12; t = 0
            for n in m.findall('note'):
                d = int(n.find('duration').text); pt = n.find('pitch')
                if pt is not None:
                    midi = 12 * (int(pt.findtext('octave')) + 1) + STEP[pt.findtext('step')] + int(pt.findtext('alter', '0'))
                    ties = {x.get('type') for x in n.findall('tie')}
                    if 'stop' in ties and midi in pend:
                        e = pend.pop(midi); e[1] += d
                        if 'start' in ties: pend[midi] = e
                    else:
                        e = [base + t, d, midi]; notas.append(e)
                        if 'start' in ties: pend[midi] = e
                t += d
        res[p.get('id')] = [tuple(e) for e in notas]
    return res

def main(ruta):
    datos = leer(ruta)
    out = ["NAVA 0",
           "# Lacrimosa (Requiem K. 626), compases 1-8: lo unico que escribio Mozart.",
           "# Fuente: assets/lacrimosa_andre.musicxml (edicion de Andre, medida por pixeles).",
           "# Falta que el autor la oiga y la coteje. La4 = 440 Hz, temperamento igual.",
           f"# Cresc. del c.7 en voces y organo: +{CRESC_DB:g} dB escalonados (valor provisional).",
           "# Generado por tools/transcripcion/lacrimosa_c1_8.py; no editar a mano.",
           "unidad 5/12      # una corchea de 12/8; la negra con puntillo = 48 por minuto", ""]
    for pid, (nom, pos, (harm, env, vol), cresc) in PARTES.items():
        out.append(f"# --- {nom} ---")
        for ini, d, midi in sorted(datos[pid]):
            v = vol
            if cresc and ini >= 72:
                v = vol + CRESC_DB * (ini - 72) / 24.0
            out.append(f"tono inicio={ini} duracion={d} frecuencia={freq(midi)} volumen={v:.2f} "
                       f"posicion={pos} armonicos={harm} envolvente={env}   # c.{ini // 12 + 1} {nombre(midi)}")
        out.append("")
    sys.stdout.write("\n".join(out))

if __name__ == '__main__':
    main(sys.argv[1])
