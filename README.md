# Midway Coach: Dota 2, Midway of Madness (Circo de la Locura)

Ayudante en vivo para **Midway of Madness**, el evento de Dota 2. Mira la pantalla del juego y:

- **Sigue las cajas de la Mezcla misteriosa (Mystery Shuffle)** y te dice dónde quedaron la vida, los tomos y las monedas de 500.
- **Te aconseja en la tienda y al elegir souvenirs**, con Claude y las guías de [midwaymadness.org](https://midwaymadness.org/).

**Puedes usarlo hablando**, desde una sesión de Claude con voz interactiva: dices «captura» o tu héroe y escuchas qué hacer, sin salir de la partida.

**No entra al juego:** trabaja solo con fotos de la pantalla. No modifica Dota 2 ni altera la jugabilidad.

*English: a live helper for the Dota 2 event Midway of Madness. It tracks the Mystery Shuffle boxes from screenshots and suggests shop and souvenir picks using Claude. It works by voice from an interactive Claude voice session, and only from pictures of the screen: it never touches the game. Docs and advice are in Spanish.*

![Predicción de las 24 cajas](imagenes/prediccion_video.jpg)

## Mezcla misteriosa

Primero el juego enseña qué hay en cada caja:

![Contenido de las cajas antes de mezclar](imagenes/revelacion_video.jpg)

Luego las tapa y las mezcla en siete rondas. El programa sigue cada intercambio y marca el resultado. El signo «?» indica una casilla dudosa.

| Prueba | Resultado | Cálculo |
|---|---|---|
| [Video de YouTube](https://youtu.be/sWcWkwmxAZw?t=1572), desde 26:12 | Coinciden las 23 cajas que se llegan a ver; la otra, por descarte | 1,4 s |
| Partida propia | Coinciden las 9 cajas que se abrieron | 1,5 s |

![Predicción en una partida propia](imagenes/prediccion_partida.jpg)

En una simulación en vivo, la foto marcada estuvo lista unos 3 segundos después de la última mezcla.

**Límites:** son solo dos grabaciones, y el ajuste de brillo se hizo con ese mismo video. En pantallas oscuras la confianza baja: en el video acertó la vida con un 30 %. La cámara debe quedarse quieta, con el tablero entero a la vista y sin héroes encima de las cajas mientras enseñan el contenido.

Para usarlo en una partida, antes del minijuego:

```
python rafaga.py
```

Para probarlo con fotos ya guardadas:

```
python seguir_cajas.py <carpeta> --salida resultado.png
```

Las fotos deben ser JPG de 1920x1080, unas 10 por segundo, y llamarse como su segundo: `012.07.jpg`.

## Tienda y souvenirs

Reconoce estas ventanas y se las pasa a Claude, que responde qué comprar o elegir.

![Tienda](imagenes/tienda.jpg)
![Elección de souvenir](imagenes/souvenirs.jpg)

## Instalación

Windows, Python 3 y Dota 2 en español. La detección se hizo con el juego a 2560x1440.

```
pip install -r requirements.txt
```

Los consejos de tienda necesitan además [Claude Code](https://claude.com/claude-code) con sesión iniciada, y consumen de tu cuenta.

## Uso del consejero

Puedes escribir o hablar. Con una sesión de Claude con voz interactiva juegas sin tocar el teclado para preguntar: lo que va entre comillas se lo dices en voz alta y te responde igual.

1. Abre una sesión de Claude Code en esta carpeta.
2. Con Dota 2 abierto (no minimizado), di "el héroe es Sniper" o "captura".
3. Desde ahí toma una foto por segundo y la decisión llega sola con cada tienda o cartas. En el descanso antes de cada sala, o al caer, puede darte un consejo corto de juego. Pregunta cuando quieras.
4. Para terminar, di "para la vigilancia". También termina sola 2 minutos después de cerrar Dota.

## Archivos

- `vigilar.py`: toma las fotos, detecta la ventana abierta y se la pasa a Opus. `--ahora` muestra la decisión vigente y `--parar` la detiene. Requiere Pillow, numpy y opencv, y el comando `claude`.
- `analista.md`: cómo debe decidir y responder Opus ante cada ventana.
- `consejero.md`: cómo da los consejos de juego. `vigilar.py --sin-consejos` los apaga.
- `plantillas/`: los recortes con los que se reconocen la tienda, el botón de cerrar y el descanso entre salas.
- `rafaga.py`: graba 10 fotos por segundo durante la Mezcla misteriosa. Va aparte de `vigilar.py` y lanza `seguir_cajas.py`.
- `seguir_cajas.py`: sigue las cajas y marca dónde quedó cada premio.
- `captura.py`: captura la ventana de Dota 2, aunque esté tapada. `-p 1` captura una pantalla completa y `--listar` muestra las disponibles. Requiere Pillow. Conserva las últimas 30 capturas.
- `motor.py`: dice con qué escala cada souvenir de un héroe y qué aumentos tiene, leído en vivo de los textos del juego que publica SteamTracking.
- `leer_stats.js`: souvenirs, aumentos y objetos de un héroe en midwaystats.com, para la dificultad de la partida.
- `inventario.md`: cómo lleva Opus la cuenta de tus objetos. Al salir de cada tienda compara el panel con lo que ya tenías y con lo que se vendía.
- `leer_guia.js`: lee la guía de un héroe en midwaymadness.org desde el navegador de la app.
- `leer_linea.js`: con los recuerdos del jugador, lee la ruta de objetos ajustada y compara otras rutas ganadoras para saber qué piezas guardar.
- `ver_video.js`: muestra cuadros del video destacado del héroe: inventario, recuerdos y posición en cada jefe.
- `leer_heroe.js`: valor de los aumentos del héroe y qué puede salir en su tienda.
- `leer_ranuras.js`: huecos de aumento de cada objeto.
- `leer_personajes.js`: qué elegir con cada personaje entre salas (Crumpy, Shifty, Doozy…), según la web.
- `buscar_guia.js`: busca las partidas publicadas más parecidas a la tuya, por recuerdos y objetos. Se usa en cada vuelta al combate.
- `leer_partida.js`: lee el informe de una de ellas (Fragmento, Cetro y mejoras).
- `.claude/skills/midway-coach/SKILL.md`: las instrucciones que sigue Claude.
- `capturas/` y `partida/` se crean al usarlo y no se suben al repositorio.
- `imagenes/`: las imágenes de esta página.

## Avisos

- Proyecto de un aficionado, sin relación con Valve ni con midwaymadness.org. Dota 2 y sus imágenes pertenecen a Valve.
- **No entra al juego.** Todo se basa en fotos de la pantalla, como si alguien mirara tu monitor y te aconsejara. No lee la memoria de Dota 2, no modifica sus archivos, no pulsa teclas ni mueve el ratón: cada decisión y cada clic son tuyos.
- Por eso el autor entiende que no infringe los términos de Dota 2. Es su interpretación, no una confirmación de Valve.
- Los nombres y el chat de los jugadores están tapados en las imágenes. Las del video pertenecen a su autor, enlazado arriba.
