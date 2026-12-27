"""Vigila Dota 2: una foto por segundo y análisis de Opus al cambiar la tarjeta.

    python vigilar.py --heroe sniper    empieza a vigilar (sigue hasta --parar o cerrar Dota)
    python vigilar.py --avisos          imprime una línea por cada decisión nueva
    python vigilar.py --ahora           la decisión de lo que hay en pantalla; la espera si falta
    python vigilar.py --sin-consejos    no da consejos de juego al acabar la ronda o caer
    python vigilar.py --parar           termina la vigilancia

Todo lo de la partida queda en partida/: ultima.jpg, estado.json, avisos.log y plan.md
(el plan lo escribe la sesión con la guía en vivo y se borra al empezar otra partida).
"""

import argparse
import base64
import ctypes
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

import captura

RAIZ = Path(__file__).resolve().parent
PARTIDA = RAIZ / "partida"
TARJETAS = PARTIDA / "tarjetas"
ULTIMA = PARTIDA / "ultima.jpg"
ESTADO = PARTIDA / "estado.json"
AVISOS = PARTIDA / "avisos.log"
LEIDO = PARTIDA / "avisos.leido"
PLAN = PARTIDA / "plan.md"
INVENTARIO = PARTIDA / "inventario.md"
PARAR = PARTIDA / "parar"

MODELO = "opus"
ESFUERZO = "low"  # casi toda la espera es razonamiento: con «medium» tarda unos 3 segundos más y decide casi igual
MAX_TARJETAS = 30
ESPERA_DOTA = 120  # segundos sin la ventana de Dota antes de terminar
LIMITE_ANALISIS = 45
SIN_VENTANA = 0x08000000  # CREATE_NO_WINDOW


# --- Detección (sin modelo) -------------------------------------------------

def _plantilla(nombre):
    return np.array(Image.open(RAIZ / "plantillas" / nombre).convert("L"))


def _buscar(gris, caja, plantilla):
    """(parecido, x) del mejor sitio de la plantilla dentro de la caja."""
    x0, y0, x1, y1 = caja
    _, parecido, _, (x, _) = cv2.minMaxLoc(
        cv2.matchTemplate(gris[y0:y1, x0:x1], plantilla, cv2.TM_CCOEFF_NORMED))
    return float(parecido), x0 + x


def _parecido(gris, caja, plantilla):
    return _buscar(gris, caja, plantilla)[0]


class Detector:
    """Coordenadas medidas a 2560x1440; las demás resoluciones 16:9 se escalan."""

    X_CARTEL = 150  # cartel «TIENDA» con cuatro columnas

    def __init__(self):
        self.tienda = _plantilla("tienda.png")
        self.cerrar = _plantilla("cerrar.png")

    @staticmethod
    def _normal(imagen):
        if imagen.size != (2560, 1440):
            imagen = imagen.resize((2560, 1440), Image.BILINEAR)
        return np.array(imagen)

    def medir(self, rgb):
        gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        # Madera verde de las cartas: el verde domina al rojo y supera un poco al azul.
        z = rgb[520:880:4, 860:2140:4].astype(int)
        r, g, b = z[..., 0], z[..., 1], z[..., 2]
        verde = float(((g > r * 1.5) & (g >= b) & (g > 40) & (b > r)).mean())
        return gris, {
            "tienda": self._cartel(gris)[0],
            "engarce": _parecido(gris, (2370, 780, 2470, 1000), self.cerrar),
            "cartas": verde,
        }

    def _cartel(self, gris):
        """(parecido, desplazamiento). Con tres columnas la tienda sale más estrecha y centrada:
        el cartel se corre unos 200 píxeles a la derecha."""
        parecido, x = _buscar(gris, (135, 240, 235, 580), self.tienda)
        if parecido > 0.8:
            return parecido, 0
        parecido, x2 = _buscar(gris, (235, 240, 640, 580), self.tienda)
        return parecido, x2 - self.X_CARTEL

    def leer(self, imagen):
        """Devuelve (tipo, huella). tipo None = no hay tarjeta."""
        rgb = self._normal(imagen)
        gris, m = self.medir(rgb)
        if m["engarce"] > 0.8:  # va antes: se abre encima de la tienda
            return "engarce", [self._texto(gris, (1200, 780, 2420, 960), 170)]
        if m["tienda"] > 0.8:
            d = self._cartel(gris)[1]
            zonas = [(x, 158, x + 385, 196) for x in range(280 + d, 1800 - d, 403)]  # títulos
            zonas += [(1920 - d, 205, 2170 - d, 405), (1920 - d, 455, 2260 - d, 725)]  # aumento y ofertas
            zonas += [(1085, 1168, 1185, 1206)]  # oro: cambia con cada compra
            return "tienda", [self._texto(gris, z, 200) for z in zonas]
        if m["cartas"] > 0.20:
            return "cartas", [self._texto(gris, (860, 540, 2140, 1000), 200)]
        return None, []

    @staticmethod
    def _texto(gris, caja, umbral):
        """Mapa borroso del texto claro: ignora brillos y desplazamientos de 1 o 2 píxeles."""
        x0, y0, x1, y1 = caja
        t = (gris[y0:y1, x0:x1] > umbral).astype(np.float32)
        return cv2.GaussianBlur(t, (0, 0), 2)


