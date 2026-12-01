"""Revisa los CSV de datos/ y lista lo que no cuadra. No corrige nada.

Uso (desde la carpeta del repositorio):
    .venv/bin/python scripts/verificar_cuadros.py

Controles, mes por mes:
  1. Sumas: las filas suman el TOTAL del cuadro, columna por columna; y dentro de cada
     fila, las partes suman su total (activo + latente, autoridades, civiles + PNP/FFAA).
  2. Categorías: cada categoría que aparece en algún mes debe estar en todos.
  3. Nombres: una misma categoría debe escribirse igual en todos los meses.
  4. Series por mes: un mismo mes debe tener el mismo valor en todos los reportes que lo traen.
  5. Entre cuadros: el TOTAL de conflictos coincide entre cuadros del mismo reporte.
  6. Celdas dudosas que dejó el OCR (confianza baja o texto que no es número).

Escribe la lista en datos/verificacion.csv (mes, pdf, página, cuadro, control, detalle).
En un cuadro de la Defensoría, "-" significa ningún caso: una celda vacía cuenta como 0.
"""

import csv
import difflib
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"

# CSV de categorías: (columna con el nombre, columnas que se suman, [(total, [partes]), ...])
CATEGORIAS = {
    "conflictos_por_region": ("region", ["total", "activo", "latente"], [("total", ["activo", "latente"])]),
    "conflictos_por_autoridad_y_tipo": ("tipo", ["total", "gobierno_nacional", "gobierno_regional",
                                                  "gobierno_local", "poder_judicial", "org_const_autonomo",
                                                  "poder_legislativo"],
                                        [("total", ["gobierno_nacional", "gobierno_regional", "gobierno_local",
                                                    "poder_judicial", "org_const_autonomo", "poder_legislativo"])]),
    "conflictos_por_tipo": ("tipo", ["casos"], []),
    "socioambientales_por_actividad": ("actividad", ["casos"], []),
    "muertos_heridos_por_caso": ("caso", ["muertos_total", "muertos_civiles", "muertos_pnp_ffaa",
                                          "heridos_total", "heridos_civiles", "heridos_pnp_ffaa"],
                                 [("muertos_total", ["muertos_civiles", "muertos_pnp_ffaa"]),
                                  ("heridos_total", ["heridos_civiles", "heridos_pnp_ffaa"])]),
}
SERIES = {"conflictos_nuevos_por_mes": "casos", "heridos_por_mes": "heridos", "muertos_por_mes": "muertos"}

problemas = []


def anotar(fila, csv_nombre, control, detalle):
    problemas.append({"mes": fila["mes"], "pdf": fila["pdf"], "pagina": fila["pagina"],
                      "cuadro": f"{csv_nombre} (N° {fila['cuadro_n']})", "control": control, "detalle": detalle})


def num(x):
    x = (x or "").strip()
    if x == "":
        return 0
    return float(x) if "." in x else int(x)


def clave_nombre(s):
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9]", "", s)


