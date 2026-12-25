#!/usr/bin/env python3
"""Convierte uno o varios MIDI (por ejemplo, transcripciones de audio del laboratorio) en un .nava que toca cada parte
con un instrumento digital (docs/26). Ayuda del proyecto, no es el producto. Solo biblioteca estandar (msg 133).

Uso:
  python3 -I tools/transcripcion/midi_a_nava.py -o salida.nava [--titulo TEXTO] \\
      --parte ARCHIVO.mid INSTRUMENTO VOLUMEN_DB POSICION "PARAMETROS" [--parte ...]
  INSTRUMENTO: organo | piano | viola. PARAMETROS: lo propio del instrumento, tal cual en el .nava, p. ej.
  "registros=tapada:16,principal:8:-8 ataque=1/50 liberacion=1/10" o "tipo=violin presion=0.5>0.7 vibrato=10".
  VOLUMEN_DB es el de una nota de velocidad 127; las demas bajan 20 log10(v/127) dB.
Tiempos: unidad 1/1000 s, cada comienzo y duracion redondeados al milisegundo (el MIDI transcrito no es mas fino que eso).
Alturas: temperamento igual, La4 = 440 Hz, la frecuencia escrita con 6 decimales, como en las otras versiones.
"""
import argparse, math, struct


def leer_vlq(d, i):
    v = 0
    while True:
        b = d[i]; i += 1
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            return v, i


def leer_midi(path):
    """-> lista de (inicio_s, fin_s, nota, velocidad), sin el canal 10 (bateria)."""
    d = open(path, 'rb').read()
    if d[:4] != b'MThd':
        raise SystemExit('%s: no es un archivo MIDI' % path)
    hl = struct.unpack('>I', d[4:8])[0]
    fmt, ntr, div = struct.unpack('>HHH', d[8:14])
    if div & 0x8000:
        raise SystemExit('%s: division SMPTE no soportada' % path)
    i = 8 + hl
    tempos, eventos = [], []  # (tick, us_por_negra) ; (tick, tipo, canal, nota, vel)
    for _ in range(ntr):
        assert d[i:i + 4] == b'MTrk', path
        ln = struct.unpack('>I', d[i + 4:i + 8])[0]
        j, fin, tick, estado = i + 8, i + 8 + ln, 0, 0
        while j < fin:
            dt, j = leer_vlq(d, j); tick += dt
            b = d[j]
            if b == 0xFF:
                tipo = d[j + 1]; n, j = leer_vlq(d, j + 2)
                if tipo == 0x51:
                    tempos.append((tick, int.from_bytes(d[j:j + 3], 'big')))
                j += n
                continue
            if b in (0xF0, 0xF7):
                n, j = leer_vlq(d, j + 1); j += n
                continue
            if b & 0x80:
                estado = b; j += 1
            st, ch = estado & 0xF0, estado & 0x0F
            if st in (0xC0, 0xD0):
                j += 1
                continue
            a1, a2 = d[j], d[j + 1]; j += 2
            if st == 0x90 and a2 > 0:
                eventos.append((tick, 1, ch, a1, a2))
            elif st == 0x80 or (st == 0x90 and a2 == 0):
                eventos.append((tick, 0, ch, a1, 0))
        i = fin
    tempos.sort()
    if not tempos or tempos[0][0] != 0:
        tempos.insert(0, (0, 500000))

    def seg(t):
        s, t0, us = 0.0, 0, tempos[0][1]
        for tk, u in tempos[1:]:
            if tk >= t: break
            s += (tk - t0) * us / div / 1e6; t0, us = tk, u
        return s + (t - t0) * us / div / 1e6

    abiertas, notas = {}, []
    for tick, on, ch, nota, vel in sorted(eventos, key=lambda e: (e[0], e[1])):
        if ch == 9: continue
        k = (ch, nota)
        if on:
            abiertas.setdefault(k, []).append((tick, vel))
        elif abiertas.get(k):
            t0, v = abiertas[k].pop(0)
            if tick > t0:
                notas.append((seg(t0), seg(tick), nota, v))
    return sorted(notas)


def frecuencia(nota):
    return '%.6f' % (440 * 2 ** ((nota - 69) / 12))


NOMBRES = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('-o', required=True)
    a.add_argument('--titulo', default='transcripcion')
    a.add_argument('--parte', nargs=5, action='append', required=True,
                   metavar=('MIDI', 'INSTRUMENTO', 'VOLUMEN_DB', 'POSICION', 'PARAMETROS'))
    o = a.parse_args()
    out = ['NAVA 1', '# %s' % o.titulo,
           '# Generado por tools/transcripcion/midi_a_nava.py desde transcripciones automaticas (borrador: corregir a oido).',
           '# La4 = 440 Hz, temperamento igual. No editar a mano: regenerar.', 'unidad 1/1000      # milisegundos', '']
    total = 0
    for midi, ins, vol, pos, extra in o.parte:
        if ins not in ('organo', 'piano', 'viola'):
            raise SystemExit('instrumento desconocido: %s' % ins)
        ns = leer_midi(midi)
        out.append('\n# --- %s: %s (%d notas) ---' % (ins, midi.rsplit('/', 1)[-1], len(ns)))
        for s, e, nota, v in ns:
            ini, dur = round(s * 1000), round(e * 1000) - round(s * 1000)
            if dur <= 0: continue
            vdb = float(vol) + 20 * math.log10(max(v, 1) / 127)
            out.append('%s inicio=%d duracion=%d frecuencia=%s %s volumen=%.2f posicion=%s   # %s%d'
                       % (ins, ini, dur, frecuencia(nota), extra, vdb, pos, NOMBRES[nota % 12], nota // 12 - 1))
            total += 1
    open(o.o, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    print('%s: %d notas' % (o.o, total))


if __name__ == '__main__':
    main()
