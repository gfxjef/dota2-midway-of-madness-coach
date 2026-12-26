"""Sigue las cajas del minijuego Mezcla misteriosa a partir de una ráfaga de rafaga.py.

    python seguir_cajas.py <carpeta> [--salida foto.png]

Lee qué hay en cada casilla mientras está a la vista, sigue las rondas de mezcla e imprime el tablero final.
Guarda la última foto con las cajas marcadas: VIDA, TOMO y 500 (las de 150, sin marca). «?» = poca confianza;
un «?» solo = no se sabe. Se puede llamar con la ráfaga a medias: avisa si aún faltan rondas.

Cómo funciona:
1. Cada foto se endereza al plano de las tapas, donde el tablero es una rejilla regular de 4x6. Mover la cámara
   solo desplaza esa rejilla, así que basta con buscar el desplazamiento.
2. En cada ronda las cajas se intercambian por parejas de vecinas, en línea recta y a velocidad constante. Se elige
   el emparejamiento de TODO el tablero que mejor explica dónde se ven las tapas en cada foto.
3. La confianza sale de comparar ese emparejamiento con todos los demás posibles.
"""

import argparse
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

FILAS, COLUMNAS = 4, 6
N = FILAS * COLUMNAS
RONDAS = 7
CUANTOS = {"VIDA": 1, "TOMO": 4, "500": 12, "150": 7}
TIPOS = list(CUANTOS)
POCA = 0.8  # por debajo de esta confianza se marca con «?»

# De (columna, fila) a píxeles de 1920x1080: el plano de las tapas y el del suelo, medidos sobre una grabación.
TAPAS = np.array([[168.4456, -96.688, 539.0877], [0.1398, 90.967, 134.2986], [0.0004, -0.1014, 1.0]])
_SUELO = [(579, 214), (730, 214), (884, 215), (1036, 214), (1189, 214), (1341, 214),
          (540, 328), (707, 328), (876, 328), (1044, 328), (1212, 327), (1380, 327),
          (490, 468), (680, 466), (867, 468), (1053, 467), (1241, 466), (1428, 465),
          (430, 640), (645, 640), (855, 640), (1065, 640), (1277, 640), (1487, 638)]
CELDAS = np.array([(c, f) for f in range(FILAS) for c in range(COLUMNAS)], np.float64)
SUELO = cv2.findHomography(CELDAS, np.array(_SUELO, np.float64), cv2.RANSAC, 6)[0]

E = 40       # píxeles por casilla en la foto enderezada
MARGEN = 3   # casillas de sobra a cada lado, por si la cámara está en otro sitio
ANCHO, ALTO = (COLUMNAS - 1 + 2 * MARGEN) * E, (FILAS - 1 + 2 * MARGEN) * E
_A_CELDA = np.array([[1 / E, 0, -MARGEN], [0, 1 / E, -MARGEN], [0, 0, 1]])
_MITAD = np.diag([0.5, 0.5, 1])  # las fotos se leen a 960x540

VECINAS = [(a, b) for a in range(N) for b in range(a + 1, N) if np.abs(CELDAS[a] - CELDAS[b]).max() == 1]
ES_DIAGONAL = np.array([np.abs(CELDAS[a] - CELDAS[b]).sum() == 2 for a, b in VECINAS])


def nombre(casilla):
    return f"fila {casilla // COLUMNAS + 1}, columna {casilla % COLUMNAS + 1}"


# ---------------------------------------------------------------- fotos

def _enderezar(foto, plano):
    return cv2.warpPerspective(foto, _MITAD @ plano @ _A_CELDA, (ANCHO, ALTO), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)


def _crema(foto):
    """Dónde hay una tapa (o la madera del suelo): color crema, promediado en el tamaño de una tapa. De 0 a 1."""
    b, g, r = cv2.split(foto)
    rb, rg, gb = cv2.subtract(r, b), cv2.subtract(r, g), cv2.subtract(g, b)
    m = cv2.inRange(r, 96, 255) & cv2.inRange(rb, 21, 109) & cv2.inRange(rg, 1, 44) & cv2.inRange(gb, 6, 255)
    return np.minimum(cv2.blur(m, (13, 13)).astype(np.float32) / (255 * 0.6), 1)