class Momento:
    """Fin de ronda y caídas, por la cabecera, el retrato en gris y los corazones."""

    CADA = 3  # segundos entre fotos guardadas del combate

    def __init__(self):
        self.letrero = _plantilla("continuacion.png")  # «A CONTINUACIÓN:», solo entre salas
        self.reiniciar()

    def reiniciar(self):
        self.fotos = []  # (hora, vida, foto reducida)
        self.previo = self.corazones = None
        self.caida = -99  # hora de la última
        self.sin_panel = 0

    def medir(self, rgb):
        gris = cv2.cvtColor(rgb[84:120, 1080:1480], cv2.COLOR_RGB2GRAY)
        r, g, b = (rgb[76:108, 235:345, i].astype(int) for i in range(3))
        rojo = int(((r > 150) & (g < 110) & (b < 100)).sum())  # unos 280 píxeles por corazón
        retrato = rgb[22:68, 240:330].astype(int)  # en gris mientras está muerto
        color = float((retrato.max(2) - retrato.min(2)).mean())
        r, g, b = (rgb[1366:1382, 1000:1450, i].astype(int) for i in range(3))
        vida = float(((g > r * 1.3) & (g > b * 1.3) & (g > 70)).mean())
        r, g, b = (rgb[1404:1420, 1000:1450, i].astype(int) for i in range(3))
        mana = float(((b > r * 1.3) & (b > 90)).mean())
        letrero = float(cv2.matchTemplate(gris, self.letrero, cv2.TM_CCOEFF_NORMED).max())
        return {"entre": letrero > 0.65, "rojo": rojo, "muerto": color < 15, "vida": min(1.0, vida / 0.86),
                "panel": vida > 0.02 or mana > 0.02}

    def leer(self, imagen, hora):
        """Devuelve None, «ronda» o «caida». La ronda y los corazones exigen dos fotos seguidas
        iguales; el retrato gris no: no se confunde y se puede revivir en 2 segundos."""
        m, p = self.medir(Detector._normal(imagen)), self.previo
        self.previo = m
        if not m["panel"]:  # menú, carga u otra pantalla
            self.sin_panel += 1
            if self.sin_panel == 6:
                self.reiniciar()
            return None
        self.sin_panel = 0
        if not m["entre"] and (not self.fotos or hora - self.fotos[-1][0] >= self.CADA):
            self.fotos.append((hora, m["vida"], imagen.resize((1280, 720), Image.BILINEAR)))
            if len(self.fotos) > 6:  # quedan las 3 últimas y las 3 con menos vida
                viejas = sorted(self.fotos[:-3], key=lambda f: f[1])[:3]
                self.fotos = sorted(viejas, key=lambda f: f[0]) + self.fotos[-3:]
        if not p or not p["panel"]:
            return None
        cayo = m["muerto"] and not p["muerto"]
        if abs(m["rojo"] - p["rojo"]) < 60:
            if self.corazones is not None and m["rojo"] < self.corazones - 200:
                cayo = cayo or hora - self.caida > 30  # la misma caída, si fue hace poco
            self.corazones = m["rojo"]
        if cayo:
            self.caida = hora
        if m["entre"] and p["entre"] and len(self.fotos) > 2:
            return "ronda"
        return "caida" if cayo and self.fotos else None


