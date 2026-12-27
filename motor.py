"""Con qué escala cada souvenir y aumento de un héroe, leído en vivo de los textos del juego.

    python motor.py gyrocopter                    souvenirs propios y aumentos de sus habilidades
    python motor.py gyrocopter --souvenir gatling  además, los souvenirs con ese texto en el nombre
    python motor.py --souvenir ""                  todos los souvenirs, resumidos

Son datos del cliente de Dota 2 publicados por SteamTracking, en inglés. No se guarda nada.
"""

import argparse
import re
import sys
import urllib.request

BASE = "https://raw.githubusercontent.com/SteamTracking/GameTracking-Dota2/master/game/dota_addons/dark_carnival/"
# El nombre interno que no coincide con el que se ve en el juego.
INTERNO = {"timbersaw": "shredder", "windranger": "windrunner", "wraith_king": "skeleton_king",
           "lifestealer": "life_stealer", "clockwerk": "rattletrap", "necrophos": "necrolyte",
           "natures_prophet": "furion", "queen_of_pain": "queenofpain", "doom": "doom_bringer",
           "outworld_destroyer": "obsidian_destroyer", "vengeful_spirit": "vengefulspirit",
           "shadow_fiend": "nevermore", "zeus": "zuus", "io": "wisp", "magnus": "magnataur"}
RELIQUIA = "item_dark_carnival_relic_"
AUMENTO = "item_dark_carnival_affix_"


def bajar(ruta):
    with urllib.request.urlopen(BASE + ruta, timeout=20) as r:
        datos = r.read()
    return datos.decode("utf-16" if datos[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")


def bloques(texto):
    """{nombre: (comentario que lo presenta, contenido)} de las entradas de primer nivel."""
    salen = {}
    for m in re.finditer(r'^\t"(\w+)"\s*\n\t\{(.*?)^\t\}', texto, re.S | re.M):
        notas = re.findall(r"// DC \w+ - (.+)", texto[max(0, m.start() - 400):m.start()])
        salen[m[1]] = (notas[-1].strip() if notas else m[1], m[2])
    return salen


def valores(contenido):
    i = contenido.find('"AbilityValues"')
    if i < 0:
        return {}
    contenido = re.sub(r'"(\w+)"\s*\{\s*"value"[ \t]+"([^"]*)"', r'"\1" "\2"', contenido[i:])
    pares = re.findall(r'"(\w+)"[ \t]+"([^"\n]*)"', contenido)
    return {k: v for k, v in pares if k != "var_type" and re.search(r"\d", v)}


def textos():
    dicho = {}
    for k, v in re.findall(r'"DOTA_Tooltip_ability_(\w+)"\s+"((?:[^"\\]|\\.)*)"', bajar("resource/addon_english.txt"), re.I):
        dicho[k.lower()] = re.sub(r"<[^>]+>", "", v).replace("\\n", " ")
    return dicho


def nombra(nombre, texto):
    """El héroe o la habilidad, no una palabra suelta de otro nombre («Whirling Axe» no es Axe)."""
    for m in re.finditer(rf"\b{nombre}\b", texto, re.I):
        previa = re.search(r"(\S+) $", texto[:m.start()])
        if not previa or not previa[1][0].isupper() or previa[1].lower() in ("while", "when", "gives", "grants", "casting", "the", "each"):
            return True
    return False


def pistas(texto):
    """Lo que el texto nombra. Es una ayuda para leer, no una conclusión."""
    temas = {"daño de ataque": r"attack damage", "ataques": r"\battacks?\b", "inteligencia": r"intelligence",
             "fuerza": r"strength", "agilidad": r"agility", "vida": r"max(imum)? health", "maná": r"\bmana\b",
             "armadura": r"armor", "lanzar hechizos": r"\bcast|spell|abilit", "curación": r"heal|lifesteal"}
    return [n for n, p in temas.items() if re.search(p, texto, re.I)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Con qué escalan los souvenirs y aumentos de un héroe.")
    p.add_argument("heroe", nargs="?", default="")
    p.add_argument("--souvenir", help="parte del nombre en inglés")
    a = p.parse_args()
    if not a.heroe and a.souvenir is None:
        p.error("indica un héroe o --souvenir")

    reliquias, dicho = bloques(bajar("scripts/npc/npc_items_relics.txt")), textos()
    propios = bloques(bajar("scripts/npc/npc_items_souvenir_affixes.txt"))
    heroe = re.sub(r"[^a-z]+", "_", a.heroe.lower().replace("'", "")).strip("_")
    interno = INTERNO.get(heroe, heroe)

    aumentos, habilidades = [], set()
    if heroe:
        for nombre, (nota, c) in bloques(bajar("scripts/npc/npc_items_affixes.txt")).items():
            if nombre.startswith(f"{AUMENTO}{interno}_"):
                aumentos.append((nota, valores(c)))
                habilidades.add(nota.split(" - ")[0])
        if not aumentos:
            sys.exit(f"No hay aumentos de «{heroe}». Prueba con su nombre interno de Dota 2.")

    nombres = [heroe.replace("_", " ") + r"('s)?", *map(re.escape, habilidades)] if heroe else []
    print("SOUVENIRS")
    hay = False
    for nombre, (_, c) in reliquias.items():
        if not nombre.startswith(RELIQUIA):
            continue
        titulo, texto = dicho.get(nombre, nombre), dicho.get(nombre + "_description", "")
        suyo = any(nombra(n, texto) for n in nombres)
        pedido = a.souvenir is not None and a.souvenir.lower() in titulo.lower()
        if not texto or not (suyo or pedido):
            continue
        hay = True
        datos = valores(c)
        texto = re.sub(r"%(\w+)%", lambda m: datos.get(m[1], m[0]), texto).replace("%%", "%")
        tipo = re.search(r'"DAMAGE_TYPE_(\w+)"', c)
        print(f"\n- {titulo}{' (del héroe)' if suyo else ''}: {texto}")
        if a.souvenir == "" and not suyo:
            continue
        print(f"  Tipo de daño: {tipo[1].lower() if tipo else 'no consta'}. Nombra: {', '.join(pistas(texto)) or 'nada claro'}.")
        for clave, (_, contenido) in propios.items():
            if clave.startswith(AUMENTO + "relic_" + nombre.removeprefix(RELIQUIA) + "_"):
                print("  Aumento:", ", ".join(f"{k} {v}" for k, v in valores(contenido).items()))
    if not hay:
        print("Ninguno coincide.")
    if aumentos:
        print("\nAUMENTOS DE SUS HABILIDADES (común, poco común, raro, legendario)")
        for nota, v in aumentos:
            print(f"- {nota}: " + ", ".join(f"{k} {x}" for k, x in v.items()))


if __name__ == "__main__":
    main()