def _leer(ruta):
    foto = cv2.imread(str(ruta), cv2.IMREAD_REDUCED_COLOR_2)
    if foto is None or foto.shape[:2] != (540, 960):
        return None
    tapas = _crema(_enderezar(foto, TAPAS))
    return foto, tapas, _colocar(tapas)


def _colocar(mapa):
    """Desplazamiento (en píxeles enderezados) con el que la rejilla cae mejor sobre las tapas, y qué parte de ellas se ve."""
    alto, ancho = 2 * MARGEN * E, 2 * MARGEN * E
    suma = np.zeros((alto, ancho), np.float32)
    for f in range(FILAS):
        for c in range(COLUMNAS):
            suma += mapa[f * E:f * E + alto, c * E:c * E + ancho]
    # La tapa entera da un pico plano: se centra con un promedio pequeño
    _, valor, _, (x, y) = cv2.minMaxLoc(cv2.blur(suma, (5, 5)))
    return np.array([x - MARGEN * E, y - MARGEN * E], np.float64), valor / N


# ---------------------------------------------------------------- cámara durante las rondas

def _fondo(camara):
    """Zona de la foto (960x540) que es suelo: sin paneles ni tablero. Para medir la cámara mientras las cajas se mueven."""
    m = np.zeros((540, 960), np.uint8)
    m[40:430, 145:955] = 255
    m[90:380, :145] = 0
    c = camara / E
    esquinas = np.array([[(-0.6 + c[0], -0.7 + c[1]), (5.6 + c[0], -0.7 + c[1])]])
    abajo = np.array([[(5.7 + c[0], 3.6 + c[1]), (-0.7 + c[0], 3.6 + c[1])]])
    p = np.vstack([cv2.perspectiveTransform(esquinas, _MITAD @ TAPAS)[0], cv2.perspectiveTransform(abajo, _MITAD @ SUELO)[0]])
    cv2.fillConvexPoly(m, np.rint(p).astype(np.int32), 0)
    return m


def _movimiento(antes, ahora, camara):
    """Cuánto se ha movido la cámara entre dos fotos, en píxeles enderezados. None si el fondo no permite saberlo."""
    puntos = cv2.goodFeaturesToTrack(antes, 150, 0.01, 8, mask=_fondo(camara))
    if puntos is None or len(puntos) < 15:
        return None
    nuevos, ok, _ = cv2.calcOpticalFlowPyrLK(antes, ahora, puntos, None, winSize=(21, 21), maxLevel=3)
    ok = ok.ravel() == 1
    if ok.sum() < 15:
        return None
    inv = np.linalg.inv(_MITAD @ SUELO)
    d = (cv2.perspectiveTransform(nuevos[ok], inv) - cv2.perspectiveTransform(puntos[ok], inv))[:, 0] * E
    # El desplazamiento con más puntos de acuerdo
    votos = (np.abs(d[:, None] - d[None]).max(2) < 1.5).sum(1)
    if votos.max() < 10:
        return None
    return np.median(d[np.abs(d - d[votos.argmax()]).max(1) < 1.5], 0)


def _camaras(fotos, camara, i, j):
    """Posición de la cámara en las fotos i..j de una ronda, entre dos momentos quietos. Devuelve también si es fiable."""
    pos, fiable = [camara[i]], True
    gris = cv2.cvtColor(fotos[i], cv2.COLOR_BGR2GRAY)
    for k in range(i + 1, j + 1):
        otro = cv2.cvtColor(fotos[k], cv2.COLOR_BGR2GRAY)
        d = _movimiento(gris, otro, pos[-1])
        if d is None:
            d, fiable = np.zeros(2), False
        pos.append(pos[-1] + (d if np.abs(d).max() > 0.3 else 0))
        gris = otro
    pos = np.array(pos)
    # El error acumulado hasta el siguiente momento quieto se reparte
    error = camara[j] - pos[-1]
    if np.abs(error).max() > E / 3:
        fiable = False
    return pos + np.linspace(0, 1, len(pos))[:, None] * error, fiable


# ---------------------------------------------------------------- una ronda

def _ver(mapas, camaras, puntos):
    """Cuánta tapa se ve en cada punto. puntos: (hipótesis, fotos, 2) en casillas."""
    x = np.rint((puntos[..., 0] + MARGEN) * E + camaras[:, 0]).astype(int).clip(0, ANCHO - 1)
    y = np.rint((puntos[..., 1] + MARGEN) * E + camaras[:, 1]).astype(int).clip(0, ALTO - 1)
    return mapas[np.arange(len(mapas)), y, x]


