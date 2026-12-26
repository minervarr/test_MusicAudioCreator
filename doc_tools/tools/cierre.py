#!/usr/bin/env python3
"""Verificador de cierre de paso (ayuda del proyecto, no es el producto).
Regla del autor (mensaje 31): documentar cada paso por defecto. Ejecutar al terminar
cualquier paso:  python3 -I tools/cierre.py
Avisa de: mensajes del autor sin evento en la linea de tiempo; linea de tiempo sin
regenerar; fechas ISO 8601 posteriores a la hora actual (no se inventan horas: usar
`date -u +%Y-%m-%dT%H:%M:%SZ`); versiones de piezas que cambiaron; cambios sin
documentar (codigo modificado sin tocar docs/01). Solo biblioteca estandar de Python.
Sale con codigo 1 si hay algun aviso."""
import datetime, glob, os, re, subprocess, sys

def main():
    os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    avisos = []
    msgs = {int(n) for n in re.findall(r'\\section\*\{Mensaje (\d+) ', open('docs/02_mensajes_del_autor.tex', encoding='utf-8').read())}
    gen = open('docs/08_linea_de_tiempo/generar.py', encoding='utf-8').read()
    evs = {int(n) for n in re.findall(r'MENSAJE (\d+)', gen)}
    for n in sorted(msgs - evs): avisos.append('el mensaje %d del autor no tiene evento en la linea de tiempo (docs/08/generar.py)' % n)
    ultimo = max(msgs) if msgs else 0
    if os.path.getmtime('docs/08_linea_de_tiempo/cronologia.tex') + 1 < os.path.getmtime('docs/08_linea_de_tiempo/generar.py'):
        avisos.append('cronologia.tex esta mas vieja que generar.py: ejecutar "python3 -I generar.py" en docs/08_linea_de_tiempo')
    ahora = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    for ruta in ['docs/08_linea_de_tiempo/generar.py', 'docs/02_mensajes_del_autor.tex'] + glob.glob('docs/0[1-9]*.tex') + glob.glob('docs/1*.tex'):
        for f in set(re.findall(r'20\d\d-\d\d-\d\dT\d\d:\d\d(?::\d\d)?Z', open(ruta, encoding='utf-8').read())):
            t = datetime.datetime.strptime(f[:16], '%Y-%m-%dT%H:%M')
            if t > ahora + datetime.timedelta(minutes=1): avisos.append('fecha futura %s en %s (hora actual %sZ): no se inventan horas' % (f, ruta, ahora.strftime('%Y-%m-%dT%H:%M:%S')))
    for lista in glob.glob('examples/*/versiones.lista'):
        pieza = lista.split('/')[1]
        r = subprocess.run([sys.executable, '-I', 'tools/versiones.py', 'verificar', pieza], capture_output=True, text=True)
        if r.returncode: avisos.append('una version de "%s" cambio:\n%s' % (pieza, r.stdout.strip()))
    try:
        sucio = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout.splitlines()
        codigo = [l for l in sucio if re.search(r' (src|include|tests|tools|examples)/', l)]
        if codigo and os.path.getmtime('docs/01_handoff.tex') + 3600 < max(os.path.getmtime(l[3:].split(' -> ')[-1]) for l in codigo if os.path.exists(l[3:].split(' -> ')[-1])):
            avisos.append('hay codigo modificado hace mas de una hora despues de docs/01_handoff.tex: revisar traspaso, piedra angular, pendientes, mapa de ruta')
    except Exception:
        pass
    print('mensajes del autor: %d (ultimo %d); eventos de mensaje: %d' % (len(msgs), ultimo, len(evs)))
    if avisos:
        print('\nAVISOS (%d):' % len(avisos))
        for a in avisos: print('  - ' + a)
        sys.exit(1)
    print('cierre ok: linea de tiempo al dia, fechas coherentes, versiones intactas')

if __name__ == '__main__':
    main()