def leer(nombre):
    with open(DATOS / f"{nombre}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def revisar_categorias(nombre, etiqueta, columnas, partes):
    filas = leer(nombre)
    por_mes = defaultdict(list)
    for f in filas:
        por_mes[f["mes"]].append(f)
    meses = sorted(por_mes)

    for mes, fs in por_mes.items():
        totales = [f for f in fs if f[etiqueta].strip().upper() == "TOTAL"]
        resto = [f for f in fs if f[etiqueta].strip().upper() != "TOTAL"]
        # 1a. columnas: la suma de las filas debe ser el TOTAL
        if len(totales) != 1:
            anotar(fs[0], nombre, "sumas", f"hay {len(totales)} filas TOTAL en el cuadro")
        else:
            t = totales[0]
            for c in columnas:
                suma = sum(num(f[c]) for f in resto)
                if suma != num(t[c]):
                    anotar(t, nombre, "sumas",
                           f"columna {c}: las filas suman {suma}, pero el TOTAL dice {t[c] or '-'}")
        # 1b. dentro de cada fila: las partes deben sumar su total
        for f in fs:
            for total, ps in partes:
                suma = sum(num(f[p]) for p in ps)
                if suma != num(f[total]):
                    anotar(f, nombre, "sumas",
                           f"fila '{f[etiqueta]}': {' + '.join(ps)} = {suma}, pero {total} dice {f[total] or '-'}")
        # 6. celdas dudosas del OCR
        for f in fs:
            if f["celdas_dudosas"]:
                anotar(f, nombre, "celda dudosa (OCR)", f"fila '{f[etiqueta]}': {f['celdas_dudosas']}")

    if nombre == "muertos_heridos_por_caso":
        return  # los casos cambian de un mes a otro: no hay lista fija de categorías

    # 3. nombres escritos distinto: misma clave al quitar tildes, espacios y signos, o casi iguales
    escrituras = defaultdict(lambda: defaultdict(list))  # clave -> escritura -> [filas]
    for f in filas:
        escrituras[clave_nombre(f[etiqueta])][f[etiqueta]].append(f)
    claves = sorted(escrituras)
    grupo = {k: k for k in claves}
    for i, a in enumerate(claves):
        for b in claves[i + 1:]:
            if difflib.SequenceMatcher(None, a, b).ratio() >= 0.9:
                grupo[b] = grupo[a]
    unidos = defaultdict(dict)
    for k in claves:
        unidos[grupo[k]].update(escrituras[k])
    for _, formas in unidos.items():
        if len(formas) > 1:
            mayoritaria = max(formas, key=lambda w: len(formas[w]))
            for w, fs in formas.items():
                if w == mayoritaria:
                    continue
                for f in fs:
                    anotar(f, nombre, "nombres",
                           f"se escribe '{w}' y en {len(formas[mayoritaria])} meses '{mayoritaria}'")

    # 2. categorías que faltan en algún mes (se comparan ya unidas las escrituras)
    presentes = defaultdict(set)
    for f in filas:
        presentes[grupo[clave_nombre(f[etiqueta])]].add(f["mes"])
    nombre_visible = {g: max(formas, key=lambda w: len(formas[w])) for g, formas in unidos.items()}
    for g, ms in presentes.items():
        for mes in meses:
            if mes not in ms:
                ref = por_mes[mes][0]
                anotar(ref, nombre, "categorías",
                       f"falta '{nombre_visible[g]}' (aparece en {len(ms)} de {len(meses)} meses)")


def revisar_series(nombre, col):
    filas = leer(nombre)
    por_mes_serie = defaultdict(list)
    for f in filas:
        por_mes_serie[f["mes_serie"]].append(f)
        if f["celdas_dudosas"]:
            anotar(f, nombre, "celda dudosa (OCR)", f"{f['mes_serie']}: {f['celdas_dudosas']}")
    # 4. el mismo mes debe valer lo mismo en todos los reportes
    for ms, fs in sorted(por_mes_serie.items()):
        valores = defaultdict(list)
        for f in fs:
            valores[num(f[col])].append(f)
        if len(valores) > 1:
            mayoritario = max(valores, key=lambda v: len(valores[v]))
            for v, gs in valores.items():
                if v == mayoritario:
                    continue
                for f in gs:
                    anotar(f, nombre, "series",
                           f"{ms}: este reporte dice {f[col] or '-'}, otros {len(valores[mayoritario])} reportes dicen {mayoritario or '-'}")


def revisar_entre_cuadros():
    # 5. el TOTAL de conflictos debe ser el mismo en región, tipo y autoridad
    totales = defaultdict(dict)
    for nombre, etiqueta, col in [("conflictos_por_region", "region", "total"),
                                  ("conflictos_por_tipo", "tipo", "casos"),
                                  ("conflictos_por_autoridad_y_tipo", "tipo", "total")]:
        for f in leer(nombre):
            if f[etiqueta].strip().upper() == "TOTAL":
                totales[f["mes"]][nombre] = (num(f[col]), f)
    for mes, d in sorted(totales.items()):
        if len({v for v, _ in d.values()}) > 1:
            for nombre, (v, f) in d.items():
                otros = ", ".join(f"{n}={w}" for n, (w, _) in d.items() if n != nombre)
                anotar(f, nombre, "entre cuadros", f"TOTAL = {v}; en el mismo reporte: {otros}")
    # el número de casos por tipo debe coincidir entre "según tipo" y "por autoridad"
    tipo = {(f["mes"], clave_nombre(f["tipo"])): f for f in leer("conflictos_por_tipo")}
    for f in leer("conflictos_por_autoridad_y_tipo"):
        g = tipo.get((f["mes"], clave_nombre(f["tipo"])))
        if g and num(g["casos"]) != num(f["total"]):
            anotar(f, "conflictos_por_autoridad_y_tipo", "entre cuadros",
                   f"'{f['tipo']}': total {f['total']}, pero el cuadro según tipo (pág. {g['pagina']}) dice {g['casos']}")


def main():
    for nombre, (etiqueta, columnas, partes) in CATEGORIAS.items():
        revisar_categorias(nombre, etiqueta, columnas, partes)
    for nombre, col in SERIES.items():
        revisar_series(nombre, col)
    revisar_entre_cuadros()

    problemas.sort(key=lambda p: (p["cuadro"].split(" ")[0], p["mes"], p["control"]))
    with open(DATOS / "verificacion.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["mes", "pdf", "pagina", "cuadro", "control", "detalle"])
        w.writeheader()
        w.writerows(problemas)

    print(f"{len(problemas)} cosas que no cuadran (lista en datos/verificacion.csv)\n")
    for p in problemas:
        print(f"[{p['control']}] {p['pdf']} pág. {p['pagina']} · {p['cuadro']}\n    {p['detalle']}")


if __name__ == "__main__":
    main()