def _notas(mapas, camaras, t, inicio, dura):
    """Tapas vistas donde debían estar, sumadas en el tiempo: por cada caja quieta y por cada intercambio."""
    quieta = _ver(mapas, camaras, np.repeat(CELDAS[:, None], len(t), 1)).sum(1)
    a, b = CELDAS[[v[0] for v in VECINAS]], CELDAS[[v[1] for v in VECINAS]]
    s = (t[None] - inicio) / np.where(ES_DIAGONAL, dura * math.sqrt(2), dura)[:, None]
    s = s.clip(0, 1)[..., None]
    ida, vuelta = a[:, None] + (b - a)[:, None] * s, b[:, None] + (a - b)[:, None] * s
    return quieta, _ver(mapas, camaras, ida).sum(1) + _ver(mapas, camaras, vuelta).sum(1)


def _techo(quieta, pares):
    """Aproximación rápida de lo bien que se explica el tablero: la mejor opción de cada caja por separado."""
    mejor = quieta.copy()
    for k in (0, 1):
        np.maximum.at(mejor, [v[k] for v in VECINAS], pares / 2)
    return mejor.sum()


def _emparejar(quieta, pares, blandura=0.5):
    """Recorre todos los emparejamientos posibles casilla a casilla.

    Devuelve el mejor (destino de cada casilla) y la probabilidad de cada movimiento, como matriz 24x24.
    """
    base = quieta / blandura
    peso = {v: p / blandura for v, p in zip(VECINAS, pares)}
    hacia = [[b for a, b in VECINAS if a == i] for i in range(N)]
    # Estado: casillas ya usadas por una pareja anterior, a partir de la actual (bit 0 = la actual)
    pasos, capa = [], {0: 0.0}
    mejor, ruta = {0: 0.0}, []
    for i in range(N):
        sig, sig_mejor, de_donde, trans = {}, {}, {}, []
        for m, v in capa.items():
            if m & 1:
                opciones = [(m >> 1, 0.0, None)]
            else:
                opciones = [(m >> 1, base[i], i)]
                opciones += [((m | 1 << (b - i)) >> 1, peso[i, b], b) for b in hacia[i] if not m >> (b - i) & 1]
            for n, w, b in opciones:
                trans.append((m, n, w, b))
                sig[n] = v + w if n not in sig else np.logaddexp(sig[n], v + w)
                if n not in sig_mejor or mejor[m] + w > sig_mejor[n]:
                    sig_mejor[n], de_donde[n] = mejor[m] + w, (m, b)
        pasos.append((capa, trans))
        ruta.append(de_donde)
        capa, mejor = sig, sig_mejor
    total = capa[0]
    destino, m = np.arange(N), 0
    for i in reversed(range(N)):
        m, b = ruta[i][m]
        if b is not None:
            destino[i], destino[b] = b, i
    prob, atras = np.zeros((N, N)), {0: 0.0}
    for i in reversed(range(N)):
        previa = {}
        for m, n, w, b in pasos[i][1]:
            if n not in atras:
                continue
            v = w + atras[n]
            previa[m] = v if m not in previa else np.logaddexp(previa[m], v)
            if b is not None:
                p = math.exp(pasos[i][0][m] + v - total)
                prob[i, b] += p
                if b != i:
                    prob[b, i] += p
        atras = previa
    return destino, prob


