#!/usr/bin/env python3
"""Ayuda de verificacion (no es parte del producto): mide por pixeles las alturas
de las cabezas de nota del escaneo de la edicion de Andre.

1. Binariza la pagina y halla las lineas de cada pauta (proyeccion de filas,
   por ventanas en x para tolerar la inclinacion del escaneo).
2. Aisla las cabezas de nota con una apertura morfologica (quita lineas, plicas y
   barras, que son delgadas; deja las cabezas, que son gruesas).
3. Para cada cabeza calcula su posicion respecto de las 5 lineas y, con la clave
   impresa, la letra y la octava (sin alteracion: eso se confirma a vista).
Uso: python3 -I medir_alturas.py pagina.png [--debug salida.png]
Imprime, por pauta (de arriba abajo), la lista de cabezas de izquierda a derecha:
x, letra+octava, posicion en semilineas (0 = linea inferior), area.
Solo numpy y Pillow."""
import sys
import numpy as np
from PIL import Image, ImageFilter, ImageDraw

LETRAS = 'CDEFGAB'
# letra y octava de la linea inferior de cada clave
BASE = {'G2': ('E', 4), 'C1': ('C', 4), 'C3': ('F', 3), 'C4': ('D', 3), 'F4': ('G', 2)}

def indice(letra, octava): return octava * 7 + LETRAS.index(letra)
def nombre(i): return '%s%d' % (LETRAS[i % 7], i // 7)

def binarizar(ruta):
    g = Image.open(ruta).convert('L')
    a = np.asarray(g, dtype=np.int16)
    # umbral local suave: tinta = bastante mas oscura que el papel de la zona
    fondo = np.asarray(g.filter(ImageFilter.BoxBlur(40)), dtype=np.int16)
    return (a < fondo - 30) & (a < 175)

def agrupar(filas):
    grupos, ini = [], None
    for i, v in enumerate(filas):
        if v and ini is None: ini = i
        if not v and ini is not None: grupos.append((ini, i - 1)); ini = None
    if ini is not None: grupos.append((ini, len(filas) - 1))
    return grupos

def lineas_de_pauta(tinta, x0, x1):
    """Devuelve lista de pautas: cada una = 5 y centrales (arriba->abajo), por ventana."""
    h = tinta.shape[0]
    proy = tinta[:, x0:x1].sum(axis=1) / float(x1 - x0)
    cand = agrupar(proy > 0.30)
    centros = [(a + b) / 2.0 for a, b in cand if b - a < 9]
    pautas, i = [], 0
    while i + 4 < len(centros):
        c = centros[i:i + 5]
        d = np.diff(c)
        if d.max() - d.min() < 0.25 * d.mean() and 14 < d.mean() < 60:
            pautas.append(c); i += 5
        else:
            i += 1
    return pautas

def cabezas(tinta, k=13):
    er = Image.fromarray((tinta * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))
    m = np.asarray(er) > 0
    # componentes conexas (4-vecinos) por barrido simple
    h, w = m.shape
    etiqueta = np.zeros((h, w), dtype=np.int32)
    ys, xs = np.nonzero(m)
    n = 0; res = []
    for y0, x0 in zip(ys, xs):
        if etiqueta[y0, x0]: continue
        n += 1; pila = [(y0, x0)]; etiqueta[y0, x0] = n; pts = []
        while pila:
            y, x = pila.pop(); pts.append((y, x))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                yy, xx = y + dy, x + dx
                if 0 <= yy < h and 0 <= xx < w and m[yy, xx] and not etiqueta[yy, xx]:
                    etiqueta[yy, xx] = n; pila.append((yy, xx))
        p = np.array(pts)
        res.append((p[:, 1].mean(), p[:, 0].mean(), len(pts), p[:, 1].min(), p[:, 1].max(), p[:, 0].min(), p[:, 0].max()))
    return res

def corrida(col):
    """Longitud de la corrida mas larga de True en un vector."""
    mejor = act = 0
    for v in col:
        act = act + 1 if v else 0
        mejor = max(mejor, act)
    return mejor

def plica(tinta, x0, x1, y0, y1, cy, sp):
    """'up' si hay una linea vertical que sube desde el borde derecho; 'down' si baja desde el izquierdo; None si no hay."""
    arriba = max(corrida(tinta[int(y0 - 3.4 * sp):int(cy), x].tolist()[::-1]) for x in range(int(x1) - 3, int(x1) + 5) if 0 <= x < tinta.shape[1])
    abajo = max(corrida(tinta[int(cy):int(y1 + 3.4 * sp), x].tolist()) for x in range(int(x0) - 4, int(x0) + 4) if 0 <= x < tinta.shape[1])
    if max(arriba, abajo) < 1.6 * sp: return None
    return 'up' if arriba >= abajo else 'down'

STEP = {'C': 0, 'D': 1, 'E': 2, 'F': 3, 'G': 4, 'A': 5, 'B': 6}

def esperadas(ruta_xml, parte, c0, c1):
    import xml.etree.ElementTree as ET
    out = []
    for p in ET.parse(ruta_xml).getroot().iter('part'):
        if p.get('id') != parte: continue
        for m in p.iter('measure'):
            if not (c0 <= int(m.get('number')) <= c1): continue
            for n in m.findall('note'):
                pt = n.find('pitch')
                if pt is not None:
                    out.append((pt.findtext('step') + pt.findtext('octave'), int(m.get('number'))))
    return out

def main():
    ruta = sys.argv[1]
    dbg = sys.argv[sys.argv.index('--debug') + 1] if '--debug' in sys.argv else None
    claves = sys.argv[sys.argv.index('--claves') + 1].split(',') if '--claves' in sys.argv else None
    xml = sys.argv[sys.argv.index('--xml') + 1] if '--xml' in sys.argv else None
    mapa = {}
    if '--mapa' in sys.argv:   # ej. 0:P1,1:P2 (indice de pauta : parte)
        mapa = {int(a): b for a, b in (x.split(':') for x in sys.argv[sys.argv.index('--mapa') + 1].split(','))}
    c0, c1 = (int(v) for v in sys.argv[sys.argv.index('--compases') + 1].split('-')) if '--compases' in sys.argv else (1, 8)
    jsonout = {} if '--json' in sys.argv else None
    tinta = binarizar(ruta)
    H, W = tinta.shape
    pautas = lineas_de_pauta(tinta, int(W * 0.40), int(W * 0.45))
    print('pautas halladas: %d' % len(pautas))
    blobs = cabezas(tinta, int(sys.argv[sys.argv.index('--k') + 1]) if '--k' in sys.argv else 13)
    print('componentes tras apertura: %d' % len(blobs))
    im = Image.open(ruta).convert('RGB'); dr = ImageDraw.Draw(im)
    X_MIN = int(sys.argv[sys.argv.index('--xmin') + 1]) if '--xmin' in sys.argv else 560
    centros = [(p[0] + p[4]) / 2.0 for p in pautas]
    por_pauta = [[] for _ in pautas]
    for cx, cy, area, x0, x1, y0, y1 in blobs:
        if cx < X_MIN: continue
        k = min(range(len(pautas)), key=lambda q: abs(cy - centros[q]))
        p = pautas[k]; sp = (p[4] - p[0]) / 4.0
        if not (p[0] - 3.5 * sp < cy < p[4] + 3.5 * sp): continue
        ancho, alto = x1 - x0 + 1, y1 - y0 + 1
        if not (0.55 * sp < ancho < 2.2 * sp and 0.55 * sp < alto < 1.5 * sp) or area < 0.25 * sp * sp: continue
        medio = (p[4] - cy) / (sp / 2.0)
        resid = abs(medio - round(medio))
        if resid > 0.30: continue
        por_pauta[k].append((cx, cy, area, int(round(medio)), resid, x0, x1, y0, y1))
    for k, p in enumerate(pautas):
        sp = (p[4] - p[0]) / 4.0
        clave = claves[k] if claves and k < len(claves) else None
        mias = sorted(por_pauta[k])
        print('--- pauta %d (y %.0f..%.0f, sp %.1f) clave %s: %d cabezas' % (k + 1, p[0], p[4], sp, clave, len(mias)))
        for cx, cy, area, pos, resid, bx0, bx1, by0, by1 in mias:
            nom = ''
            if clave in BASE:
                l, o = BASE[clave]; nom = nombre(indice(l, o) + pos)
            print('  x=%5.0f  pos=%+3d  %-4s resid=%.2f area=%d' % (cx, pos, nom, resid, area))
            color = (255, 0, 0) if resid < 0.3 else (255, 140, 0)
            dr.ellipse((cx - 14, cy - 14, cx + 14, cy + 14), outline=color, width=3)
            dr.text((cx - 10, cy - 38), nom or str(pos), fill=color)
        for y in p: dr.line((0, y, 40, y), fill=(0, 160, 0), width=3)
        if xml and k in mapa:
            import difflib
            mid = [nombre(indice(BASE[clave][0], BASE[clave][1]) + pos) for _, _, _, pos, *_ in mias]
            esp = esperadas(xml, mapa[k], c0, c1)
            sm = difflib.SequenceMatcher(None, mid, [e for e, _ in esp], autojunk=False)
            if jsonout is not None:
                import difflib as _d
                sm2 = _d.SequenceMatcher(None, mid, [e for e, _ in esp], autojunk=False)
                cuenta = {}
                idx_en_compas = []
                for e, c in esp:
                    idx_en_compas.append((c, cuenta.get(c, 0))); cuenta[c] = cuenta.get(c, 0) + 1
                reg = jsonout.setdefault(mapa[k], {})
                for op, a0, a1, b0, b1 in sm2.get_opcodes():
                    if op == 'equal':
                        for t in range(a1 - a0):
                            cx_, cy_, _, _, _, bx0_, bx1_, by0_, by1_ = mias[a0 + t]
                            c, i = idx_en_compas[b0 + t]
                            reg['%d:%d' % (c, i)] = {'x': round(float(cx_)), 'plica': plica(tinta, bx0_, bx1_, by0_, by1_, cy_, sp)}
            if mid == [e for e, _ in esp]:
                print('   >>> COINCIDE con el MusicXML (%d notas, %s)' % (len(mid), mapa[k]))
            else:
                print('   >>> DIFERENCIAS con el MusicXML (%s): medidas %d, esperadas %d' % (mapa[k], len(mid), len(esp)))
                for op, a0, a1, b0, b1 in sm.get_opcodes():
                    if op != 'equal':
                        print('       %s: medido %s | esperado %s' % (op, mid[a0:a1], [('%s c.%d' % e) for e in esp[b0:b1]]))
    if dbg: im.save(dbg)
    if jsonout is not None:
        import json, os
        ruta_j = sys.argv[sys.argv.index('--json') + 1]
        previo = json.load(open(ruta_j)) if os.path.exists(ruta_j) else {}
        for parte, d in jsonout.items(): previo.setdefault(parte, {}).update(d)
        json.dump(previo, open(ruta_j, 'w'), indent=0, sort_keys=True)

if __name__ == '__main__':
    main()
