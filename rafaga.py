"""Ráfaga de fotos para el minijuego Mezcla misteriosa. Va aparte de vigilar.py: se puede abrir y cerrar sin tocarla.

    python rafaga.py            espera al minijuego y guarda 10 fotos por segundo hasta que acaba
    python rafaga.py --probar   guarda 5 segundos de lo que haya en pantalla y mide la velocidad

Imprime una línea al empezar, otra con las cajas que abrir (la calcula seguir_cajas.py) y otra al terminar. Las fotos quedan en partida/mezcla/<fecha>/, con el segundo en el nombre.
Se guardan las 3 últimas ráfagas.
"""

import argparse
import ctypes
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from vigilar import PARTIDA, _plantilla, de_dota

CARPETA = PARTIDA / "mezcla"
POR_SEGUNDO = 10
MAXIMO = 90  # segundos por ráfaga
RAFAGAS = 3
ESPERA_DOTA = 120
LETRERO = (50, 165, 350, 230)  # medido a 2560x1440


def es_mezcla(imagen, plantilla):
    """El título «MEZCLA MISTERIOSA» del panel izquierdo."""
    f = imagen.width / 2560
    zona = imagen.crop([round(v * f) for v in LETRERO]).convert("L")
    if f != 1:
        zona = zona.resize((LETRERO[2] - LETRERO[0], LETRERO[3] - LETRERO[1]), Image.BILINEAR)
    return float(cv2.matchTemplate(np.array(zona), plantilla, cv2.TM_CCOEFF_NORMED).max()) > 0.75


def _guardar(imagen, destino):
    imagen.resize((1920, 1080), Image.BILINEAR).save(destino, "JPEG", quality=88)


def grabar(sigue, maximo=MAXIMO, tomar=de_dota, al_empezar=None):
    """Fotos a ritmo fijo mientras sigue(imagen). Tolera 2 segundos sin letrero: algo puede taparlo."""
    carpeta = CARPETA / f"{datetime.now():%Y%m%d_%H%M%S}"
    carpeta.mkdir(parents=True)
    if al_empezar:
        al_empezar(carpeta)
    inicio = visto = time.time()
    n = 0
    with ThreadPoolExecutor(3) as disco:
        while time.time() - inicio < maximo:
            t = time.time()
            imagen = tomar()
            if imagen is not None:
                if sigue(imagen):
                    visto = t
                disco.submit(_guardar, imagen, carpeta / f"{t - inicio:06.2f}.jpg")
                n += 1
            if t - visto > 2:
                break
            time.sleep(max(0, 1 / POR_SEGUNDO - (time.time() - t)))
        duracion = time.time() - inicio
    for vieja in sorted(c for c in CARPETA.iterdir() if c.is_dir())[:-RAFAGAS]:
        shutil.rmtree(vieja)
    return carpeta, n, duracion


def lanzar_seguimiento(carpeta):
    """Aparte, para no frenar las fotos. Escribe en la misma salida qué cajas abrir."""
    subprocess.Popen([sys.executable, "-X", "utf8", Path(__file__).with_name("seguir_cajas.py"), carpeta, "--en-vivo"])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("--probar", action="store_true")
    a = p.parse_args()
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    plantilla = _plantilla("mezcla.png")
    if a.probar:
        carpeta, n, s = grabar(lambda i: True, maximo=5)
        return print(f"{n} fotos en {s:.1f} s ({n / s:.1f} por segundo): {carpeta}")

    ultima_vez = time.time()
    while time.time() - ultima_vez < ESPERA_DOTA:
        imagen = de_dota()
        if imagen is not None:
            ultima_vez = time.time()
            if es_mezcla(imagen, plantilla):
                print("[mezcla] Empieza: grabando", flush=True)
                carpeta, n, s = grabar(lambda i: es_mezcla(i, plantilla), al_empezar=lanzar_seguimiento)
                print(f"[mezcla] {n} fotos en {s:.0f} s: {carpeta}", flush=True)
        time.sleep(0.5)
    print("[mezcla] Dota 2 no está visible: termino", flush=True)


if __name__ == "__main__":
    main()
