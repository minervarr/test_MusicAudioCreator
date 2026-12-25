#!/usr/bin/env python3
"""Reinterpretacion electronica del Lacrimosa K.626, compases 1-8 (version 2).
LAS MISMAS NOTAS que la version 1 (se leen de assets/lacrimosa_andre.musicxml); lo
que cambia es el diseno de sonido, con la sintesis de NAVA 1 (docs/10_diseno_sintesis.tex).
Uso: python3 -I lacrimosa_electronica.py assets/lacrimosa_andre.musicxml > salida.nava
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
 "P7": ("Bajo: sierra con sub y distorsion suave", 0.4, -22, True,
        "onda=sierra unison=2 desafinacion=5 sub=0.8 filtro=pasabajos corte=700 resonancia=2.5 "
        "curva=corte:1/20,1/3,0.4,1/4:1.2 distorsion=9:suave envolvente=1/20,1/6,0.9,1/3"),
 "P8": ("Organo y bajos: sub-grave sucio", 0.55, -24, True,
        "onda=sierra sub=1.2 filtro=pasabajos corte=320 resonancia=3.5 curva=corte:1/50,1/4,0.35,1/6:1.4 "
        "distorsion=16:suave envolvente=1/50,0,1,1/5"),
}

def main(ruta):
    datos = leer(ruta)
    out = ["NAVA 1",
           "# Lacrimosa (Requiem K. 626), compases 1-8: REINTERPRETACION ELECTRONICA (version 2).",
           "# Las mismas notas de la edicion de Andre (assets/lacrimosa_andre.musicxml); otro diseno de sonido.",
           "# Sintesis: docs/10_diseno_sintesis.tex. La4 = 440 Hz, temperamento igual.",
           f"# Cresc. del c.7 (voces y organo): +{CRESC_DB:g} dB y +{CRESC_OCT:g} octavas de filtro, escalonados por nota (provisional).",
           "# Generado por tools/transcripcion/lacrimosa_electronica.py; no editar a mano.",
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
    out += ["# --- Soplo de ruido que sube hacia el compas 8 ---",
            f"tono inicio={CRESC_INI} duracion={CRESC_FIN - CRESC_INI} frecuencia=440 volumen=-34 posicion=0\n"
            "     onda=ruido filtro=pasabanda corte=500 resonancia=2.5 curva=corte:10,0,1,1:3 envolvente=10,0,1,1"]
    sys.stdout.write("\n".join(out) + "\n")

if __name__ == '__main__':
    main(sys.argv[1])
