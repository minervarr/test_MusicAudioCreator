#!/usr/bin/env python3
"""Ayuda de transcripcion (no es parte del producto): escribe
assets/lacrimosa_andre.musicxml, la lectura de los compases 1-8 del Lacrimosa
de Mozart hecha directamente sobre la edicion de Andre (assets, PDF pp. 55-56).

NO se lee de la tabla vieja (lacrimosa_c1_8.py): se leyo la imagen del escaneo a
resolucion completa, pauta por pauta. Cada nota dudosa lleva color rojo en el
MusicXML y esta listada en DUDOSAS. El estado de verificacion por voz esta en
docs/09_lectura_andre.tex.

Unidad: divisions=2 por negra, asi una corchea = 1 y un compas de 12/8 = 12.
Los PDF del autor no se tocan. Uso: python3 -I lacrimosa_musicxml.py > salida.musicxml
"""
import sys
from xml.sax.saxutils import escape

KEY = {'B': -1}                     # armadura de Fa mayor: un bemol (Si)
ROJO = '#C00000'

def pitch(n):
    step = n[0]; i = 1; alter = 0
    if n[i] == '#': alter = 1; i += 1
    elif n[i] == 'b': alter = -1; i += 1
    return step, alter, int(n[i:])

# Lyrics: (texto, silabico). Mismo texto para todas las voces.
LA, CRY, MO, SA = ('La', 'begin'), ('cry', 'middle'), ('mo', 'middle'), ('sa', 'end')
DI, ES, IL, LA2 = ('di', 'begin'), ('es', 'end'), ('il', 'begin'), ('la', 'end')
QUA, RE, SUR, GET = ('qua', 'single'), ('re', 'begin'), ('sur', 'middle'), ('get', 'end')
EX, FA, VIL, LA3 = ('ex', 'single'), ('fa', 'begin'), ('vil', 'middle'), ('la', 'end')
JU, DI2, CAN, DUS = ('ju', 'begin'), ('di', 'middle'), ('can', 'middle'), ('dus', 'end')
HO, MO2, RE2, US = ('ho', 'begin'), ('mo', 'end'), ('re', 'begin'), ('us', 'end')

# Cada evento: (slot, duracion en corcheas, nota, letra o None, dudosa)
def ev(slot, dur, nota, ly=None, dud=False):
    return (slot, dur, nota, ly, dud)

def cuatro(dur, notas, lys, slots=(0, 3, 6, 9), dud_ultima=False):
    out = []
    for k, (s, n) in enumerate(zip(slots, notas)):
        out.append(ev(s, dur, n, lys[k], dud_ultima and k == len(notas) - 1))
    return out

S34 = lambda a, b, c, d, e: [ev(0, 4, a, LA), ev(4, 1, b, CRY), ev(5, 1, c), ev(6, 3, d, MO), ev(9, 1, e, SA)]
S4b = lambda a, b, c, d, e: [ev(0, 4, a, DI), ev(4, 1, b, ES), ev(5, 1, c), ev(6, 3, d, IL), ev(9, 1, e, LA2)]