class Regreso:
    """Vuelta al combate tras una tienda o elección: el momento de buscar la guía."""

    def __init__(self, momento=None):
        self.momento = momento or Momento()
        self.pendiente, self.seguidas = False, 0

    def mirar(self, imagen, tarjeta):
        """True una sola vez, con tres fotos seguidas de combate después de una tarjeta."""
        if tarjeta:
            self.pendiente, self.seguidas = True, 0
        elif self.pendiente:
            m = self.momento.medir(Detector._normal(imagen))
            self.seguidas = self.seguidas + 1 if m["panel"] and not m["entre"] else 0
            if self.seguidas == 3:
                self.pendiente = False
                return True
        return False


def distancia(a, b):
    """0 = mismo texto, cerca de 1 = texto distinto. Toma la zona que más cambió."""
    if len(a) != len(b):
        return 1.0
    peor = 0.0
    for p, q in zip(a, b):
        total = float(p.sum() + q.sum())
        if total > 60:
            peor = max(peor, float(np.abs(p - q).sum()) / total)
    return peor


UMBRAL = {"tienda": 0.10, "cartas": 0.45, "engarce": 0.35}


def misma(a, b):
    return a[0] == b[0] and (a[0] is None or distancia(a[1], b[1]) < UMBRAL[a[0]])


def misma_oferta(a, b):
    """Dos fotos de la misma tienda sin renovar. Un cartel del cursor tapa un solo título; renovar cambia varios."""
    if a[0] != "tienda" or b[0] != "tienda" or len(a[1]) != len(b[1]):
        return False
    return sum(distancia([p], [q]) > 0.2 for p, q in zip(a[1][:-3], b[1][:-3])) < 2


# --- Análisis (Opus) --------------------------------------------------------

def _seccion(titulo):
    texto = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(titulo)}\n(.*?)(?=^## |\Z)", texto, re.S | re.M)
    if not m:
        raise SystemExit(f"Falta la sección «{titulo}» en CLAUDE.md")
    return f"## {titulo}\n{m.group(1).strip()}"


def instrucciones():
    return "\n\n".join([
        (RAIZ / "analista.md").read_text(encoding="utf-8").strip(),
        _seccion("Orden para evaluar la tienda"),
        _seccion("Recompensas de personajes"),
    ])


class Opus:
    """Un proceso de Claude ya abierto esperando la foto: ahorra el arranque en cada tarjeta."""

    def __init__(self, guion="instrucciones.txt"):
        exe = shutil.which("claude")
        if not exe:
            raise SystemExit("No encuentro el comando claude.")
        self.p = subprocess.Popen(
            [exe, "-p", "--model", MODELO, "--effort", ESFUERZO,
             "--input-format", "stream-json", "--output-format", "stream-json",
             "--verbose", "--include-partial-messages", "--tools", "",
             "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
             "--system-prompt-file", str(PARTIDA / guion)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", creationflags=SIN_VENTANA, cwd=PARTIDA,
        )

    @staticmethod
    def _foto(imagen):
        b = io.BytesIO()
        imagen.save(b, "JPEG", quality=92)
        return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                            "data": base64.b64encode(b.getvalue()).decode()}}

    def preguntar(self, imagenes, texto, al_tener_orden=lambda linea: None):
        if not isinstance(imagenes, list):
            imagenes = [imagenes]
        mensaje = {"type": "user", "message": {
            "role": "user", "content": [*map(self._foto, imagenes), {"type": "text", "text": texto}]}}
        reloj = threading.Timer(LIMITE_ANALISIS, self.cerrar)
        reloj.start()
        dicho, avisado, final = "", False, None
        try:
            self.p.stdin.write(json.dumps(mensaje) + "\n")
            self.p.stdin.close()
            for linea in self.p.stdout:
                try:
                    d = json.loads(linea)
                except ValueError:
                    continue
                if d.get("type") == "stream_event":
                    dicho += d["event"].get("delta", {}).get("text") or ""
                    if not avisado and "\n" in dicho.strip():
                        avisado = True
                        al_tener_orden(dicho.strip().split("\n")[0])
                elif d.get("type") == "result":
                    final = d
        except OSError:
            pass
        finally:
            reloj.cancel()
            self.cerrar()
        if not final or final.get("is_error"):
            raise RuntimeError((final or {}).get("result") or "Opus no respondió")
        return final["result"].strip(), sorted(final.get("modelUsage") or {})

    def cerrar(self):
        if self.p.poll() is None:  # /T: en Windows claude es un .cmd con un proceso hijo
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.p.pid)],
                           capture_output=True, creationflags=SIN_VENTANA)


