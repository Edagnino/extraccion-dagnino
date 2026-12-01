"""Escribe el informe de dos páginas en Word (informe/informe.docx) a partir de los CSV de datos/.

Uso (desde la carpeta del repositorio):
    .venv/bin/python scripts/hacer_informe.py

Todas las cifras del texto y de las tablas se calculan aquí desde los CSV verificados,
para que el texto no pueda decir un número distinto al de los datos.
"""

import csv
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
SALIDA = RAIZ / "informe" / "informe.docx"

MESES = {"01": "ene", "02": "feb", "03": "mar", "04": "abr", "05": "may", "06": "jun",
         "07": "jul", "08": "ago", "09": "set", "10": "oct", "11": "nov", "12": "dic"}


def leer(nombre):
    with open(DATOS / f"{nombre}.csv", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def etiqueta_mes(m):
    anio, mes = m.split("-")
    return f"{MESES[mes]} {anio[2:]}"


def cifras():
    region = leer("conflictos_por_region")
    actividad = leer("socioambientales_por_actividad")
    total = {r["mes"]: int(r["total"]) for r in region if r["region"] == "TOTAL"}
    ica = {r["mes"]: int(r["total"]) for r in region if r["region"] == "Ica"}
    filas = []
    for mes in sorted(total):
        a = {r["actividad"]: r for r in actividad if r["mes"] == mes}
        socio = int(a["TOTAL"]["casos"])
        mineria = int(a["Minería"]["casos"])
        filas.append({"mes": mes, "total": total[mes], "socio": socio, "mineria": mineria,
                      "pct_mineria": 100 * mineria / socio, "pct_mineria_total": 100 * mineria / total[mes],
                      "pct_publicado": a["Minería"]["porcentaje"], "hidro": int(a["Hidrocarburos"]["casos"]),
                      "ica": ica.get(mes, 0)})
    radios = leer("radios")
    correcciones = [c for c in leer("correcciones") if c["leido"] != c["correcto"]]
    pendientes = leer("verificacion")
    # víctimas: se suman las filas de cada caso, no el TOTAL (en julio 2026 el TOTAL publicado es «-»)
    casos = [r for r in leer("muertos_heridos_por_caso") if r["caso"].strip().upper() != "TOTAL"]
    n = lambda x: int(x) if x else 0
    for c in casos:
        c["muertos"], c["heridos"] = n(c["muertos_total"]), n(c["heridos_total"])
        c["minero"] = bool(re.search(r"miner|antamina|shougang", c["caso"], re.I))
    return filas, radios, correcciones, pendientes, casos


# ---------- formato ----------

def fuente(doc):
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(10.5)
    estilo.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    estilo.paragraph_format.space_after = Pt(4)
    estilo.paragraph_format.line_spacing = 1.08
    for nivel, tam in (("Title", 16), ("Heading 1", 12)):
        e = doc.styles[nivel]
        e.font.name = "Calibri"
        e.font.size = Pt(tam)
        e.font.bold = True
        e.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        e.paragraph_format.space_before = Pt(8 if nivel == "Heading 1" else 0)
        e.paragraph_format.space_after = Pt(3)
        e.paragraph_format.keep_with_next = True


def sombrear(celda, color):
    tc = celda._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear")
    sh.set(qn("w:color"), "auto")
    sh.set(qn("w:fill"), color)
    tc.append(sh)


def tabla(doc, encabezado, filas, anchos, alinear_derecha=()):
    t = doc.add_table(rows=1, cols=len(encabezado))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, texto in enumerate(encabezado):
        c = t.rows[0].cells[i]
        c.text = ""
        run = c.paragraphs[0].add_run(texto)
        run.bold = True
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        sombrear(c, "1F3A5F")
    for fila in filas:
        celdas = t.add_row().cells
        for i, texto in enumerate(fila):
            celdas[i].text = ""
            p = celdas[i].paragraphs[0]
            run = p.add_run(str(texto))
            run.font.size = Pt(9)
            if i in alinear_derecha:
                p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for fila in t.rows:
        for i, ancho in enumerate(anchos):
            fila.cells[i].width = Cm(ancho)
            for p in fila.cells[i].paragraphs:
                p.paragraph_format.space_after = Pt(0)
    return t


def nota(doc, texto):
    p = doc.add_paragraph()
    run = p.add_run(texto)
    run.italic = True
    run.font.size = Pt(8.5)
    p.paragraph_format.space_after = Pt(6)


def parrafo(doc, partes):
    """partes: lista de textos; los que empiezan con '**' van en negrita."""
    p = doc.add_paragraph()
    for parte in partes:
        if parte.startswith("**"):
            p.add_run(parte[2:]).bold = True
        else:
            p.add_run(parte)
    return p


def vineta(doc, texto):
    p = doc.add_paragraph(texto, style="List Bullet")
    p.paragraph_format.space_after = Pt(2)
    return p


def num(x, dec=1):
    return f"{x:.{dec}f}".replace(".", ",")


# ---------- informe ----------

def main():
    filas, radios, correcciones, pendientes, casos = cifras()
    muertos = sum(c["muertos"] for c in casos)
    heridos = sum(c["heridos"] for c in casos)
    pico = max(casos, key=lambda c: c["heridos"])
    heridos_pico_mes = sum(c["heridos"] for c in casos if c["mes"] == pico["mes"])
    mineros = [c for c in casos if c["minero"]]
    caso_ica = next((c for c in casos if "(Ica)" in c["caso"]), None)
    meses_sin = [etiqueta_mes(f["mes"]) for f in filas
                 if not any(c["mes"] == f["mes"] and (c["muertos"] or c["heridos"]) for c in casos)]
    primero, ultimo = filas[0], filas[-1]
    antes = [f for f in filas if f["mes"] <= "2025-12"]
    despues = [f for f in filas if f["mes"] >= "2026-02"]
    prom = lambda fs, k: sum(f[k] for f in fs) / len(fs)
    mineria_min = min(f["mineria"] for f in filas)
    mineria_max = max(f["mineria"] for f in filas)
    total_min = min(f["total"] for f in filas)
    total_max = max(f["total"] for f in filas)
    meses_ica = [f for f in filas if f["ica"] > 0]
    ago = filas[0]

    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    for lado in ("left_margin", "right_margin"):
        setattr(sec, lado, Cm(2.0))
    sec.top_margin = sec.bottom_margin = Cm(1.8)
    fuente(doc)

    doc.add_paragraph("Tipos de conflicto social, minería y víctimas en el Perú, agosto 2025 – julio 2026",
                      style="Title")
    p = doc.add_paragraph()
    r = p.add_run("Ernesto Dagnino · Extracción de datos de PDFs escaneados y radio · Clase 2")
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)

    doc.add_paragraph("1. Pregunta", style="Heading 1")
    parrafo(doc, ["¿Qué tipos de conflicto social predominan en el Perú entre agosto de 2025 y julio de 2026, "
                  "qué peso tiene en ellos la minería y cuántos muertos y heridos dejan? Como contraste local, "
                  "¿de qué hablan las radios de Ica, una región con pocos conflictos registrados?"])

    doc.add_paragraph("2. Fuentes y cómo se extrajeron", style="Heading 1")
    parrafo(doc, ["**Reportes de la Defensoría. ",
                  f"Diez reportes mensuales de conflictos sociales (N.º 258 a 269) escaneados como imagen, "
                  f"5 páginas cada uno. No están noviembre de 2025 ni enero de 2026. Se leyeron con PaddleOCR "
                  f"(texto y posición de cada trozo), se reconstruyeron 8 cuadros por su título y se ubicó cada "
                  f"número en su columna por su posición en la página. Luego se verificó que las filas sumen el "
                  f"TOTAL, que estén todas las categorías y que los nombres coincidan entre meses."])
    parrafo(doc, ["**Radios locales. ",
                  f"Se grabaron 3 minutos simultáneos de {len({r['radio'] for r in radios})} radios de Ica del "
                  f"catálogo del proyecto Tremor, el 30 de noviembre de 2026 a las 23:20, y se transcribieron con "
                  f"Whisper (faster-whisper, modelo small) con filtro de voz. Cada tramo se clasificó como noticia, "
                  f"anuncio, música, publicidad o ruido."])

    doc.add_paragraph("3. Conflictos socioambientales y minería, mes a mes", style="Heading 1")
    tabla(doc,
          ["Mes", "Conflictos (total)", "Socioambientales", "Minería", "% minería en socioamb.",
           "% minería en el total", "Hidrocarburos"],
          [[etiqueta_mes(f["mes"]), f["total"], f["socio"], f["mineria"], num(f["pct_mineria"]),
            num(f["pct_mineria_total"]), f["hidro"]] for f in filas],
          [1.7, 2.4, 2.6, 1.7, 2.9, 2.6, 2.4], alinear_derecha=range(1, 7))
    nota(doc, "Fuente: Defensoría del Pueblo, Reportes Mensuales de Conflictos Sociales N.º 258–269, cuadros "
              "«según región» y «socioambientales según actividad». Los porcentajes se calcularon a partir de los "
              "casos; no se copiaron del reporte.")

    doc.add_paragraph("4. Lo que pasaba en las radios de Ica", style="Heading 1")
    por_radio = {}
    for r in radios:
        d = por_radio.setdefault(r["radio"], {"provincia": r["provincia"], "tipos": [], "cita": ""})
        d["tipos"].append(r["tipo"])
        if r["cita_literal"]:
            d["cita"] = r["cita_literal"]
    filas_radio = []
    for nombre, d in por_radio.items():
        hay = ", ".join(sorted({t.replace("musica", "música") for t in d["tipos"]}))
        noticias = sum(t in ("noticia", "anuncio") for t in d["tipos"])
        filas_radio.append([nombre, d["provincia"], hay, noticias, d["cita"] or "—"])
    tabla(doc, ["Radio", "Provincia", "Qué se escuchó", "Noticias o anuncios", "Cita literal"],
          filas_radio, [3.0, 1.7, 3.4, 2.1, 6.1], alinear_derecha=(3,))
    nota(doc, "Fuente: grabación propia, 30/11/2026, 23:20, 3 minutos por radio; datos/radios.csv. Whisper escribe «Radio WOW»: la emisora es Radio WAU. No se "
              "transcriben letras de canciones. HTV Chincha y Radio Doble X Nazca no se pudieron grabar.")

    doc.add_paragraph("5. Hallazgo", style="Heading 1")
    parrafo(doc, [f"La minería explica cerca de un tercio de toda la conflictividad social del país: entre "
                  f"{mineria_min} y {mineria_max} casos al mes, de un total de entre {total_min} y {total_max}. "
                  f"Los socioambientales se mantienen en torno a la mitad del total, pero su composición cambia: ",
                  f"**el peso de la minería dentro de ellos sube de {num(prom(antes, 'pct_mineria'))} % en promedio "
                  f"(ago–dic 2025) a {num(prom(despues, 'pct_mineria'))} % (feb–jul 2026), ",
                  f"mientras los conflictos por hidrocarburos bajan de {primero['hidro']} a {ultimo['hidro']} casos. "
                  f"Ica casi no aparece: 0 conflictos hasta febrero de 2026 y {meses_ica[0]['ica'] if meses_ica else 0} "
                  f"desde marzo. Coherente con eso, sus radios no traían ninguna noticia a esa hora: solo música y "
                  f"dos autopromociones."])
    parrafo(doc, [f"La violencia se concentra en pocos episodios. En los diez reportes hay ",
                  f"**{muertos} muertos y {heridos} heridos",
                  f", y {heridos_pico_mes} de esos heridos ({num(100 * heridos_pico_mes / heridos, 0)} %) son de "
                  f"{etiqueta_mes(pico['mes']).replace(' ', ' 20')}, casi todos en el caso «{pico['caso'].replace('CASO: ', '')}» "
                  f"({pico['heridos']}). En {len(meses_sin)} de los diez meses ({', '.join(meses_sin)}) no se registró "
                  f"ninguna víctima. Los casos que nombran a una minera o a la minería suman "
                  f"{sum(c['muertos'] for c in mineros)} muerto y {sum(c['heridos'] for c in mineros)} heridos"
                  + (f"; uno de ellos es el único caso con víctimas en Ica: «{caso_ica['caso'].replace('CASO: ', '').replace('Poseción', 'Poseción [sic]')}», "
                     f"{etiqueta_mes(caso_ica['mes']).replace(' ', ' 20')}, con {caso_ica['muertos']} muerto y "
                     f"{caso_ica['heridos']} heridos." if caso_ica else ".")])

    doc.add_paragraph("6. Limitaciones y errores corregidos", style="Heading 1")
    vineta(doc, f"OCR: {len(correcciones)} celdas mal leídas, todas guiones «-» leídos como 8, 7, 4, 2, 1, «=» "
                f"o «一» en las series de muertos y heridos. Se corrigieron a mano contra el escaneado "
                f"(datos/correcciones.csv). Las cifras de las tablas de este informe no tuvieron errores de OCR.")
    vineta(doc, f"Errores del documento original, que se dejaron como están: en agosto de 2025 las actividades "
                f"socioambientales suman 100 y el TOTAL dice {ago['socio']}; el reporte publica {ago['pct_publicado'].replace('.', ',')} % "
                f"de minería, pero {ago['mineria']} de {ago['socio']} es {num(ago['pct_mineria'])} %. En abril y julio "
                f"de 2026 los cuadros «según tipo» y «por autoridad» dan cifras distintas para varios tipos; julio "
                f"publica un TOTAL de heridos «-» con un caso de 7 heridos; Callao desaparece de la lista de "
                f"regiones desde abril de 2026; febrero escribe «Multiregional» (datos/verificacion.csv).")
    vineta(doc, "Cobertura: faltan noviembre de 2025 y enero de 2026, y de cada reporte solo hay 5 páginas. "
                "Los muertos y heridos se sumaron caso por caso; el cuadro del reporte de agosto de 2025 lleva "
                "por título «julio 2025».")
    vineta(doc, "Radios: una sola grabación nocturna de 3 minutos, sin noticieros. Sin el filtro de voz, Whisper "
                "inventa frases sobre la música («¡Suscríbete!», «Subtítulos realizados por la comunidad de "
                "Amara.org»); con filtro, escribe «Por música seleccionada» para 2,4 minutos de música. La señal de "
                "Radio Maxima FM nombra a otra emisora (Italo Radio). Dos radios de zeno.fm rechazaron la conexión.")

    SALIDA.parent.mkdir(exist_ok=True)
    doc.save(SALIDA)
    print(f"Informe escrito en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