PARTES = [
 # id, nombre impreso, clave (signo, linea), compases {n: [eventos]}, dinamica inicial en compas
 ('P1', 'Violini I', ('G', 2), 1, {
    1: [ev(s, 1, n) for s, n in zip((1, 2, 4, 5, 7, 8, 10, 11), ('C#5', 'D5', 'A5', 'Bb5', 'D5', 'C#5', 'C6', 'Bb5'))],
    2: [ev(s, 1, n) for s, n in zip((1, 2, 4, 5, 7, 8, 10, 11), ('A5', 'D6', 'Bb5', 'G5', 'E5', 'F5', 'A5', 'C#5'))]}),
 ('P2', 'Violini II', ('G', 2), 1, {
    1: [ev(s, 2, n) for s, n in zip((0, 3, 6, 9), ('F4', 'A4', 'G4', 'C#5'))],
    2: [ev(s, 2, n) for s, n in zip((0, 3, 6, 9), ('D5', 'E4', 'D4', 'G4'))]}),
 ('P3', 'Viola', ('C', 3), 1, {
    1: [ev(s, 2, n) for s, n in zip((0, 3, 6, 9), ('D4', 'F4', 'E4', 'G4'))],
    2: [ev(s, 2, n) for s, n in zip((0, 3, 6, 9), ('F4', 'G3', 'A3', 'A3'))]}),
 ('P4', 'Canto', ('C', 1), 3, {
    3: S34('A4', 'F5', 'D5', 'D5', 'C#5'), 4: S4b('A4', 'F5', 'D5', 'D5', 'C#5'),
    5: cuatro(1, ['D4', 'E4', 'F4', 'G4'], [QUA, RE, SUR, GET]),
    6: cuatro(1, ['A4', 'B4', 'C5', 'D5'], [EX, FA, VIL, LA3]),
    7: cuatro(3, ['Eb5', 'E5', 'F5', 'F#5'], [JU, DI2, CAN, DUS]),
    8: [ev(0, 3, 'G5', HO), ev(3, 3, 'G#5', MO2), ev(6, 3, 'A5', RE2), ev(9, 1, 'A4', US)]}),
 ('P5', 'Alto', ('C', 3), 3, {
    3: S34('F4', 'D4', 'A4', 'G4', 'G4'), 4: S4b('F4', 'D4', 'A4', 'G4', 'G4'),
    5: cuatro(1, ['A3', 'C#4', 'D4', 'E4'], [QUA, RE, SUR, GET]),
    6: cuatro(1, ['F4', 'B3', 'E4', 'G4'], [EX, FA, VIL, LA3]),
    7: cuatro(3, ['G4', 'G4', 'F4', 'A4'], [JU, DI2, CAN, DUS]),
    8: [ev(0, 3, 'G4', HO), ev(3, 3, 'C5', MO2), ev(6, 3, 'C5', RE2), ev(9, 1, 'C#5', US)]}),   # corregido: la tabla vieja decia D5 D5 (medido y confirmado a zoom)
 ('P6', 'Tenore', ('C', 4), 3, {
    3: S34('D4', 'A3', 'F3', 'B3', 'A3'),
    4: [ev(0, 5, 'A3', DI), ev(5, 1, 'F3', ES), ev(6, 3, 'B3', IL), ev(9, 1, 'A3', LA2)],  # corregido: la tabla vieja lo ponia una corchea antes
    5: cuatro(1, ['F3', 'A3', 'A3', 'C4'], [QUA, RE, SUR, GET]),
    6: cuatro(1, ['C4', 'G#3', 'A3', 'B3'], [EX, FA, VIL, LA3], dud_ultima=True),   # 4a nota sobre mancha: B3 natural probable (medicion dio C4 con residuo alto)
    7: cuatro(3, ['C4', 'C4', 'C4', 'Eb4'], [JU, DI2, CAN, DUS]),
    8: [ev(0, 3, 'D4', HO), ev(3, 3, 'F4', MO2), ev(6, 3, 'F4', RE2), ev(9, 1, 'E4', US)]}),
 ('P7', 'Basso', ('F', 4), 3, {
    3: [ev(0, 5, 'D3', LA), ev(5, 1, 'A2', CRY), ev(6, 3, 'E3', MO), ev(9, 1, 'A2', SA)],   # corregido: la tabla vieja decia D3 en la 2a nota
    4: [ev(0, 5, 'D3', DI), ev(5, 1, 'D3', ES), ev(6, 3, 'E3', IL), ev(9, 1, 'A2', LA2)],
    5: cuatro(1, ['D3', 'A2', 'D3', 'C3'], [QUA, RE, SUR, GET]),
    6: cuatro(1, ['F3', 'E3', 'A2', 'G2'], [EX, FA, VIL, LA3]),
    7: cuatro(3, ['C3', 'Bb3', 'A3', 'C4'], [JU, DI2, CAN, DUS]),
    8: [ev(0, 3, 'B3', HO), ev(3, 3, 'Bb3', MO2), ev(6, 3, 'A3', RE2), ev(9, 1, 'A3', US)]}),
 # Organo/Bassi: pauta propia (negras + silencio de corchea en cada pulso); NO dobla al bajo en los compases 3-4.
 ('P8', 'Organo / Bassi', ('F', 4), 3, {
    3: cuatro(2, ['D3', 'F3', 'E3', 'A2'], [None] * 4), 4: cuatro(2, ['D3', 'F3', 'E3', 'A2'], [None] * 4),
    5: cuatro(2, ['D3', 'A2', 'D3', 'C3'], [None] * 4), 6: cuatro(2, ['F3', 'E3', 'A2', 'G2'], [None] * 4),
    7: cuatro(2, ['C3', 'Bb3', 'A3', 'C4'], [None] * 4),
    8: cuatro(2, ['B3', 'Bb3', 'A3', 'A2'], [None] * 4)}),
]
VOCES_Y_ORGANO = {'P4', 'P5', 'P6', 'P7', 'P8'}
LIGADURAS = {('P1', 1): (1, 4, 10), ('P1', 2): (1, 4, 7, 10)}   # inicios de ligadura de fraseo (pares de corcheas)
PAGINA = {1: ('45', '33'), 7: ('46', None)}
# Inicios (en corcheas dentro del compas) de cada par de corcheas unidas por una barra: la figura en 'slot' y la de 'slot+1'.
BARRAS = {('P1', 1): (1, 4, 7, 10), ('P1', 2): (1, 4, 7, 10),
          ('P4', 3): (3,), ('P4', 4): (3,), ('P5', 3): (3,), ('P5', 4): (3,), ('P6', 3): (3,)}
