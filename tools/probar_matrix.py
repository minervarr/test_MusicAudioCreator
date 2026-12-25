#!/usr/bin/env python3
"""Comprueba que Matrix_Player abre cada archivo exportado (meta de lanzamiento, docs/21 punto 4).

Usa la herramienta matrix_decoder_probe de Matrix_Player (tools/decoder_probe.cpp alli): abre el archivo con el MISMO
decodificador del reproductor (bytes magicos; dr_wav para WAV; los analizadores DSF/DFF del motor; el decodificador .nava),
lo decodifica entero y comprueba el formato y los cuadros. Solo biblioteca estandar.

Construir la sonda (una vez; sin tocar build/linux del autor):
  cmake -S ../Matrix_Player -B ../Matrix_Player/build/linux_nava -G Ninja -DCMAKE_BUILD_TYPE=Release \\
        -DAE_NAVA_DIR=$PWD && ninja -C ../Matrix_Player/build/linux_nava matrix_decoder_probe
Uso:
  python3 -I tools/probar_matrix.py archivo [archivo...]      (salida 0 solo si TODOS abren)
"""
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
SONDA = os.path.normpath(os.path.join(AQUI, "..", "..", "Matrix_Player", "build", "linux_nava", "matrix_decoder_probe"))


def main(args):
    if not args:
        print(__doc__)
        return 2
    if not os.access(SONDA, os.X_OK):
        print("falta la sonda de Matrix_Player: " + SONDA + " (ver la cabecera de este archivo)")
        return 2
    fallas = 0
    for a in args:
        r = subprocess.run([SONDA, a], capture_output=True, text=True)
        lineas = [l for l in r.stdout.splitlines() if l.startswith(("OK", "FALLA"))]
        print(lineas[-1] if lineas else "FALLA  " + a + ": la sonda no dijo nada (" + r.stdout.strip()[-200:] + ")")
        if r.returncode != 0:
            fallas += 1
    print("Matrix_Player abre {} de {} archivos".format(len(args) - fallas, len(args)))
    return 0 if fallas == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
