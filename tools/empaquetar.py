#!/usr/bin/env python3
"""Arma el paquete .tar.zst de nava para un usuario no tecnico (meta de lanzamiento, docs/21 punto 8).

Sin sudo y sin dependencias: el programa se compila con la biblioteca de C++ dentro (-static-libstdc++ -static-libgcc), y
el paquete trae instalar.sh (copia a ~/.local, en la carpeta del usuario), desinstalar.sh, prestar.sh (presta la computadora a
quien coordina un calculo comunitario, docs/24 etapa C; funciona sin instalar), LEEME.txt en espanol sencillo,
los ejemplos y el manual (PDF si hay pdflatex; si no, el .tex). Solo biblioteca estandar.

Uso:  python3 -I tools/empaquetar.py        -> dist/nava-VERSION-linux-x86_64.tar.zst (y su SHA-256)
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys

RAIZ = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
BUILD = os.path.join(RAIZ, "build", "paquete")

INSTALAR = r"""#!/bin/sh
# Instala nava en SU carpeta personal (no pide contrasena ni permisos de administrador).
set -e
AQUI="$(cd "$(dirname "$0")" && pwd)"
DESTINO="$HOME/.local/share/nava"
BIN="$HOME/.local/bin"
mkdir -p "$DESTINO" "$BIN"
cp -R "$AQUI/bin" "$AQUI/ejemplos" "$AQUI/manual" "$AQUI/LEEME.txt" "$AQUI/desinstalar.sh" "$AQUI/prestar.sh" "$DESTINO/"
ln -sf "$DESTINO/bin/nava" "$BIN/nava"
echo "Listo: nava quedo instalado en $DESTINO"
case ":$PATH:" in
  *":$BIN:"*) echo "Puede usarlo escribiendo: nava" ;;
  *) echo "Puede usarlo escribiendo: $BIN/nava"
     echo "(o cierre y vuelva a abrir la terminal: la mayoria de los sistemas agregan $BIN solos)" ;;
esac
echo "El manual esta en $DESTINO/manual"
"""

DESINSTALAR = r"""#!/bin/sh
# Quita nava de su carpeta personal. No toca su musica ni sus archivos exportados.
rm -f "$HOME/.local/bin/nava"
rm -rf "$HOME/.local/share/nava"
echo "nava se quito. Sus archivos .nava y lo que exporto siguen donde estaban."
"""

PRESTAR = r"""#!/bin/sh
# Presta esta computadora a quien coordina un calculo de nava (no hace falta instalar nada ni ser administrador).
# Uso:  sh prestar.sh DIRECCION        (la direccion se la da quien coordina, p. ej. 192.168.1.20 o casa.ejemplo.org:7737)
AQUI="$(cd "$(dirname "$0")" && pwd)"
NAVA="$AQUI/bin/nava"
[ -x "$NAVA" ] || NAVA="$(command -v nava)"
DIR="$1"
if [ -z "$DIR" ]; then
  printf "Direccion de la computadora que coordina (se la dio quien le pidio ayuda): "
  read -r DIR
fi
[ -n "$DIR" ] || { echo "Sin direccion no se puede ayudar."; exit 1; }
echo "Gracias. Esta computadora calculara partes de la musica; puede seguir usandola (ira algo mas lenta)."
echo "Para parar: cierre esta ventana o pulse Ctrl+C. Si vuelve a ejecutarlo, sigue donde quedo."
exec "$NAVA" ayudar "$DIR"
"""

LEEME = """nava {version}: musica de calidad infinita
===========================================

Que es: nava convierte una partitura escrita como archivo .nava (la musica como una curva continua, sin
limite de calidad) en audio: PCM (WAV, de cualquier calidad) o DSD nativo (DSF o DFF).

INSTALAR (una sola vez, sin contrasena):
  1. Descomprima este paquete (doble clic, o en una terminal:  tar -xf nava-{version}-linux-x86_64.tar.zst ).
  2. Entre a la carpeta y ejecute instalar.sh (en una terminal:  sh instalar.sh ).

USAR (en una terminal):
  nava info  mi_pieza.nava                                   que hay en el archivo
  nava exportar mi_pieza.nava -o mi_pieza --pcm 24@96000     WAV de 24 bits a 96 kHz
  nava exportar mi_pieza.nava -o mi_pieza --pcm 16@44100     calidad de CD (con dither)
  nava exportar mi_pieza.nava -o mi_pieza --dxd              DXD (coma flotante, 352,8 kHz)
  nava exportar mi_pieza.nava -o mi_pieza --dsd 128 --dff    DSD nativo, en DSF y en DFF
  Ejemplo incluido: la Lacrimosa de Mozart, en la carpeta ejemplos.

