"""Arma un CSV por cada cuadro de la Defensoría a partir del OCR de datos/ocr/.

Uso (desde la carpeta del repositorio):
    .venv/bin/python scripts/armar_cuadros.py

Lee datos/ocr/<pdf>/cajas.csv (cada trozo de texto con su posición) y:
  1. escribe datos/cuadros_inventario.csv: qué cuadros hay en cada PDF y en qué página;
  2. reconoce cada cuadro por su título (el número del cuadro cambia entre meses);
  3. ubica cada número en su columna según su posición horizontal en la página,
     no por su orden: así una celda vacía no corre los números de lugar;
  4. escribe un CSV por cuadro en datos/, con una columna "mes" (mes del reporte),
     y el PDF y la página de donde salió cada fila, para poder verificarla.

No corrige nada: si una celda no es un número, deja el valor vacío y copia el texto
leído en la columna "celdas_dudosas". La revisión se hace en el paso 5.
"""

import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
OCR = RAIZ / "datos" / "ocr"
DATOS = RAIZ / "datos"

CONF_MINIMA = 0.80  # debajo de esta confianza del OCR, la celda se marca como dudosa
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "set", "oct", "nov", "dic"]

# Cuadros que se reconocen por su título. "tipo": categorias = filas con nombre y números;
# serie = una fila de valores bajo los meses; casos = muertos y heridos por caso.
CUADROS = [
    ("conflictos_por_region", "POR ESTADO, SEGUN REGION", "categorias",
     ["region", "total", "porcentaje", "activo", "latente"]),
    ("conflictos_por_autoridad_y_tipo", "POR AUTORIDAD COMPETENTE", "categorias",
     ["tipo", "total", "porcentaje", "gobierno_nacional", "gobierno_regional", "gobierno_local",
      "poder_judicial", "org_const_autonomo", "poder_legislativo"]),
    ("conflictos_nuevos_por_mes", "NUEVOS REGISTRADOS", "serie", ["casos"]),
    ("conflictos_por_tipo", "CONFLICTOS SOCIALES, SEGUN TIPO", "categorias",
     ["tipo", "casos", "porcentaje"]),
    ("socioambientales_por_actividad", "SOCIOAMBIENTALES, SEGUN ACTIVIDAD", "categorias",
     ["actividad", "casos", "porcentaje"]),
    ("muertos_heridos_por_caso", "MUERTOS Y/O HERIDOS", "casos",
     ["caso", "muertos_total", "muertos_civiles", "muertos_pnp_ffaa",
      "heridos_total", "heridos_civiles", "heridos_pnp_ffaa"]),
    ("heridos_por_mes", "HERIDOS EN CONFLICTOS", "serie", ["heridos"]),
    ("muertos_por_mes", "MUERTOS EN CONFLICTOS", "serie", ["muertos"]),
]


def sin_tildes(s):
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").upper()


def identificar(titulo):
    t = sin_tildes(titulo)
    for clave, patron, tipo, columnas in CUADROS:
        if patron in t:
            return clave, tipo, columnas
    return None, None, None


def es_numero(t):
    return re.fullmatch(r"-?\d+(?:[.,]\d+)?%?", t.strip()) is not None


def a_numero(t):
    t = t.strip().replace(",", ".").rstrip("%")
    return float(t) if "." in t else int(t)


def centro(c):
    return (c["x1"] + c["x2"]) / 2


def leer_renglones(carpeta):
    """Devuelve la lista de renglones del PDF: cada uno con su página y sus cajas."""
    grupos = defaultdict(list)
    with open(carpeta / "cajas.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            c = {"texto": r["texto"].strip(), "conf": float(r["confianza"]),
                 "x1": int(r["x1"]), "y1": int(r["y1"]), "x2": int(r["x2"]), "y2": int(r["y2"])}
            grupos[(int(r["pagina"]), int(r["renglon"]))].append(c)
    return [{"pagina": p, "cajas": sorted(cs, key=lambda c: c["x1"]),
             "texto": " | ".join(c["texto"] for c in sorted(cs, key=lambda c: c["x1"]))}
            for (p, _), cs in sorted(grupos.items())]


