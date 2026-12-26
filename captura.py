"""Captura Dota 2 o una pantalla y guarda el PNG en capturas/.

Uso:
    python captura.py              la ventana de Dota 2, aunque otra la tape
    python captura.py -p 1         todo lo que se ve en la pantalla 1
    python captura.py --listar     muestra las pantallas y no captura

El número es el de Windows (\\\\.\\DISPLAY1 = 1), sea o no la principal.
Imprime la ruta del PNG en la última línea.
"""

import argparse
import ctypes
import struct
import sys
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageGrab

CARPETA = Path(__file__).resolve().parent / "capturas"
MAX_CAPTURAS = 30

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowDC.restype = wintypes.HDC
user32.GetWindowDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.GetDIBits.argtypes = [
    wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
    ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
]


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFOEXW)]


def _info(handle):
    info = MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(info)
    user32.GetMonitorInfoW(handle, ctypes.byref(info))
    r = info.rcMonitor
    return {
        "numero": int("".join(c for c in info.szDevice if c.isdigit())),
        "caja": (r.left, r.top, r.right, r.bottom),
        "principal": bool(info.dwFlags & 1),
    }


def pantallas():
    encontradas = []
    tipo = ctypes.WINFUNCTYPE(
        wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
        ctypes.POINTER(wintypes.RECT), wintypes.LPARAM,
    )

    def agregar(handle, _hdc, _rect, _dato):
        encontradas.append(_info(handle))
        return True

    user32.EnumDisplayMonitors(None, None, tipo(agregar), 0)
    return sorted(encontradas, key=lambda p: p["numero"])


def capturar_dota():
    ventana = user32.FindWindowW(None, "Dota 2")
    if not ventana:
        sys.exit("No encuentro la ventana de Dota 2: abre el juego y repite.")
    if user32.IsIconic(ventana):
        sys.exit("Dota 2 está minimizado: restáuralo y repite.")

    r = wintypes.RECT()
    user32.GetWindowRect(ventana, ctypes.byref(r))
    ancho, alto = r.right - r.left, r.bottom - r.top

    dc = user32.GetWindowDC(ventana)
    memoria = gdi32.CreateCompatibleDC(dc)
    mapa = gdi32.CreateCompatibleBitmap(dc, ancho, alto)
    anterior = gdi32.SelectObject(memoria, mapa)
    try:
        # 2 = PW_RENDERFULLCONTENT: pide a la ventana su imagen, incluso tapada.
        if not user32.PrintWindow(ventana, memoria, 2):
            sys.exit("Windows no pudo capturar la ventana de Dota 2.")
        cabecera = ctypes.create_string_buffer(
            struct.pack("<IiiHHIIiiII", 40, ancho, -alto, 1, 32, 0, 0, 0, 0, 0, 0)
        )
        datos = ctypes.create_string_buffer(ancho * alto * 4)
        gdi32.GetDIBits(memoria, mapa, 0, alto, datos, cabecera, 0)
    finally:
        gdi32.SelectObject(memoria, anterior)
        gdi32.DeleteObject(mapa)
        gdi32.DeleteDC(memoria)
        user32.ReleaseDC(ventana, dc)
    return Image.frombuffer("RGB", (ancho, alto), datos, "raw", "BGRX", 0, 1)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Captura Dota 2 o una pantalla.")
    parser.add_argument("-p", "--pantalla", type=int, help="captura esta pantalla en vez de Dota 2")
    parser.add_argument("--listar", action="store_true")
    args = parser.parse_args()

    # Sin esto, con escalado de Windows la captura sale recortada.
    ctypes.windll.shcore.SetProcessDpiAwareness(2)

    todas = pantallas()
    if args.listar:
        for p in todas:
            print(p["numero"], p["caja"], "principal" if p["principal"] else "")
        return

    if args.pantalla is None:
        imagen, origen = capturar_dota(), "Ventana de Dota 2"
    else:
        elegida = next((p for p in todas if p["numero"] == args.pantalla), None)
        if elegida is None:
            sys.exit(f"No existe la pantalla {args.pantalla}. Usa --listar.")
        imagen = ImageGrab.grab(bbox=elegida["caja"], all_screens=True)
        origen = f"Pantalla {args.pantalla}"

    if imagen.convert("L").getextrema()[1] < 8:
        sys.exit("La captura salió negra: pon Dota 2 en 'Ventana sin bordes'.")

    CARPETA.mkdir(exist_ok=True)
    destino = CARPETA / f"captura_{datetime.now():%Y%m%d_%H%M%S}.png"
    imagen.save(destino)

    for vieja in sorted(CARPETA.glob("captura_*.png"))[:-MAX_CAPTURAS]:
        vieja.unlink()

    print(f"{origen} ({imagen.width}x{imagen.height})")
    print(destino)


if __name__ == "__main__":
    main()