def _ronda(mapas, camaras, t, desde, hasta):
    """Ajusta el comienzo y la velocidad de la ronda y busca el mejor emparejamiento."""
    mejor = (-1,)
    for paso in (0.06, 0.02):
        if len(mejor) == 1:
            inicios, duras = np.arange(desde - 0.15, desde + 0.25, paso), np.arange(0.2, 1.5, paso)
        else:
            inicios, duras = mejor[1] + np.arange(-2, 3) * paso, mejor[2] + np.arange(-2, 3) * paso
        for inicio in inicios:
            for dura in duras:
                if dura < 0.1 or inicio + dura > hasta + 0.15:
                    continue
                nota = _techo(*_notas(mapas, camaras, t, inicio, dura))
                if nota > mejor[0]:
                    mejor = (nota, inicio, dura)
    _, inicio, dura = mejor
    quieta, pares = _notas(mapas, camaras, t, inicio, dura)
    destino, prob = _emparejar(quieta, pares)
    # Calidad: qué parte de las tapas se ve donde dice el emparejamiento, solo mientras se mueven
    s = (t > inicio) & (t < inicio + dura * math.sqrt(2))
    p = ((t[s] - inicio)[None] / np.where(np.abs(CELDAS[destino] - CELDAS).sum(1) == 2, dura * math.sqrt(2), dura)[:, None]).clip(0, 1)
    puntos = CELDAS[:, None] + (CELDAS[destino] - CELDAS)[:, None] * p[..., None]
    calidad = float(_ver(mapas[s], camaras[s], puntos).mean()) if s.any() else 0.0
    return {"inicio": float(inicio), "fin": float(inicio + dura * math.sqrt(2)), "dura": float(dura), "fotos": int(s.sum()),
            "destino": destino, "prob": prob, "calidad": calidad}


# ---------------------------------------------------------------- contenidos

def _medir(foto):
    """Oro, rojo de la vida y azul o blanco del tomo en cada casilla destapada. None si no se ven los premios."""
    plano = _enderezar(foto, SUELO)
    # Las pantallas y los videos oscuros se llevan al mismo brillo: lo más claro del tablero son el oro y los tomos
    tablero = plano[MARGEN * E - 35:(MARGEN + FILAS - 1) * E + 20, MARGEN * E - 20:(MARGEN + COLUMNAS - 1) * E + 20]
    ganancia = min(254 / max(np.percentile(tablero.max(2), 99.5), 1), 1.6)
    plano = cv2.convertScaleAbs(plano, alpha=ganancia)
    camara, visto = _colocar(_crema(plano))
    if visto < 0.42:
        return None
    b, g, r = [c.astype(np.int16) for c in cv2.split(plano)]
    capas = ((r > 200) & (g > 170) & (b < 130) & (r - b > 100),
             (r > 170) & (g < 90) & (b < 110),
             (b > r + 45) & (b > 85) | (np.minimum(b, r) > 165))
    x0, y0 = (CELDAS + MARGEN).T * E + camara[:, None]
    fila = []
    for x, y in zip(x0.astype(int), y0.astype(int)):
        zona = np.s_[max(y - 30, 0):max(y + 8, 0), max(x - 17, 0):max(x + 18, 0)]
        fila.append([c[zona].mean() if c[zona].size else 0 for c in capas])
    # Antes de enseñar los premios las casillas están vacías: esas fotos no cuentan
    return fila if sum(m[0] > 0.004 for m in fila) >= 10 else None


def _contenidos(medidas):
    """Reparte 1 vida, 4 tomos, 12 de 500 y 7 de 150 según lo medido. Devuelve el tipo y su probabilidad por casilla."""
    m = np.array(medidas)
    # Un jugador delante tapa el oro un rato (percentil alto) o añade su propio rojo un rato (percentil medio)
    oro, rojo, libro = np.percentile(m[..., 0], 70, 0), np.median(m[..., 1], 0), np.median(m[..., 2], 0)
    duda = lambda v, corte: 1 / (1 + ((corte + 0.001) / (v + 0.001)) ** 5)  # por proporción: el tamaño cambia con el brillo
    # Las ollas grandes son 12: el corte va a medio camino entre la duodécima y la siguiente
    orden = np.sort(oro)[::-1] + 0.001
    corte = min(max(math.sqrt(orden[CUANTOS["500"] - 1] * orden[CUANTOS["500"]]), 0.006), 0.025)
    vida, grande, tomo = duda(rojo, 0.007), duda(oro, corte), duda(libro, 0.0095)
    prob = np.stack([vida, (1 - vida) * (1 - grande) * tomo, (1 - vida) * grande, (1 - vida) * (1 - grande) * (1 - tomo)], 1)
    # El reparto más probable con las cantidades conocidas
    mejores = {(0, 0, 0, 0): (0.0, ())}
    for i in range(N):
        sig = {}
        for usados, (nota, lista) in mejores.items():
            for k, tipo in enumerate(TIPOS):
                if usados[k] < CUANTOS[tipo]:
                    u = usados[:k] + (usados[k] + 1,) + usados[k + 1:]
                    n = nota + math.log(prob[i, k] + 1e-9)
                    if u not in sig or n > sig[u][0]:
                        sig[u] = (n, lista + (k,))
        mejores = sig
    (_, tipos), = mejores.values()
    return np.array(tipos), prob