def encontrar_cuadros(renglones):
    """Busca los pares 'Cuadro N° X' + título; devuelve índice del título y número."""
    hallados = []
    for i, r in enumerate(renglones):
        m = re.match(r"cuadro\s*n\.?\s*[°º]?\s*(\d+)", sin_tildes(r["texto"]), re.I)
        if m and i + 1 < len(renglones):
            hallados.append((i + 1, int(m.group(1))))
    return hallados


def asignar_columnas(cajas, centros):
    """Pone cada caja en la columna cuyo centro está más cerca."""
    celdas = [[] for _ in centros]
    for c in cajas:
        k = min(range(len(centros)), key=lambda j: abs(centro(c) - centros[j]))
        celdas[k].append(c)
    return [Celda(" ".join(c["texto"] for c in x), min((c["conf"] for c in x), default=1.0))
            for x in celdas]


class Celda(str):
    """Texto de una celda que además recuerda la confianza más baja del OCR."""

    def __new__(cls, texto, conf):
        obj = super().__new__(cls, texto)
        obj.conf = conf
        return obj


def cuerpo(renglones, i_titulo):
    """Renglones del cuadro: desde el título hasta 'Fuente', en la misma página."""
    pag = renglones[i_titulo]["pagina"]
    salida = []
    for r in renglones[i_titulo + 1:]:
        if r["pagina"] != pag or sin_tildes(r["texto"]).startswith("FUENTE"):
            break
        salida.append(r)
    return salida


def valores_numericos(celdas, nombres):
    fila, dudosas = {}, []
    for nombre, t in zip(nombres, celdas):
        conf = getattr(t, "conf", 1.0)
        if t.strip() in ("", "-", "–", "—"):  # en los cuadros, "-" significa ningún caso
            fila[nombre] = ""
        elif es_numero(t):
            fila[nombre] = a_numero(t)
            if conf < CONF_MINIMA:
                dudosas.append(f"{nombre}='{t}' (confianza {conf:.2f})")
        else:
            fila[nombre] = ""
            dudosas.append(f"{nombre}='{t}' (no es número)")
    return fila, dudosas


# Palabras del encabezado que identifican cada columna (sin tildes, en minúsculas).
# Se nombra cada columna por su texto y no por su lugar, porque el orden cambia entre meses.
PALABRAS = [
    ("activo", "activo"), ("latente", "latente"),
    ("nacional", "gobierno_nacional"), ("regional", "gobierno_regional"), ("local", "gobierno_local"),
    ("judicial", "poder_judicial"), ("legislativo", "poder_legislativo"),
    ("const", "org_const_autonomo"), ("autonomo", "org_const_autonomo"),
    ("civiles", "civiles"), ("pnp", "pnp_ffaa"), ("ffaa", "pnp_ffaa"),
    ("conteo", "casos"), ("casos", "casos"), ("total", "total"),
    ("%", "porcentaje"), ("/", "porcentaje"),
]


def columnas_del_encabezado(filas_encabezado, ignorar=()):
    """Junta las cajas de todas las líneas del encabezado en columnas según su posición.

    Las cajas que se superponen horizontalmente (p. ej. "Gobierno" encima de "nacional")
    forman una sola columna. Devuelve [(centro, texto_de_la_columna), ...] de izquierda a derecha.
    """
    cajas = [c for r in filas_encabezado for c in r["cajas"]
             if sin_tildes(c["texto"]).strip() not in ignorar and not c["texto"].startswith("(")]
    cajas.sort(key=lambda c: c["x1"])
    grupos = []
    for c in cajas:
        if grupos and c["x1"] < grupos[-1]["x2"] - 3:
            g = grupos[-1]
            g["x2"] = max(g["x2"], c["x2"])
            g["cajas"].append(c)
        else:
            grupos.append({"x1": c["x1"], "x2": c["x2"], "cajas": [c]})
    salida = []
    for g in grupos:
        texto = " ".join(c["texto"] for c in sorted(g["cajas"], key=lambda c: c["y1"]))
        salida.append(((g["x1"] + g["x2"]) / 2, texto))
    return salida


def nombrar(texto, columnas_validas):
    t = sin_tildes(texto).lower()
    for palabra, nombre in PALABRAS:
        if palabra in t and nombre in columnas_validas:
            return nombre
    if "porcentaje" in columnas_validas and re.fullmatch(r"[\d/%]+", t.replace(" ", "")):
        return "porcentaje"  # el "%" a veces se lee como "9/6"
    return None