# Orientacion de las ligaduras de union (arco por encima o por debajo), leida de la imagen.
ORIENT = {('P4', 3): 'over', ('P4', 4): 'over', ('P5', 3): 'over', ('P5', 4): 'over', ('P6', 3): 'over',
          ('P6', 4): 'under', ('P7', 3): 'under', ('P7', 4): 'under'}
# Pautas en blanco de la edicion (4, entre la viola y el canto), sin rotulo ni clave.
EN_BLANCO = ['B1', 'B2', 'B3', 'B4']
import json, os
_plicas_ruta = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'plicas_andre.json')
PLICAS = json.load(open(_plicas_ruta)) if os.path.exists(_plicas_ruta) else {}   # folio impreso al pie; 33 = numero en el encabezado de la p. 55

def partes_de_duracion(dur):
    # 4 = negra con puntillo ligada a corchea; 5 = negra con puntillo ligada a negra
    return {4: [3, 1], 5: [3, 2]}.get(dur, [dur])

def tipo(d):
    return {1: ('eighth', 0), 2: ('quarter', 0), 3: ('quarter', 1)}[d]

def nota_xml(n, d, ly, dud, estado, ligar, beam, lig_frase, plica=None, orient=None):
    step, alter, octv = pitch(n)
    acc = ''
    if estado.get(step, KEY.get(step, 0)) != alter:
        acc = {1: 'sharp', 0: 'natural', -1: 'flat'}[alter]
        estado[step] = alter
    t, dots = tipo(d)
    s = '      <note%s>\n        <pitch><step>%s</step>%s<octave>%d</octave></pitch>\n        <duration>%d</duration>\n' % (
        ' color="%s"' % ROJO if dud else '', step, '<alter>%d</alter>' % alter if alter else '', octv, d)
    if ligar in ('start', 'both'): s += '        <tie type="start"/>\n'
    if ligar in ('stop', 'both'): s += '        <tie type="stop"/>\n'
    s += '        <voice>1</voice>\n        <type>%s</type>\n' % t + ('        <dot/>\n' if dots else '')
    if acc: s += '        <accidental>%s</accidental>\n' % acc
    if plica: s += '        <stem>%s</stem>\n' % plica
    if beam: s += '        <beam number="1">%s</beam>\n' % beam
    nota = ''
    o = ' orientation="%s"' % orient if orient else ''
    if ligar in ('start', 'both'): nota += '<tied type="start"%s/>' % o
    if ligar in ('stop', 'both'): nota += '<tied type="stop"/>'
    if lig_frase: nota += '<slur type="%s" number="1"/>' % lig_frase
    if nota: s += '        <notations>%s</notations>\n' % nota
    if ly: s += '        <lyric number="1"><syllabic>%s</syllabic><text>%s</text></lyric>\n' % (ly[1], escape(ly[0]))
    return s + '      </note>\n'

