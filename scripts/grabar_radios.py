"""Graba a la vez varias radios de un departamento, tomadas del catálogo radios.csv.

Uso (desde la carpeta del repositorio):
    .venv/bin/python scripts/grabar_radios.py --departamento Ica --maximo 3 --minutos 3

Elige hasta --maximo radios del departamento que respondieron en la prueba
(columna respondio_30nov = si), una por provincia antes de repetir provincia.
Graba todas al mismo tiempo durante --minutos y guarda cada audio en audio/
(fuera de Git: una grabación de radio es material de terceros). No necesita ffmpeg:
guarda tal cual los bytes que manda la radio (mp3 o aac).

Al final escribe audio/grabaciones.csv con cuáles grabaron y cuáles no.
"""

import argparse
import csv
import re
import threading
import time
import unicodedata
import urllib.request
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CATALOGO = RAIZ / "insumos-clase2" / "radios.csv"
AUDIO = RAIZ / "audio"
EXTENSIONES = {"audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/aac": "aac", "audio/aacp": "aac",
               "audio/x-aac": "aac", "audio/ogg": "ogg", "application/ogg": "ogg"}


def sin_tildes(s):
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def nombre_archivo(s):
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes(s)).strip("-")


def elegir(departamento, maximo):
    with open(CATALOGO, encoding="utf-8") as f:
        radios = [r for r in csv.DictReader(f)
                  if sin_tildes(r["departamento"]) == sin_tildes(departamento) and r["respondio_30nov"] == "si"]
    elegidas, provincias = [], set()
    for r in radios:  # primero una por provincia
        if len(elegidas) < maximo and r["provincia"] not in provincias:
            elegidas.append(r)
            provincias.add(r["provincia"])
    for r in radios:  # si faltan, se completa con las demás
        if len(elegidas) < maximo and r not in elegidas:
            elegidas.append(r)
    return elegidas


def grabar(radio, segundos, marca, resultado):
    inicio = time.time()
    res = {"medio": radio["medio"], "provincia": radio["provincia"], "stream": radio["stream"],
           "archivo": "", "bytes": 0, "segundos_grabados": 0, "grabo": "no", "error": ""}
    try:
        pedido = urllib.request.Request(radio["stream"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(pedido, timeout=20) as r:
            tipo = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if tipo.startswith("text/") or "mpegurl" in tipo:
                raise RuntimeError(f"la dirección no entrega audio directo (Content-Type: {tipo})")
            ext = EXTENSIONES.get(tipo, "mp3")
            archivo = AUDIO / f"{marca}_{nombre_archivo(radio['medio'])}.{ext}"
            res["archivo"] = archivo.name
            with open(archivo, "wb") as f:
                while time.time() - inicio < segundos:
                    bloque = r.read(16384)
                    if not bloque:
                        raise RuntimeError("la radio cortó la transmisión")
                    f.write(bloque)
                    res["bytes"] += len(bloque)
    except Exception as e:  # una radio que falla no detiene a las demás
        res["error"] = str(e)[:200]
    res["segundos_grabados"] = round(time.time() - inicio)
    if res["bytes"] > 100_000 and not res["error"]:
        res["grabo"] = "si"
    elif res["bytes"] > 100_000:
        res["grabo"] = "parcial"
    resultado.append(res)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--departamento", required=True)
    p.add_argument("--maximo", type=int, default=8)
    p.add_argument("--minutos", type=float, default=5)
    p.add_argument("--radios", help="nombres exactos de las radios, separados por comas (opcional)")
    args = p.parse_args()

    radios = elegir(args.departamento, args.maximo if not args.radios else 10_000)
    if args.radios:  # radios pedidas por nombre, dentro de las del departamento que respondieron
        pedidas = {sin_tildes(x) for x in args.radios.split(",")}
        radios = [r for r in radios if sin_tildes(r["medio"]) in pedidas][:args.maximo]
    if not radios:
        raise SystemExit(f"No hay radios de {args.departamento} que respondieran en el catálogo")
    AUDIO.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d-%H%M")
    segundos = args.minutos * 60

    print(f"Grabando {args.minutos:g} min de {len(radios)} radio(s) de {args.departamento} a la vez:")
    for r in radios:
        print(f"  - {r['medio']} ({r['provincia']})")
    resultado = []
    hilos = [threading.Thread(target=grabar, args=(r, segundos, marca, resultado)) for r in radios]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()

    ruta = AUDIO / "grabaciones.csv"
    nuevo = not ruta.exists()
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fecha", "medio", "provincia", "stream", "archivo", "bytes",
                                          "segundos_grabados", "grabo", "error"])
        if nuevo:
            w.writeheader()
        for r in resultado:
            w.writerow({"fecha": marca, **r})

    print("\nResultado:")
    for r in sorted(resultado, key=lambda r: r["medio"]):
        mb = r["bytes"] / 1_048_576
        detalle = f"{r['archivo']}, {mb:.1f} MB" if r["bytes"] else r["error"]
        print(f"  [{r['grabo']:>7}] {r['medio']}: {detalle}" + (f" ({r['error']})" if r["bytes"] and r["error"] else ""))


if __name__ == "__main__":
    main()