def es_fila_total(r):
    return r["cajas"][0]["texto"].strip() == "TOTAL"  # en mayúsculas: el encabezado "Total" no cuenta


def leer_filas(rs, centros, nombres, etiqueta, nombre_sigue_abajo=False):
    filas, etiqueta_pendiente, numeros_sueltos = [], "", None
    for r in rs:
        celdas = asignar_columnas(r["cajas"], centros)
        texto, numeros = celdas[0], celdas[1:]
        hay_numeros = any(x.strip() for x in numeros)
        if not texto.strip() and hay_numeros:  # números sin nombre en su renglón
            if not etiqueta_pendiente:  # el nombre vendrá en la línea de abajo
                numeros_sueltos = (numeros, r["pagina"])
                continue
            # si no, el nombre quedó en la línea de arriba (p. ej. "TOTAL" y debajo sus números)
        if not hay_numeros:
            if numeros_sueltos is not None:  # nombre que quedó en la línea de abajo de sus números
                numeros, pagina = numeros_sueltos
                numeros_sueltos = None
            elif (nombre_sigue_abajo and filas and not etiqueta_pendiente
                  and not sin_tildes(texto).startswith(("CASO", "TOTAL"))):
                filas[-1][etiqueta] += " " + texto.strip()  # el nombre del caso sigue en la línea de abajo
                continue
            else:  # nombre partido en dos líneas
                etiqueta_pendiente = (etiqueta_pendiente + " " + texto).strip()
                continue
        else:
            pagina = r["pagina"]
        texto = (etiqueta_pendiente + " " + texto).strip()
        etiqueta_pendiente = ""
        valores, dudosas = valores_numericos(numeros, nombres)
        filas.append({etiqueta: texto, **valores, "celdas_dudosas": "; ".join(dudosas), "pagina": pagina})
    if etiqueta_pendiente:  # p. ej. un TOTAL sin números: el cuadro está vacío
        filas.append({etiqueta: etiqueta_pendiente, **{n: "" for n in nombres},
                      "celdas_dudosas": "", "pagina": rs[-1]["pagina"]})
    return filas


def cuadro_categorias(rs, columnas):
    i_total = next((k for k, r in enumerate(rs) if es_fila_total(r)), None)
    if i_total is None:
        return [], "no se encontró la fila TOTAL"
    cols = columnas_del_encabezado(rs[:i_total])
    if len(cols) != len(columnas):
        return [], f"el encabezado tiene {len(cols)} columnas, se esperaban {len(columnas)}"
    nombres = [nombrar(t, columnas[1:]) for _, t in cols[1:]]
    if None in nombres or len(set(nombres)) != len(nombres):
        return [], "no se pudo nombrar las columnas: " + " / ".join(t for _, t in cols)
    filas = leer_filas(rs[i_total:], [x for x, _ in cols], nombres, columnas[0])
    return filas, ""


def cuadro_serie(rs, columnas, mes_reporte):
    i_meses = next((k for k, r in enumerate(rs)
                    if sum(sin_tildes(c["texto"]).lower()[:3] in MESES for c in r["cajas"]) >= 6), None)
    if i_meses is None or i_meses + 1 >= len(rs):
        return [], "no se encontró la fila de meses"
    meses = rs[i_meses]["cajas"]
    centros = [centro(c) for c in meses]
    celdas = asignar_columnas(rs[i_meses + 1]["cajas"], centros)
    anio, mes = map(int, mes_reporte.split("-"))
    filas = []
    for k, (cab, t) in enumerate(zip(meses, celdas)):
        atras = len(meses) - 1 - k  # la serie termina en el mes del reporte
        m_abs = anio * 12 + (mes - 1) - atras
        valores, dudosas = valores_numericos([t], columnas)
        filas.append({"mes_serie": f"{m_abs // 12}-{m_abs % 12 + 1:02d}", "mes_leido": cab["texto"],
                      **valores, "celdas_dudosas": "; ".join(dudosas), "pagina": rs[i_meses]["pagina"]})
    return filas, ""