# ---------------------------------------------------------------- todo junto

def _segundo(ruta):
    return float(ruta.stem[-6:])


def seguir(carpeta):
    """Sigue las cajas de una ráfaga. Devuelve un diccionario:

    tablero    24 casillas por filas: {"tipo", "confianza", "origen"}; None si no se puede seguir
    rondas     por ronda: inicio, fin, calidad (0-1), confianza (la de su caja más dudosa) y parejas
    inicial    lo que había en cada casilla antes de mezclar
    vida       las 3 casillas donde más probable es la vida: (casilla, probabilidad)
    avisos     lo que no cuadra
    foto, camara   última foto con las cajas cerradas y dónde está el tablero en ella
    """
    cv2.setNumThreads(1)
    rutas = sorted(Path(carpeta).glob("*.jpg"), key=_segundo)
    avisos, fotos = [], {}
    resultado = {"tablero": None, "rondas": [], "inicial": None, "vida": [], "avisos": avisos, "foto": None, "camara": None}

    with ThreadPoolExecutor(2) as hilos:
        def leer(indices):
            indices = [i for i in indices if 0 <= i < len(rutas) and i not in fotos]
            fotos.update(zip(indices, hilos.map(lambda i: _leer(rutas[i]), indices)))

        # Una de cada 4 fotos hasta que las cajas están cerradas; desde ahí, todas
        cierre = None
        for i in range(0, len(rutas), 16):
            leer(range(i, i + 16, 4))
            cerradas = [k for k in range(i, i + 16, 4) if fotos.get(k) and fotos[k][2][1] > 0.65]
            if cerradas:
                cierre = cerradas[0]
                break
        if cierre is None:
            avisos.append("no se ve el tablero con las cajas cerradas")
            return resultado
        medidas = [m for m in hilos.map(lambda k: _medir(fotos[k][0]), [k for k in fotos if k < cierre and fotos[k]
                                                                        and fotos[k][2][1] < 0.45]) if m]
        tope = _segundo(rutas[cierre]) + 16  # la mezcla dura unos 12 segundos
        leer(k for k in range(cierre - 3, len(rutas)) if _segundo(rutas[k]) < tope)
        ultima = _leer(rutas[-1])

    indices = [k for k in sorted(fotos) if k >= cierre - 3 and fotos[k]]
    t = np.array([_segundo(rutas[k]) for k in indices])
    imagenes = [fotos[k][0] for k in indices]
    mapas = np.array([fotos[k][1] for k in indices])
    camara = np.array([fotos[k][2][0] for k in indices])
    visto = np.array([fotos[k][2][1] for k in indices])
    quieto = np.where(visto > 0.88 * np.percentile(visto, 85))[0]

    # Una ronda es lo que hay entre dos momentos quietos
    acumulada, rondas = np.eye(N), []
    lugar = np.arange(N)  # lugar[i]: dónde está ahora la caja que empezó en i
    final = None
    for i, j in zip(quieto[:-1], quieto[1:]):
        if j - i < 2:
            continue
        pos, fiable = _camaras(imagenes, camara, i, j)
        s = np.s_[i:j + 1]
        r = _ronda(mapas[s], pos, t[s], t[i], t[j])
        if not fiable:
            # Quizá la cámara saltó de golpe: se prueba el salto en cada foto y se queda el que mejor cuadra
            for k in range(1, j - i + 1):
                salto = np.where(np.arange(j - i + 1)[:, None] < k, camara[i], camara[j])
                otra = _ronda(mapas[s], salto, t[s], t[i], t[j])
                if otra["calidad"] > r["calidad"]:
                    r = otra
            fiable = r["calidad"] > 0.85
        movidas = int((r["destino"] != np.arange(N)).sum())
        if movidas == 0 or (not rondas and r["calidad"] < 0.7):
            continue  # algo tapó el tablero, o la explosión de espadas del principio
        if t[j] - t[i] > 2.5 or not fiable:
            avisos.append(f"ronda {len(rondas) + 1}: la cámara o el tiempo no son seguros")
        # Si lo que se ve no se explica bien con parejas, el reparto deja de ser seguro
        peso = min(1, max(0, (r["calidad"] - 0.5) / 0.3)) * (1 if fiable else 0.6)
        al_azar = (np.abs(CELDAS[:, None] - CELDAS[None]).max(2) <= 1).astype(float)
        prob = peso * r["prob"] + (1 - peso) * al_azar / al_azar.sum(1, keepdims=True)
        acumulada, lugar, final = acumulada @ prob, r["destino"][lugar], j
        r.update(prob=prob, confianza=float(prob[np.arange(N), r["destino"]].min()),
                 parejas=[(a, int(b)) for a, b in enumerate(r["destino"]) if a < b])
        rondas.append(r)
        if len(rondas) == RONDAS:
            break
    resultado["rondas"] = rondas
    if len(rondas) != RONDAS:
        avisos.append(f"se han visto {len(rondas)} rondas de {RONDAS}: el tablero final no es seguro")
        acumulada = acumulada * 0.5
    if len(medidas) < 3:
        avisos.append("no se ha visto qué había en las casillas")
        return resultado

    tipos, prob = _contenidos(medidas)
    contados = np.bincount(prob.argmax(1), minlength=4)
    if (contados != list(CUANTOS.values())).any():
        avisos.append("lo leído no cuadra con 1 vida, 4 tomos, 12 de 500 y 7 de 150: " + ", ".join(
            f"{c} de {k}" for k, c in zip(TIPOS, contados)))
    resultado["inicial"] = [{"tipo": TIPOS[k], "confianza": float(prob[i, k])} for i, k in enumerate(tipos)]
    al_final = acumulada.T @ prob  # probabilidad de cada tipo en cada casilla final
    tablero = [None] * N
    for i, k in enumerate(tipos):
        tablero[lugar[i]] = {"tipo": TIPOS[k], "confianza": float(al_final[lugar[i], k]), "origen": i}
    resultado["tablero"] = tablero
    resultado["vida"] = [(int(i), float(al_final[i, 0])) for i in np.argsort(-al_final[:, 0])[:3]]

    # La última foto en la que siguen todas las cajas
    if ultima and ultima[2][1] > 0.88 * np.percentile(visto, 85):
        resultado["foto"], resultado["camara"] = rutas[-1], ultima[2][0]
    else:
        k = quieto[-1] if final is None else quieto[quieto >= final][-1]
        resultado["foto"], resultado["camara"] = rutas[indices[k]], camara[k]
    return resultado


