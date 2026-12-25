#!/usr/bin/env python3
"""Mide un DSF real exportado por `nava exportar` (docs/17, sec. 13). Solo biblioteca estandar.

Pide al programa (`nava volcar`) una ventana de bits del canal izquierdo y la entrada ideal u del lazo
(con la misma ganancia constante declarada), y mide con el banco de medicion de E1:
  * error e = bits - u (en el lazo y = u + H e, e es el ruido de forma H): potencia en 0-20k, 20-50k, 50-100k,
    en dB respecto de un seno de amplitud 1;
  * potencia de la senal u en 0-20k y la SNR = senal / error en 0-20k.
Uso:
    python3 -I tools/modulador/medir_dsf.py NAVA DSF GANANCIA_DB SEG [SEG ...]  [--nseg 16384] [--bits 524288]
"""
import array
import math
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import medir  # noqa: E402

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main(argv):
    nseg = 1 << 14
    nbits = 1 << 19
    args = []
    i = 0
    while i < len(argv):
        if argv[i] == "--nseg":
            nseg = int(argv[i + 1]); i += 2
        elif argv[i] == "--bits":
            nbits = int(argv[i + 1]); i += 2
        else:
            args.append(argv[i]); i += 1
    nava, dsf, gdb = args[0], args[1], args[2]
    exe = os.path.join(RAIZ, "build", "linux_release", "nava")
    with open(dsf, "rb") as f:
        cab = f.read(92)
    fs = int.from_bytes(cab[56:60], "little")
    print("# %s: %d Hz; ventanas de %d bits, nseg %d; ganancia declarada %s dB; dB re seno de amplitud 1" % (
        os.path.basename(dsf), fs, nbits, nseg, gdb))
    print("%-8s %10s %10s %10s %10s %10s" % ("desde_s", "senal_0-20k", "err_0-20k", "err_20-50k", "err_50-100k", "SNR_0-20k"))
    for seg in args[3:]:
        with tempfile.TemporaryDirectory() as td:
            ruta = os.path.join(td, "v.bin")
            subprocess.run([exe, "volcar", nava, dsf, "--desde", seg, "--bits", str(nbits), "--ganancia", gdb, "-o", ruta],
                           check=True, stdout=subprocess.DEVNULL)
            a = array.array("d")
            with open(ruta, "rb") as f:
                a.frombytes(f.read())
        bits, u = a[:nbits], a[nbits:]
        err = [b - x for b, x in zip(bits, u)]
        es = medir.Espectro(err, fs, nseg)
        su = medir.Espectro(list(u), fs, nseg)
        p_err = [es.potencia_banda(f1, f2) for f1, f2 in ((0, 20e3), (20e3, 50e3), (50e3, 100e3))]
        p_sig = su.potencia_banda(0, 20e3)
        print("%-8s %10.1f %10.1f %10.1f %10.1f %10.1f" % (
            seg, medir.db(p_sig), medir.db(p_err[0]), medir.db(p_err[1]), medir.db(p_err[2]),
            medir.db(p_sig) - medir.db(p_err[0])))
        sys.stdout.flush()


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print(__doc__)
        raise SystemExit(2)
    main(sys.argv[1:])