def cuadro_casos(rs, columnas):
    # Encabezado: desde la línea "Muertos | Heridos" hasta la primera fila TOTAL o CASO
    i_mh = next((k for k, r in enumerate(rs)
                 if any(sin_tildes(c["texto"]).strip() == "HERIDOS" for c in r["cajas"])), None)
    if i_mh is None:
        return [], "no se encontró el encabezado Muertos / Heridos"
    x_heridos = next(centro(c) for c in rs[i_mh]["cajas"] if sin_tildes(c["texto"]).strip() == "HERIDOS")
    i_datos = next((k for k in range(i_mh + 1, len(rs))
                    if es_fila_total(rs[k]) or sin_tildes(rs[k]["texto"]).startswith("CASO")
                    or (rs[k]["cajas"][0]["x1"] > rs[i_mh]["cajas"][0]["x1"] - 50
                        and all(es_numero(c["texto"]) or c["texto"] in "-–" for c in rs[k]["cajas"]))), None)
    if i_datos is None:
        return [], "no se encontró la fila TOTAL"
    cols = columnas_del_encabezado(rs[i_mh + 1:i_datos])
    if len(cols) != 7:
        return [], f"el encabezado tiene {len(cols)} columnas, se esperaban 7: " + " / ".join(t for _, t in cols)
    nombres = []
    for x, t in cols[1:]:
        base = nombrar(t, ("total", "civiles", "pnp_ffaa"))
        if base is None:
            return [], f"no se pudo nombrar la columna '{t}'"
        # las columnas a la izquierda del rótulo "Heridos" son de muertos
        lado = "heridos" if abs(x - x_heridos) < abs(x - cols[1][0]) and x > cols[3][0] else "muertos"
        nombres.append(f"{lado}_{base}")
    if len(set(nombres)) != 6:
        return [], "columnas repetidas: " + ", ".join(nombres)
    filas = leer_filas(rs[i_datos:], [x for x, _ in cols], nombres, columnas[0], nombre_sigue_abajo=True)
    return filas, ""


def main():
    carpetas = sorted(d for d in OCR.iterdir() if (d / "cajas.csv").exists())
    inventario, tablas, avisos = [], defaultdict(list), []

    for carpeta in carpetas:
        mes = re.search(r"(\d{4}-\d{2})", carpeta.name).group(1)
        pdf = carpeta.name + ".pdf"
        renglones = leer_renglones(carpeta)
        for i_titulo, numero in encontrar_cuadros(renglones):
            titulo = renglones[i_titulo]["texto"]
            clave, tipo, columnas = identificar(titulo)
            inventario.append({"mes": mes, "pdf": pdf, "pagina": renglones[i_titulo]["pagina"],
                               "cuadro_n": numero, "titulo": titulo, "csv": clave or ""})
            if clave is None:
                continue
            rs = cuerpo(renglones, i_titulo)
            if tipo == "categorias":
                filas, error = cuadro_categorias(rs, columnas)
            elif tipo == "serie":
                filas, error = cuadro_serie(rs, columnas, mes)
            else:
                filas, error = cuadro_casos(rs, columnas)
            if error:
                avisos.append(f"{pdf} cuadro {numero} ({clave}): {error}")
            for f in filas:
                tablas[clave].append({"mes": mes, "cuadro_n": numero, **f, "pdf": pdf})

    with open(DATOS / "cuadros_inventario.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["mes", "pdf", "pagina", "cuadro_n", "titulo", "csv"])
        w.writeheader()
        w.writerows(inventario)

    meses = sorted({r["mes"] for r in inventario})
    for clave, filas in tablas.items():
        columnas = list(dict.fromkeys(k for f in filas for k in f))
        orden = ["mes", "cuadro_n"] + [c for c in columnas if c not in ("mes", "cuadro_n", "celdas_dudosas", "pdf", "pagina")] \
            + ["celdas_dudosas", "pdf", "pagina"]
        with open(DATOS / f"{clave}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=orden)
            w.writeheader()
            w.writerows(filas)

    print(f"{len(carpetas)} PDF(s) leídos, {len(inventario)} cuadros encontrados\n")
    print("Filas por CSV y mes:")
    print(f"{'csv':34}" + "".join(f"{m:>8}" for m in meses))
    for clave, _, _, _ in CUADROS:
        cuenta = defaultdict(int)
        for r in tablas.get(clave, []):
            cuenta[r["mes"]] += 1
        print(f"{clave:34}" + "".join(f"{cuenta.get(m, 0):>8}" for m in meses))
    if avisos:
        print("\nAvisos:")
        for a in avisos:
            print("  " + a)


if __name__ == "__main__":
    main()