def silencio(d, oculto=False, medida=False):
    t, dots = tipo(d) if d in (1, 2, 3) else ('whole', 0)
    return '      <note%s>\n        <rest%s/>\n        <duration>%d</duration>\n        <voice>1</voice>\n%s      </note>\n' % (
        ' print-object="no"' if oculto else '', ' measure="yes"' if medida else '', d,
        '' if medida else '        <type>%s</type>\n' % t + ('        <dot/>\n' if dots else ''))

def compas(pid, clave, dinam_en, partes_bar, n):
    eventos = sorted(partes_bar.get(n, []), key=lambda e: e[0])
    out = ['    <measure number="%d">\n' % n]
    if n in PAGINA:
        pn, enc = PAGINA[n]
        out.append('      <print new-page="yes" page-number="%s"/>\n' % pn)
    if n == 1:
        out.append('      <attributes>\n        <divisions>2</divisions>\n        <key><fifths>-1</fifths></key>\n'
                   '        <time><beats>12</beats><beat-type>8</beat-type></time>\n'
                   '        <clef><sign>%s</sign><line>%d</line></clef>\n      </attributes>\n' % clave)
    if n == dinam_en:
        out.append('      <direction placement="below"><direction-type><dynamics><p/></dynamics></direction-type></direction>\n')
    if n == 7 and pid in VOCES_Y_ORGANO:
        out.append('      <direction placement="below"><direction-type><words font-style="italic">cresc.</words></direction-type></direction>\n')
    if not eventos:
        out.append(silencio(12, oculto=True, medida=True))
        out.append('    </measure>\n'); return ''.join(out)
    estado = {}
    pos = 0
    inicios_frase = set(LIGADURAS.get((pid, n), ()))
    inicios_barra = set(BARRAS.get((pid, n), ()))
    idx = 0
    plicas = PLICAS.get(pid, {})
    for (slot, dur, nota, ly, dud) in eventos:
        for _ in range(slot - pos): out.append(silencio(1))
        trozos = partes_de_duracion(dur)
        for k, d in enumerate(trozos):
            lig = None
            if len(trozos) > 1: lig = 'start' if k == 0 else 'stop'
            ini_el = slot + sum(trozos[:k])
            frase = None; beam = None
            if ini_el in inicios_frase: frase = 'start'
            elif (ini_el - 1) in inicios_frase: frase = 'stop'
            if ini_el in inicios_barra and d == 1: beam = 'begin'
            elif (ini_el - 1) in inicios_barra and d == 1: beam = 'end'
            pl = plicas.get('%d:%d' % (n, idx), {}).get('plica')
            out.append(nota_xml(nota, d, ly if k == 0 else None, dud, estado, lig, beam, frase, pl, ORIENT.get((pid, n))))
            idx += 1
        pos = slot + dur
    for _ in range(12 - pos): out.append(silencio(1))
    out.append('    </measure>\n')
    return ''.join(out)

