#!/usr/bin/env python3
"""Corta un fragmento corto de una pieza .nava para exportarlo CON precision en poco tiempo (mensaje 127 del autor:
fragmentos muy cortos y formatos basicos mientras no haya una noche entera para la pieza completa).
Ayuda del proyecto, no es el producto. Toma las lineas (tono, organo, piano, viola, pedal, expresion) que empiezan
dentro de [desde, hasta) en unidades del archivo, las corre al tiempo 0 y recorta su duracion (o su fin) a 'hasta'.
Uso: python3 -I tools/fragmento.py <entrada.nava> <desde> <hasta> <salida.nava>    (desde/hasta: fracciones)
Solo biblioteca estandar."""
import re, sys
from fractions import Fraction as F

def main(ent, a, b, sal):
    a, b = F(a), F(b)
    out, stmt = [], []
    lines = open(ent, encoding='utf-8').read().split('\n')
    # join continuation lines
    for l in lines:
        if l[:1] in (' ', '\t') and stmt: stmt[-1] += ' ' + l.strip()
        else: stmt.append(l)
    kept = 0
    for l in stmt:
        code = l.split('#')[0].strip()
        head = code.split(' ')[0] if code else ''
        if head in ('NAVA', 'unidad') or not code:
            if head: out.append(code)
            continue
        kv = dict(re.findall(r'(\w+)=(\S+)', code))
        ini = F(kv['inicio'])
        if not (a <= ini < b): continue
        if head in ('pedal', 'expresion'):
            fin = min(F(kv['fin']), b)
            if head == 'pedal' and fin - ini < F(kv.get('subida', '0')) + F(kv.get('bajada', '0')): continue
            code = re.sub(r'\bfin=\S+', 'fin=%s' % (fin - a), code)
        else:
            dur = min(F(kv['duracion']), b - ini)
            code = re.sub(r'\bduracion=\S+', 'duracion=%s' % dur, code)
            if head == 'viola' and 'ligado' in kv and F(kv['ligado']) > dur: code = re.sub(r'\bligado=\S+', 'ligado=%s' % dur, code)
        code = re.sub(r'\binicio=\S+', 'inicio=%s' % (ini - a), code, count=1)
        out.append(code); kept += 1
    open(sal, 'w', encoding='utf-8').write('# fragmento [%s, %s) de %s (tools/fragmento.py)\n' % (a, b, ent) + '\n'.join(out) + '\n')
    print('%d lineas en %s' % (kept, sal))

if __name__ == '__main__': main(*sys.argv[1:5])
