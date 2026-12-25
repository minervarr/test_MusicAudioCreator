#!/usr/bin/env python3
"""Sistema de versiones de las piezas .nava (ayuda del proyecto, no es el producto).

Cada version de una pieza es un archivo .nava CONGELADO (solo lectura) con su
huella SHA-256, anotado en examples/<pieza>/versiones.lista. Una version nunca
se sobrescribe: los cambios son una version nueva.
Formato de versiones.lista (una version por linea, campos separados por " | "):
    id | archivo | fecha (ISO 8601 UTC) | sha256 | descripcion
Uso (desde la raiz del repositorio):
    python3 -I tools/versiones.py listar <pieza>
    python3 -I tools/versiones.py verificar <pieza>
    python3 -I tools/versiones.py nueva <pieza> <id> <origen.nava> "<descripcion>"
    python3 -I tools/versiones.py renderizar <pieza> [--rate 96000] [--salida carpeta]
Solo biblioteca estandar de Python."""
import datetime, hashlib, os, stat, subprocess, sys

def lista(pieza): return os.path.join('examples', pieza, 'versiones.lista')

def leer(pieza):
    vs = []
    if os.path.exists(lista(pieza)):
        for l in open(lista(pieza), encoding='utf-8'):
            if l.strip() and not l.startswith('#'):
                c = [x.strip() for x in l.rstrip('\n').split(' | ', 4)]
                vs.append(dict(zip(('id', 'archivo', 'fecha', 'sha', 'desc'), c)))
    return vs

def huella(ruta): return hashlib.sha256(open(ruta, 'rb').read()).hexdigest()

def cmd_listar(pieza):
    for v in leer(pieza): print('%s  %s  %s\n     %s' % (v['id'], v['fecha'], v['archivo'], v['desc']))

def cmd_verificar(pieza):
    mal = 0
    for v in leer(pieza):
        r = os.path.join('examples', pieza, v['archivo'])
        ok = os.path.exists(r) and huella(r) == v['sha']
        print('%s %s' % ('ok  ' if ok else 'MAL ', v['id'])); mal += not ok
    sys.exit(1 if mal else 0)

def cmd_nueva(pieza, vid, origen, desc):
    if any(v['id'] == vid for v in leer(pieza)): sys.exit('la version %s ya existe: una version no se sobrescribe' % vid)
    arch = '%s.nava' % vid
    dest = os.path.join('examples', pieza, arch)
    if os.path.exists(dest): sys.exit('ya existe ' + dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    open(dest, 'wb').write(open(origen, 'rb').read())
    os.chmod(dest, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    fecha = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    nuevo = not os.path.exists(lista(pieza))
    with open(lista(pieza), 'a', encoding='utf-8') as f:
        if nuevo: f.write('# id | archivo | fecha | sha256 | descripcion  (ver tools/versiones.py)\n')
        f.write(' | '.join((vid, arch, fecha, huella(dest), desc)) + '\n')
    print('version %s creada: %s' % (vid, dest))

def cmd_renderizar(pieza, rate, salida):
    os.makedirs(salida, exist_ok=True)
    for v in leer(pieza):
        r = os.path.join('examples', pieza, v['archivo'])
        out = os.path.join(salida, '%s %s.wav' % (v['id'], pieza))
        subprocess.run(['build/linux_debug/nava', 'render', r, '--rate', str(rate), '-o', out], check=True)

def main(a):
    if len(a) >= 2 and a[0] == 'listar': cmd_listar(a[1])
    elif len(a) >= 2 and a[0] == 'verificar': cmd_verificar(a[1])
    elif len(a) == 5 and a[0] == 'nueva': cmd_nueva(*a[1:])
    elif len(a) >= 2 and a[0] == 'renderizar':
        rate = int(a[a.index('--rate') + 1]) if '--rate' in a else 96000
        sal = a[a.index('--salida') + 1] if '--salida' in a else os.path.join('dist', 'versiones', a[1])
        cmd_renderizar(a[1], rate, sal)
    else: sys.exit(__doc__)

if __name__ == '__main__': main(sys.argv[1:])
