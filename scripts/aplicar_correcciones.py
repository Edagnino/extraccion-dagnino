"""Aplica a los CSV de datos/ las correcciones revisadas a mano en datos/correcciones.csv.

Uso (desde la carpeta del repositorio), después de scripts/armar_cuadros.py:
    .venv/bin/python scripts/aplicar_correcciones.py

Cada fila de correcciones.csv dice qué celda cambiar, qué leyó el OCR, cuál es el valor
correcto según el escaneado y por qué. "-" significa ningún caso y queda como celda vacía.
La celda corregida sale de "celdas_dudosas" y la fila anota el cambio en "correccion".
Solo se corrigen errores del OCR: los errores del documento original se dejan como están.
"""

import csv
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"


def main():
    with open(DATOS / "correcciones.csv", encoding="utf-8") as f:
        correcciones = list(csv.DictReader(f))
    por_csv = defaultdict(list)
    for c in correcciones:
        por_csv[c["csv"]].append(c)

    faltan = []
    for nombre, cs in por_csv.items():
        ruta = DATOS / f"{nombre}.csv"
        with open(ruta, encoding="utf-8") as f:
            lector = csv.DictReader(f)
            columnas = lector.fieldnames
            filas = list(lector)
        if "correccion" not in columnas:
            columnas = columnas + ["correccion"]
        for c in cs:
            objetivo = [r for r in filas if r["mes"] == c["mes"] and r[c["columna_clave"]] == c["valor_clave"]]
            if len(objetivo) != 1:
                faltan.append(f"{nombre} {c['mes']} {c['valor_clave']}: {len(objetivo)} filas coinciden")
                continue
            r = objetivo[0]
            r[c["columna"]] = "" if c["correcto"] == "-" else c["correcto"]
            dudosas = [d for d in r["celdas_dudosas"].split("; ") if d and not d.startswith(c["columna"] + "=")]
            r["celdas_dudosas"] = "; ".join(dudosas)
            nota = f"{c['columna']}: OCR leyó '{c['leido']}', escaneado dice '{c['correcto']}'"
            r["correccion"] = "; ".join(x for x in [r.get("correccion", ""), nota] if x)
        with open(ruta, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=columnas)
            w.writeheader()
            w.writerows(filas)

    print(f"{len(correcciones) - len(faltan)} de {len(correcciones)} correcciones aplicadas")
    if faltan:
        print("No se encontró la celda para:")
        for x in faltan:
            print("  " + x)
        sys.exit(1)


if __name__ == "__main__":
    main()