def main():
    o = ['<?xml version="1.0" encoding="UTF-8"?>\n',
         '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" "http://www.musicxml.org/dtds/partwise.dtd">\n',
         '<!-- Lacrymosa (Requiem K. 626), compases 1-8 de Mozart. Lectura directa de la edicion de Andre\n'
         '     (assets/IMSLP963895..., PDF pp. 55-56; folios impresos 45-46). Notas en ROJO = lectura dudosa.\n'
         '     Las pautas en blanco de la edicion (sin rotulo) no se incluyen: no suenan en estos compases.\n'
         '     Estado de verificacion por voz: docs/09_lectura_andre.tex. Generado por tools/transcripcion/lacrimosa_musicxml.py -->\n',
         '<score-partwise version="4.0">\n  <work><work-title>Lacrymosa</work-title></work>\n'
         '  <movement-title>Lacrymosa (Requiem K. 626), compases 1-8, de Mozart</movement-title>\n'
         '  <identification>\n    <creator type="composer">Wolfgang Amadeus Mozart</creator>\n'
         '    <source>Edicion de Andre (IMSLP963895-PMLP2751), pp. 55-56 del PDF; cotejo pendiente con el manuscrito Mus.Hs.19057, pp. 71-72</source>\n'
         '    <encoding><software>musicAudioCreator, tools/transcripcion/lacrimosa_musicxml.py</software></encoding>\n  </identification>\n',
         '  <credit page="1"><credit-type>title</credit-type><credit-words justify="center" valign="top" font-weight="bold">LACRYMOSA.</credit-words></credit>\n',
         '  <credit page="1"><credit-type>page number</credit-type><credit-words justify="right" valign="top">33</credit-words></credit>\n',
         '  <credit page="1"><credit-type>folio</credit-type><credit-words justify="center" valign="bottom">(45)</credit-words></credit>\n',
         '  <credit page="1"><credit-type>plate number</credit-type><credit-words justify="right" valign="bottom">5 2 4 6</credit-words></credit>\n',
         '  <credit page="2"><credit-type>folio</credit-type><credit-words justify="center" valign="bottom">(46)</credit-words></credit>\n',
         '  <credit page="2"><credit-type>plate number</credit-type><credit-words justify="right" valign="bottom">5 2 4 7</credit-words></credit>\n',
         '  <part-list>\n']
    for pid, nombre, *_ in PARTES:
        impreso = {'P1': 'Violini', 'P2': 'Violini II'}.get(pid, nombre)
        oculto = ' print-object="no"' if pid == 'P2' else ''   # la edicion rotula solo la 1a pauta de los violines
        o.append('    <score-part id="%s"><part-name%s>%s</part-name></score-part>\n' % (pid, oculto, escape(impreso)))
        if pid == 'P3':
            for b in EN_BLANCO:
                o.append('    <score-part id="%s"><part-name print-object="no">(pauta en blanco sin rotulo)</part-name></score-part>\n' % b)
    o.append('  </part-list>\n')
    def parte_en_blanco(bid):
        r = ['  <part id="%s">\n' % bid]
        for n in range(1, 9):
            r.append('    <measure number="%d">\n' % n)
            if n in PAGINA: r.append('      <print new-page="yes" page-number="%s"/>\n' % PAGINA[n][0])
            if n == 1: r.append('      <attributes><divisions>2</divisions></attributes>\n')
            r.append(silencio(12, oculto=True, medida=True) + '    </measure>\n')
        r.append('  </part>\n'); return ''.join(r)
    for pid, nombre, clave, dinam_en, barras in PARTES:
        o.append('  <part id="%s">\n' % pid)
        for n in range(1, 9): o.append(compas(pid, clave, dinam_en, barras, n))
        o.append('  </part>\n')
        if pid == 'P3': o.extend(parte_en_blanco(b) for b in EN_BLANCO)
    o.append('</score-partwise>\n')
    sys.stdout.write(''.join(o))

if __name__ == '__main__':
    main()