LO QUE DEBE SABER:
  * Es LENTO A PROPOSITO: calcula cada muestra con certeza, sin atajos. Antes de empezar le dice cuanto
    va a tardar y que calidad lograra; puede ser de minutos a horas (o dias en DSD de tasa alta).
  * Si lo interrumpe (o se apaga el equipo), repita la MISMA orden: sigue donde quedo.
  * Puede repartir el calculo entre varias computadoras (nava brava ... --parte 1/4, 2/4...) y unirlo
    despues con identico resultado: vea "archivo .brava" en el manual.

CALCULAR ENTRE VARIAS COMPUTADORAS (la suya, las de su casa o las de amigos que presten la suya):
  En SU computadora (la que coordina):
    nava coordinar mi_pieza.nava -o mi_pieza --dxd --partes 20 --copias 2 --verificar 2
  En cada computadora que ayuda (no hace falta instalar):   sh prestar.sh DIRECCION_DE_LA_SUYA
  Cada parte se acepta solo si dos computadoras distintas dieron EXACTAMENTE los mismos bytes, y la suya
  recalcula ademas un 2 % al azar: una copia danada o falsa se descubre y se descarta. Al terminar, la suya
  exporta el audio sola, identico al que habria calculado sin ayuda. Para ayuda desde fuera de su casa hay
  que abrir el puerto 7737 en el router (vea el manual).
  Comprobar un .brava recibido:   nava verificar mi_pieza.nava parte.brava
  * Nada se recorta ni se comprime. Si la musica no cabe en el formato, se baja un volumen fijo, que se
    anota en el informe (archivo .informe.txt junto a lo exportado).
  * El manual completo esta en la carpeta manual.

QUITAR:  sh ~/.local/share/nava/desinstalar.sh
"""


def run(cmd, **kw):
    print("+ " + " ".join(cmd))
    subprocess.run(cmd, check=True, **kw)


def version():
    src = open(os.path.join(RAIZ, "src", "version.cc"), encoding="utf-8").read()
    return re.search(r'version\(\) noexcept \{ return "([^"]+)"', src).group(1)


def main():
    ver = version()
    run(["cmake", "-S", RAIZ, "-B", BUILD, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
         "-DCMAKE_EXE_LINKER_FLAGS=-static-libstdc++ -static-libgcc"], stdout=subprocess.DEVNULL)
    run(["ninja", "-C", BUILD, "nava"])
    nombre = "nava-{}".format(ver)
    stage = os.path.join(BUILD, "stage", nombre)
    shutil.rmtree(os.path.join(BUILD, "stage"), ignore_errors=True)
    os.makedirs(os.path.join(stage, "bin"))
    shutil.copy2(os.path.join(BUILD, "nava"), os.path.join(stage, "bin", "nava"))
    run(["strip", os.path.join(stage, "bin", "nava")])
    for nombre_sh, texto in (("instalar.sh", INSTALAR), ("desinstalar.sh", DESINSTALAR), ("prestar.sh", PRESTAR)):
        ruta = os.path.join(stage, nombre_sh)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
        os.chmod(ruta, 0o755)
    with open(os.path.join(stage, "LEEME.txt"), "w", encoding="utf-8") as f:
        f.write(LEEME.format(version=ver))
    os.makedirs(os.path.join(stage, "ejemplos", "lacrimosa"))
    for v in ("v1-fiel.nava", "v3-continua.nava", "v4-viola-organo.nava", "v5-piano.nava", "v6-completa.nava"):   # the versions the program reads (v2 is a frozen record, docs/18)
        shutil.copy2(os.path.join(RAIZ, "examples", "lacrimosa", v), os.path.join(stage, "ejemplos", "lacrimosa"))
    manual = os.path.join(stage, "manual")
    os.makedirs(manual)
    tex = os.path.join(RAIZ, "docs", "13_manual_del_programa.tex")
    shutil.copy2(tex, manual)
    tmp = os.path.join(BUILD, "manual_pdf")
    os.makedirs(tmp, exist_ok=True)
    if shutil.which("pdflatex"):
        for _ in range(2):   # twice: references and table of contents
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "-output-directory", tmp, tex],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        pdf = os.path.join(tmp, "13_manual_del_programa.pdf")
        if r.returncode == 0 and os.path.isfile(pdf):
            shutil.copy2(pdf, os.path.join(manual, "manual_de_nava.pdf"))
        else:
            print("aviso: el manual no se pudo pasar a PDF; el paquete lleva el .tex")
    dist = os.path.join(RAIZ, "dist")
    os.makedirs(dist, exist_ok=True)
    salida = os.path.join(dist, "{}-linux-x86_64.tar.zst".format(nombre))
    run(["tar", "--sort=name", "--owner=0", "--group=0", "--numeric-owner", "-I", "zstd -19 -q", "-cf", salida,
         "-C", os.path.join(BUILD, "stage"), nombre])
    h = hashlib.sha256(open(salida, "rb").read()).hexdigest()
    print("paquete: {} ({:.1f} MB)\nSHA-256: {}".format(salida, os.path.getsize(salida) / 1e6, h))
    return 0


if __name__ == "__main__":
    sys.exit(main())