class Analista:
    def __init__(self, heroe):
        self.heroe = heroe
        self.candado = threading.Lock()
        self.turno = 0
        self.historia = []
        self.resueltas = []  # (lectura, plan, texto): reabrir lo mismo no vuelve a preguntar
        self.en_curso = None
        self.lectura = (None, [])  # la tarjeta de en_curso
        self.protegido = None  # (turno, opus, lectura): análisis de esta tienda que se deja terminar
        self.listo = Opus()
        self.estado = {"tarjeta": None, "id": 0, "analizando": False, "decision": None}

    def guardar(self, **cambios):
        self.estado.update(cambios)
        self.estado["hora"] = time.time()
        self.estado["pid"] = os.getpid()
        _escribir(ESTADO, json.dumps(self.estado, ensure_ascii=False, indent=1).encode())

    def sin_tarjeta(self):
        with self.candado:
            self.turno += 1
            sobran = [self.en_curso, self.protegido and self.protegido[1]]
            self.en_curso = self.protegido = None
            self.lectura = (None, [])
            self.guardar(tarjeta=None, id=self.turno, analizando=False, decision=None)
        self._cerrar(sobran)

    @staticmethod
    def _cerrar(sobran):
        for opus in sobran:
            if opus:
                opus.cerrar()

    def nueva(self, lectura, imagen):
        tipo, plan = lectura[0], _plan()
        for vista, con_plan, texto in self.resueltas:
            if con_plan == plan and misma(vista, lectura):
                self.sin_tarjeta()
                with self.candado:
                    self.guardar(tarjeta=tipo, decision=texto)
                    avisar(f"[{tipo}] {texto.splitlines()[0]}")
                return None
        with self.candado:
            sobran = [self.en_curso]
            if self.protegido and not misma_oferta(self.protegido[2], lectura):
                sobran.append(self.protegido[1])
                self.protegido = None
            # Cada compra cambia la tienda antes de que Opus responda. Si siempre se cancelara, nunca
            # habría aviso: el primer análisis sin respuesta termina y los de en medio se cancelan.
            if (self.en_curso and not self.protegido and self.estado["analizando"]
                    and misma_oferta(self.lectura, lectura)):
                self.protegido = (self.turno, self.en_curso, self.lectura)
                sobran.remove(self.en_curso)
            self.turno += 1
            turno, self.lectura = self.turno, lectura
            self.en_curso, self.listo = self.listo, None
            opus = self.en_curso
            self.guardar(tarjeta=tipo, id=turno, analizando=True, decision=None)
        self._cerrar(sobran)
        hilo = threading.Thread(target=self._analizar, args=(turno, opus, lectura, imagen), daemon=True)
        hilo.start()
        self.listo = Opus()
        return hilo

    caidas = 0  # las cuenta el consejero

    def _pregunta(self, tipo, plan):
        previas = "\n".join(f"- {h}" for h in self.historia[-5:]) or "(ninguna)"
        return (f"VENTANA: {tipo}\nHÉROE: {self.heroe or 'el del panel inferior'}\n"
                f"CAÍDAS EN LA PARTIDA: {self.caidas}\n"
                f"INVENTARIO (leído al salir de la última tienda; lo que haya comprado ahora se ve en la foto):\n"
                f"{_leer(INVENTARIO) or '(sin leer)'}\n\n"
                f"PLAN:\n{plan or '(vacío)'}\n\nÓRDENES ANTERIORES (pudo no seguirlas; "
                f"manda lo que se ve):\n{previas}\n\nDi qué hacer ahora.")

    def _analizar(self, turno, opus, lectura, imagen):
        inicio, tipo, plan = time.time(), lectura[0], _plan()

        def orden(linea):
            with self.candado:
                if turno != self.turno:
                    if self.protegido and self.protegido[0] == turno:
                        self.protegido = None
                        if "renueva" not in linea.lower():  # pudo renovar ya: no pagar dos veces
                            self.historia.append(f"{tipo}: {linea}")
                            avisar(f"[{tipo}] {linea}")
                    return
                if self.protegido:  # llegó antes la más reciente
                    viejo, self.protegido = self.protegido[1], None
                    threading.Thread(target=viejo.cerrar, daemon=True).start()
                seg = round(time.time() - inicio, 1)
                self.historia.append(f"{tipo}: {linea}")
                self.guardar(analizando=False, decision=linea, segundos=seg)
                avisar(f"[{tipo}] {linea}")

        try:
            try:
                texto, modelos = opus.preguntar(imagen, self._pregunta(tipo, plan), orden)
            except RuntimeError:
                with self.candado:
                    if turno != self.turno:
                        if self.protegido and self.protegido[0] == turno:
                            self.protegido = None  # falló: que la próxima compra proteja a otro
                        return
                    opus = self.en_curso = Opus()  # el que esperaba falló: uno nuevo, una vez
                texto, modelos = opus.preguntar(imagen, self._pregunta(tipo, plan), orden)
        except Exception as e:  # el fallo se avisa: el silencio parecería «sin novedades»
            with self.candado:
                if turno == self.turno:
                    self.guardar(analizando=False, error=str(e)[:200])
                    avisar(f"[error] No pude analizar la ventana ({tipo}): {str(e)[:120]}")
            return
        if turno != self.turno:
            orden(texto.splitlines()[0])  # si respondió en una sola línea y era el protegido
            return
        with self.candado:
            if turno != self.turno:
                return
            if self.estado["decision"] is None:  # respondió en una sola línea
                self.historia.append(f"{tipo}: {texto}")
                avisar(f"[{tipo}] {texto}")
            self.guardar(analizando=False, decision=texto, modelos=modelos,
                         segundos_total=round(time.time() - inicio, 1), error=None)
            self.resueltas = [(lectura, plan, texto), *self.resueltas[:7]]