COLORES = {"VIDA": (40, 40, 255), "TOMO": (255, 130, 30), "500": (0, 225, 255)}


def marcar(resultado, salida):
    """Dibuja el resultado sobre la última foto."""
    foto = cv2.imread(str(resultado["foto"]))
    centros = cv2.perspectiveTransform((CELDAS + resultado["camara"] / E)[None], TAPAS)[0]
    for caja, (x, y) in zip(resultado["tablero"], np.rint(centros).astype(int).tolist()):
        dudosa = caja["confianza"] < POCA
        if caja["tipo"] == "150" and not dudosa:
            continue
        # Con menos de 0,4 solo «?», salvo la vida y los tomos: aun dudosos son la mejor caja para probar
        tipo = caja["tipo"] if caja["confianza"] >= (0.25 if caja["tipo"] in ("VIDA", "TOMO") else 0.4) else ""
        color = COLORES.get(tipo, (200, 200, 200))
        texto = tipo + ("?" if dudosa else "")
        escala = 1.3 if tipo == "VIDA" else 0.9
        (ancho, alto), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, escala, 3)
        e = (x - ancho // 2 - 8, y - alto // 2 - 8), (x + ancho // 2 + 8, y + alto // 2 + 8)
        cv2.rectangle(foto, *e, (0, 0, 0), -1)
        cv2.rectangle(foto, *e, color, 5 if tipo == "VIDA" else 2)
        cv2.putText(foto, texto, (x - ancho // 2, y + alto // 2), cv2.FONT_HERSHEY_SIMPLEX, escala, color, 3, cv2.LINE_AA)
    # imencode y no imwrite: así funciona también con tildes en la ruta
    Path(salida).write_bytes(cv2.imencode(Path(salida).suffix or ".png", foto)[1].tobytes())


def _tabla(casillas):
    return "\n".join("  " + "  ".join(f"{c['tipo'] + ('?' if c['confianza'] < POCA else ''):<5}"
                                      for c in casillas[f * COLUMNAS:(f + 1) * COLUMNAS]) for f in range(FILAS))


def en_vivo(carpeta, desde=22, limite=60):
    """Mientras rafaga.py graba: repite el cálculo hasta ver las 7 rondas (o al pasar el límite) y dice qué cajas abrir."""
    carpeta = Path(carpeta)
    r = None
    while True:
        fotos = sorted(carpeta.glob("*.jpg"))
        segundo = _segundo(fotos[-1]) if fotos else 0
        parada = bool(fotos) and time.time() - fotos[-1].stat().st_mtime > 3  # la ráfaga ya terminó
        if segundo >= desde or parada:
            try:
                r = seguir(carpeta)
            except Exception as e:  # una foto a medio escribir: se repite en la vuelta siguiente
                if parada:
                    print(f"[mezcla] No pude seguir las cajas: {e}", flush=True)
                    return
            rondas = r["rondas"] if r else []
            quietas = len(rondas) >= 5 and segundo - rondas[-1]["fin"] > 2.5  # entre rondas nunca pasan 1,5 s
            if len(rondas) >= RONDAS or quietas or segundo > limite or parada:
                break
        time.sleep(0.4)
    if not r or not r["tablero"]:
        print("[mezcla] No pude seguir las cajas", flush=True)
        return
    salida = carpeta / "cajas.png"
    marcar(r, salida)
    partes = []
    for tipo in ("VIDA", "TOMO", "500"):
        casillas = [f"{nombre(i)}{'' if c['confianza'] >= POCA else ' (dudosa)'}" for i, c in enumerate(r["tablero"]) if c["tipo"] == tipo]
        if casillas:
            partes.append(f"{tipo}: " + "; ".join(casillas))
    dudas = "" if len(r["rondas"]) == 7 else f" Vi {len(r['rondas'])} rondas de 7: poco fiable."
    print(f"[mezcla] {'. '.join(partes)}.{dudas} Foto: {salida}", flush=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("carpeta")
    p.add_argument("--salida", default=None, help="por defecto, cajas.png dentro de la carpeta")
    p.add_argument("--detalle", action="store_true", help="parejas de cada ronda y confianza de cada caja")
    p.add_argument("--en-vivo", action="store_true", help="la ráfaga aún se está grabando: espera a la séptima ronda")
    a = p.parse_args()
    if a.en_vivo:
        return en_vivo(a.carpeta)
    t = time.time()
    r = seguir(a.carpeta)
    calculo = time.time() - t
    if r["inicial"]:
        print("Al principio:\n" + _tabla(r["inicial"]))
    for n, x in enumerate(r["rondas"], 1):
        print(f"Ronda {n}: {x['inicio']:.2f}-{x['fin']:.2f} s, {len(x['parejas'])} parejas, {x['fotos']} fotos, "
              f"calidad {x['calidad']:.2f}, confianza {x['confianza']:.3f}")
        if a.detalle:
            print("   " + ", ".join(f"{p // COLUMNAS + 1}.{p % COLUMNAS + 1}-{q // COLUMNAS + 1}.{q % COLUMNAS + 1}" for p, q in x["parejas"]))
    for aviso in r["avisos"]:
        print("Aviso:", aviso)
    if r["tablero"]:
        print("Al final:\n" + _tabla(r["tablero"]))
        for tipo in ("VIDA", "TOMO"):
            for i, c in enumerate(r["tablero"]):
                if c["tipo"] == tipo:
                    print(f"{tipo}: {nombre(i)} (confianza {c['confianza']:.2f}; empezó en {nombre(c['origen'])})")
        if r["vida"][0][1] < POCA:
            print("La vida no es segura. Más probable en: " + "; ".join(f"{nombre(i)} ({p:.2f})" for i, p in r["vida"]))
        if a.detalle:
            for f in range(FILAS):
                print("   " + " ".join(f"{c['confianza']:.3f}" for c in r["tablero"][f * COLUMNAS:(f + 1) * COLUMNAS]))
        salida = a.salida or Path(a.carpeta) / "cajas.png"
        marcar(r, salida)
        print(f"Foto: {salida}")
    print(f"Calculado en {calculo:.1f} s")


if __name__ == "__main__":
    main()
