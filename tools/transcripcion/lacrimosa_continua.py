#!/usr/bin/env python3
"""Reinterpretacion electronica CONTINUA del Lacrimosa K.626, compases 1-8 (version 3).
LAS MISMAS NOTAS que la version 1 (se leen de assets/lacrimosa_andre.musicxml) y el mismo
caracter que la version 2, pero SIN distorsion ni ruido (erradicados, mensaje 69) y con los bloques
continuos de docs/20 (series de Fourier completas, fase integrada, filtro de respuesta instantanea).
Uso: python3 -I lacrimosa_continua.py assets/lacrimosa_andre.musicxml > salida.nava
Solo biblioteca estandar de Python."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lacrimosa_c1_8 import leer, freq, nombre

CRESC_INI, CRESC_FIN = 72, 96      # compases 7-8 (en corcheas)
CRESC_DB, CRESC_OCT = 6.0, 1.5     # subida de volumen y de apertura del filtro

# id: (nombre, posicion, volumen base dB, cresc?, texto de sintesis)
PARTES = {
 "P1": ("Violines I: sierras anchas, filtro que respira", -0.6, -23, False,
        "onda=sierra unison=5 desafinacion=11 filtro=pasabajos corte=1100 resonancia=1.6 "
        "curva=corte:1/6,2/5,0.5,1/3:1.5 lfo=tono:5:9 envolvente=1/12,1/8,0.85,1/3"),
 "P2": ("Violines II", -0.3, -23, False,
        "onda=sierra unison=5 desafinacion=11 filtro=pasabajos corte=1000 resonancia=1.6 "
        "curva=corte:1/6,2/5,0.5,1/3:1.5 lfo=tono:5:9 envolvente=1/12,1/8,0.85,1/3"),
 "P3": ("Viola", 0.15, -23, False,
        "onda=sierra unison=4 desafinacion=9 filtro=pasabajos corte=800 resonancia=1.6 "
        "curva=corte:1/6,2/5,0.5,1/3:1.5 lfo=tono:4.6:9 envolvente=1/12,1/8,0.85,1/3"),
 "P4": ("Canto: pulso que se mueve", -0.4, -22, True,
        "onda=cuadrada ancho=0.42 unison=3 desafinacion=7 filtro=pasabajos corte=1500 resonancia=1.2 "
        "lfo=ancho:0.35:0.14 lfo=tono:4.2:10 envolvente=1/8,1/8,0.85,1/3"),
 "P5": ("Alto", -0.15, -22, True,
        "onda=cuadrada ancho=0.4 unison=3 desafinacion=7 filtro=pasabajos corte=1300 resonancia=1.2 "
        "lfo=ancho:0.3:0.14 lfo=tono:4.4:10 envolvente=1/8,1/8,0.85,1/3"),
 "P6": ("Tenor", 0.15, -22, True,
        "onda=cuadrada ancho=0.38 unison=3 desafinacion=7 filtro=pasabajos corte=1100 resonancia=1.2 "
        "lfo=ancho:0.27:0.14 lfo=tono:4.0:10 envolvente=1/8,1/8,0.85,1/3"),
 "P7": ("Bajo: sierra con sub", 0.4, -22, True,
        "onda=sierra unison=2 desafinacion=5 sub=0.8 filtro=pasabajos corte=700 resonancia=2.5 "
        "curva=corte:1/20,1/3,0.4,1/4:1.2 envolvente=1/20,1/6,0.9,1/3"),
 "P8": ("Organo y bajos: sub-grave", 0.55, -24, True,
        "onda=sierra sub=1.2 filtro=pasabajos corte=320 resonancia=3.5 curva=corte:1/50,1/4,0.35,1/6:1.4 "
        "envolvente=1/50,0,1,1/5"),
}

def main(ruta):
    datos = leer(ruta)
    out = ["NAVA 1",
           "# Lacrimosa (Requiem K. 626), compases 1-8: REINTERPRETACION ELECTRONICA (version 3).",
           "# Las mismas notas de la edicion de Andre (assets/lacrimosa_andre.musicxml); otro diseno de sonido.",
           "# Sintesis continua: docs/20_sintesis_continua.tex. La4 = 440 Hz, temperamento igual.",
           f"# Cresc. del c.7 (voces y organo): +{CRESC_DB:g} dB y +{CRESC_OCT:g} octavas de filtro, escalonados por nota (provisional).",
           "# Generado por tools/transcripcion/lacrimosa_continua.py; no editar a mano.",
           "unidad 5/12      # una corchea de 12/8", ""]
    for pid, (nom, pos, vol, cresc, texto) in PARTES.items():
        out.append(f"# --- {nom} ---")
        for ini, d, midi in sorted(datos[pid]):
            v, t = vol, texto
            if cresc and ini >= CRESC_INI:
                k = (ini - CRESC_INI) / float(CRESC_FIN - CRESC_INI)
                v = vol + CRESC_DB * k
                import re
                c0 = float(re.search(r'corte=([0-9.]+)', t).group(1))
                t = re.sub(r'corte=([0-9.]+)', 'corte=%.0f' % (c0 * 2 ** (CRESC_OCT * k)), t, count=1)
            out.append(f"tono inicio={ini} duracion={d} frecuencia={freq(midi)} volumen={v:.2f} posicion={pos}\n"
                       f"     {t}   # c.{ini // 12 + 1} {nombre(midi)}")
        out.append("")
    sys.stdout.write("\n".join(out) + "\n")

if __name__ == '__main__':
    main(sys.argv[1])