class Inventario:
    """Recuerda los objetos. Al volver al combate, con calma, un Opus aparte lee el panel ampliado junto con lo
    que ya tenía y las tiendas que acaba de cerrar, y lo deja en inventario.md para la próxima decisión."""

    PANEL = (980, 1240, 2360, 1440)  # a 2560x1440: habilidades, objetos, aumentos sueltos y souvenirs

    def __init__(self, heroe):
        self.heroe = heroe
        self.candado = threading.Lock()
        self.vistas = []  # (tipo, foto) de las tarjetas desde la última lectura
        self.en_curso = None

    def tarjeta(self, tipo, imagen):
        with self.candado:
            foto = imagen.resize((1920, 1080), Image.LANCZOS)
            otras = [v for v in self.vistas if v[0] != tipo]
            self.vistas = [*otras, *[v for v in self.vistas if v[0] == tipo][-1:], (tipo, foto)]

    def leer(self, imagen, historia):
        with self.candado:
            vistas, self.vistas = self.vistas, []
        threading.Thread(target=self._leer, args=(imagen, vistas, list(historia[-6:])), daemon=True).start()

    def _panel(self, imagen):
        ancho, alto = imagen.size
        x0, y0, x1, y1 = self.PANEL
        recorte = imagen.crop((x0 * ancho // 2560, y0 * alto // 1440, x1 * ancho // 2560, y1 * alto // 1440))
        return recorte.resize(((x1 - x0) * 3 // 2, (y1 - y0) * 3 // 2), Image.LANCZOS)

    def _leer(self, imagen, vistas, ordenes):
        opus = None
        try:
            opus = self.en_curso = Opus("inventario.txt")
            texto, _ = opus.preguntar(
                [*(f for _, f in vistas), self._panel(imagen)],
                f"HÉROE: {self.heroe or 'el del panel inferior'}\nPLAN (con sus recetas):\n{_plan() or '(vacío)'}\n\n"
                f"INVENTARIO ANTERIOR:\n"
                f"{_leer(INVENTARIO) or '(ninguno)'}\n\nÓRDENES:\n"
                + ("\n".join(f"- {o}" for o in ordenes) or "(ninguna)") + "\n\nEscribe el inventario de ahora.")
            if not texto.startswith("OBJETOS:"):
                raise RuntimeError("respuesta sin inventario")
            _escribir(INVENTARIO, texto.encode())
            print("inventario al día", flush=True)
        except (Exception, SystemExit) as e:  # se queda el anterior; las fotos sirven para la próxima lectura
            with self.candado:
                self.vistas = [*vistas, *self.vistas][-4:]
            print(f"inventario sin leer: {str(e)[:150]}", flush=True)
        finally:
            if self.en_curso is opus:
                self.en_curso = None

    def cerrar(self):
        if self.en_curso:
            self.en_curso.cerrar()


class Consejero:
    """Un consejo corto antes de cada sala y tras cada caída, con su propio Opus. Las tarjetas mandan: si se abre
    una, el consejo se cancela. Sus fallos se quedan aquí y nunca detienen la vigilancia."""

    LIMITE = 20  # segundos: más tarde ya no sirve

    def __init__(self, heroe):
        self.heroe = heroe
        self.momento = Momento()
        self.candado = threading.Lock()
        self.turno = 0
        self.dichos = []
        self.en_curso = self.listo = None
        self.cerrado = False
        self.caidas = 0
        self.pide = None  # momento del consejo que se está pensando
        self.ultimas = []  # fotos de la sala que acaba de terminar
        self.falta = False  # en el descanso, aún sin consejo para la próxima sala
        self._en_hilo(self._preparar)

    @staticmethod
    def _en_hilo(f, *args):
        threading.Thread(target=f, args=args, daemon=True).start()

    def _preparar(self):
        with self.candado:
            if not self.listo and not self.cerrado:
                self.listo = Opus("consejero.txt")

    def mirar(self, imagen, hora):
        antes = self.momento.previo
        momento = self.momento.leer(imagen, hora)
        previo = self.momento.previo
        if previo is None:  # menú o carga larga: el seguimiento empieza de cero
            self.falta = False
        elif momento == "caida":
            self.caidas += 1
            self._lanzar(momento, self.momento.fotos)
        elif momento == "ronda":
            self.ultimas, self.momento.fotos = self.momento.fotos[-4:], []
            self.falta = True
        elif previo["panel"] and not previo["entre"]:
            self.falta = False
        elif self.falta and antes and antes["entre"]:
            # Dos fotos de descanso sin tarjeta encima: el letrero dice qué sala viene.
            self.falta = False
            ahora = (hora, previo["vida"], imagen.resize((1280, 720), Image.BILINEAR))
            self._lanzar("ronda", [*self.ultimas, ahora])

    def _lanzar(self, momento, fotos):
        self.callar(repetir=False)
        self.pide = momento
        self._en_hilo(self._aconsejar, self.turno, momento, [f[2] for f in fotos], min(f[1] for f in fotos))

    def tarjeta(self):
        """Se abrió una tarjeta: calla, y el consejo de la próxima sala queda para cuando cierre."""
        self.callar(repetir=True)
        self.momento.previo = None

    def callar(self, repetir):
        """No espera a nada: cerrar el proceso va en otro hilo."""
        self.turno += 1
        if repetir and self.pide == "ronda":
            self.falta = True
        self.pide = None
        self._en_hilo(self._cerrar_en_curso, self.turno)

    def _cerrar_en_curso(self, turno):
        with self.candado:
            viejo = self.en_curso if self.en_curso and self.en_curso[0] < turno else None
            if viejo:
                self.en_curso = None
        if viejo:
            viejo[1].cerrar()

    def _aconsejar(self, turno, momento, fotos, minima):
        inicio = time.time()
        que = ("descanso antes de la próxima sala; la última foto es de ahora y su letrero de arriba dice cuál viene"
               if momento == "ronda" else "el usuario acaba de caer")
        previos = "\n".join(f"- {d}" for d in self.dichos[-5:]) or "(ninguno)"
        texto = (f"MOMENTO: {que}. Vida más baja vista: {minima:.0%}. Caídas: {self.caidas}\n"
                 f"HÉROE: {self.heroe or 'el del panel inferior'}\nPLAN:\n{_plan() or '(vacío)'}\n\n"
                 f"CONSEJOS ANTERIORES:\n{previos}\n\nDi el consejo o NADA.")
        try:
            for _ in range(2):  # el que esperaba pudo morir: se repite una vez con uno nuevo
                with self.candado:
                    if turno != self.turno or self.cerrado:
                        return
                    opus, self.listo = self.listo or Opus("consejero.txt"), None
                    self.en_curso = (turno, opus)
                try:
                    dicho, _ = opus.preguntar(fotos, texto)
                    break
                except RuntimeError:
                    continue
            else:
                raise RuntimeError("Opus no respondió")
            dicho = " ".join(dicho.split())
            seg = time.time() - inicio
            nada = dicho.strip(" .«»").upper().startswith("NADA") or len(dicho.split()) > 30
            with self.candado:
                if turno == self.turno:
                    self.pide = None
                if turno == self.turno and not nada and seg < self.LIMITE:
                    self.dichos.append(dicho)
                    avisar(f"[juego] {dicho}")
                else:
                    print(f"consejo ({momento}, {seg:.1f} s) sin avisar: {dicho}", flush=True)
        except (Exception, SystemExit) as e:
            print(f"consejo fallido: {str(e)[:150]}", flush=True)
        finally:
            with self.candado:
                if self.en_curso and self.en_curso[0] == turno:
                    self.en_curso = None
            try:
                self._preparar()
            except (Exception, SystemExit) as e:
                print(f"consejo fallido: {str(e)[:150]}", flush=True)

    def cerrar(self):
        self.turno += 1
        with self.candado:
            self.cerrado = True
            abiertos = [self.listo, self.en_curso and self.en_curso[1]]
            self.listo = self.en_curso = None
        for o in abiertos:
            if o:
                o.cerrar()


# --- Archivos ---------------------------------------------------------------

def _escribir(destino, datos):
    temporal = destino.with_suffix(destino.suffix + ".tmp")
    temporal.write_bytes(datos)
    for _ in range(20):  # en Windows falla si alguien lo está leyendo
        try:
            os.replace(temporal, destino)
            return
        except PermissionError:
            time.sleep(0.02)


def avisar(linea):
    with AVISOS.open("a", encoding="utf-8") as f:
        f.write(" ".join(linea.split()) + "\n")
    print(f"{datetime.now():%H:%M:%S} {linea}", flush=True)


def _leer(archivo):
    return archivo.read_text(encoding="utf-8").strip() if archivo.exists() else ""


def _plan():
    return _leer(PLAN)


def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def vigilando():
    """Hay vigilancia si existe el mutex: Windows lo libera aunque el proceso muera."""
    k = ctypes.windll.kernel32
    k.OpenMutexW.restype = ctypes.c_void_p
    m = k.OpenMutexW(0x00100000, False, "midway-coach-vigilar")
    if m:
        k.CloseHandle(ctypes.c_void_p(m))
    return bool(m)


# --- Bucle ------------------------------------------------------------------

def de_dota():
    try:
        imagen = captura.capturar_dota()
    except SystemExit:
        return None
    return None if imagen.convert("L").getextrema()[1] < 8 else imagen


def vigilar(heroe, cada, tomar=de_dota, pausa=0.4, consejos=True):
    detector, analista = Detector(), Analista(heroe)
    consejero = Consejero(heroe) if consejos else None
    regreso, inventario = Regreso(), Inventario(heroe)
    actual, ultima_vez = (None, []), time.time()
    analista.guardar(heroe=heroe)
    avisar("[inicio] Vigilando" + (f" a {heroe}" if heroe else ""))
    try:
        while not PARAR.exists():
            t = time.time()
            imagen = tomar()
            if imagen is None:
                if t - ultima_vez > ESPERA_DOTA:
                    avisar("[fin] Dota 2 no está visible desde hace 2 minutos")
                    return
            else:
                ultima_vez = t
                lectura = detector.leer(imagen)
                if not misma(lectura, actual):
                    if lectura[0] and consejero:
                        consejero.tarjeta()
                    # Puede estar a medio abrir: esperar a que dos fotos seguidas coincidan.
                    for _ in range(3):
                        time.sleep(pausa)
                        otra = tomar()
                        if otra is None:
                            break
                        previa, imagen, lectura = lectura, otra, detector.leer(otra)
                        if misma(previa, lectura):
                            break
                    if not misma(lectura, actual):
                        actual = lectura
                        if lectura[0]:
                            _guardar_tarjeta(imagen, lectura[0])
                            analista.nueva(lectura, imagen)
                            inventario.tarjeta(lectura[0], imagen)
                        else:
                            analista.sin_tarjeta()
                b = io.BytesIO()
                imagen.save(b, "JPEG", quality=92)
                _escribir(ULTIMA, b.getvalue())
                with analista.candado:
                    analista.guardar()
                if regreso.mirar(imagen, lectura[0]):
                    inventario.leer(imagen, analista.historia)
                    avisar("[combate] Busca la guía con lo que tiene ahora")
                if consejero and not lectura[0]:  # al final: la tarjeta ya se atendió
                    try:
                        consejero.mirar(imagen, t)
                        analista.caidas = consejero.caidas
                    except Exception as e:
                        print(f"consejos apagados: {type(e).__name__}: {e}", flush=True)
                        consejero.cerrar()
                        consejero = None
            time.sleep(max(0, cada - (time.time() - t)))
        avisar("[fin] Vigilancia terminada")
    except Exception as e:
        avisar(f"[fin] La vigilancia falló: {type(e).__name__}: {str(e)[:150]}")
        raise
    finally:
        inventario.cerrar()
        for o in (analista.listo, analista.en_curso, analista.protegido and analista.protegido[1]):
            if o:
                o.cerrar()
        if consejero:
            consejero.cerrar()


def _guardar_tarjeta(imagen, tipo):
    imagen.save(TARJETAS / f"{datetime.now():%Y%m%d_%H%M%S}_{tipo}.jpg", quality=92)
    for vieja in sorted(TARJETAS.glob("*.jpg"))[:-MAX_TARJETAS]:
        vieja.unlink()


def preparar(seguir=False):
    """Partida nueva: limpia solo lo que este programa escribe en partida/."""
    TARJETAS.mkdir(parents=True, exist_ok=True)
    for f in (PARAR, ESTADO, AVISOS, LEIDO, *([] if seguir else [PLAN, INVENTARIO])):
        f.unlink(missing_ok=True)
    AVISOS.touch()
    (PARTIDA / "instrucciones.txt").write_text(instrucciones(), encoding="utf-8")
    (PARTIDA / "consejero.txt").write_text(
        (RAIZ / "consejero.md").read_text(encoding="utf-8"), encoding="utf-8")
    (PARTIDA / "inventario.txt").write_text(
        (RAIZ / "inventario.md").read_text(encoding="utf-8"), encoding="utf-8")


# --- Órdenes ----------------------------------------------------------------

def _por_prioridad(lineas, con_tarjeta):
    """La selección manda: con una tarjeta abierta, o decidida después, no salen consejos."""
    salen = []
    for linea in reversed(lineas):
        if linea.startswith(("[juego]", "[combate]")):
            if con_tarjeta:
                continue
        elif not linea.startswith("[inicio]"):
            con_tarjeta = True
        else:
            continue
        salen.append(linea)
    return salen[::-1]


def seguir_avisos():
    """Imprime los avisos no leídos y sigue. Recuerda por dónde iba si se vuelve a lanzar."""
    limite = time.time() + 15
    while not vigilando():
        if time.time() > limite:
            sys.exit("No hay vigilancia en marcha.")
        time.sleep(0.2)
    while True:
        viva = vigilando()
        try:
            leido = int(LEIDO.read_text())
        except (OSError, ValueError):
            leido = 0
        datos = AVISOS.read_bytes() if AVISOS.exists() else b""
        nuevo = datos[leido:datos.rfind(b"\n") + 1]
        if nuevo:
            con_tarjeta = bool((leer_estado() or {}).get("tarjeta"))
            for linea in _por_prioridad(nuevo.decode("utf-8").splitlines(), con_tarjeta):
                print(linea, flush=True)
            LEIDO.write_text(str(leido + len(nuevo)))
        elif not viva:
            return
        time.sleep(0.2)


def ahora():
    limite = time.time() + 15
    while True:
        e = leer_estado()
        if not e or not vigilando():
            sys.exit("No hay vigilancia en marcha.")
        if not e.get("analizando") or time.time() > limite:
            break
        time.sleep(0.2)
    print(f"Ventana: {e.get('tarjeta') or 'ninguna'} (foto de hace {time.time() - e['hora']:.0f} s)")
    if e.get("analizando"):
        print("Opus sigue analizando.")
    elif e.get("decision"):
        print(e["decision"])
    elif e.get("error"):
        print("Error:", e["error"])
    print("Foto:", ULTIMA)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Vigila Dota 2 y analiza cada tarjeta con Opus.")
    p.add_argument("--heroe", default="")
    p.add_argument("--cada", type=float, default=1, help="segundos entre fotos")
    p.add_argument("--seguir", action="store_true", help="misma partida: conserva el plan")
    p.add_argument("--sin-consejos", action="store_true", help="solo tarjetas, sin consejos de juego")
    p.add_argument("--avisos", action="store_true")
    p.add_argument("--ahora", action="store_true")
    p.add_argument("--parar", action="store_true")
    a = p.parse_args()

    if a.avisos:
        return seguir_avisos()
    if a.ahora:
        return ahora()
    if a.parar:
        if not vigilando():
            sys.exit("No hay vigilancia en marcha.")
        PARAR.touch()
        return print("Se detiene en unos segundos.")

    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    ctypes.windll.kernel32.CreateMutexW(None, False, "midway-coach-vigilar")
    if ctypes.windll.kernel32.GetLastError() == 183:
        sys.exit("Ya hay una vigilancia en marcha.")
    preparar(a.seguir)
    vigilar(a.heroe, a.cada, consejos=not a.sin_consejos)


if __name__ == "__main__":
    main()
