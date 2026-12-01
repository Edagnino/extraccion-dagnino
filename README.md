# Extracción de datos: conflictos sociales y radios locales

Trabajo de la Clase 2: convertir fuentes que no se pueden analizar directamente —reportes
escaneados de la Defensoría del Pueblo y la señal en vivo de radios locales— en tablas
verificadas, y escribir con ellas un informe breve.

**Pregunta:** ¿qué tipos de conflicto social predominan en el Perú entre agosto de 2025 y
julio de 2026, qué peso tiene en ellos la minería y cuántos muertos y heridos dejan? Como
contraste local, ¿de qué hablan las radios de Ica?

**Informe:** [`informe/informe.docx`](informe/informe.docx)
**Presentación:** <https://claude.ai/artifact/EFQDkpE5eUhW1iXdGQPgok> (4 diapositivas)

## Qué hice

1. **Leí los PDFs escaneados con OCR.** Diez reportes mensuales de conflictos sociales
   (N.º 258–269), 5 páginas cada uno, leídos con PaddleOCR. El texto de cada página queda
   en `datos/ocr/`, con la posición y la confianza de cada trozo leído.
2. **Armé un CSV por cuadro.** Cada cuadro se reconoce por su título (su número cambia entre
   meses) y cada número se ubica en su columna por su posición en la página. Salen 8 CSV en
   `datos/` y un inventario de los 80 cuadros (`datos/cuadros_inventario.csv`).
3. **Verifiqué antes de usar los datos.** En cada mes: que las filas sumen el TOTAL, que estén
   todas las categorías, que los nombres se escriban igual y que las series coincidan entre
   reportes. Cada problema se revisó contra el escaneado:
   - 14 celdas mal leídas por el OCR (guiones «-» leídos como 8, 7, 4, 2, 1, «=» o «一»)
     se corrigieron a mano; cada cambio está en `datos/correcciones.csv`.
   - Los errores del documento original se dejaron como están y se explican en el informe.
     La lista que queda está en `datos/verificacion.csv`.
4. **Grabé y transcribí radios de Ica.** 3 minutos simultáneos de 4 radios del catálogo, el
   30/11/2026 a las 23:20, transcritos con Whisper (faster-whisper, modelo small).
   `datos/radios.csv` tiene una fila por tramo: noticia, anuncio, música, publicidad o ruido.
   A esa hora solo había música y dos autopromociones.
5. **Escribí el informe** con un programa que toma todas las cifras de los CSV.

## De dónde vienen los datos

- **Defensoría del Pueblo del Perú**, Reportes Mensuales de Conflictos Sociales
  (<https://www.defensoria.gob.pe/categorias_de_documentos/reportes/>). Faltan noviembre de
  2025 y enero de 2026.
- **Catálogo de radios** del proyecto [Tremor](https://github.com/nicosil02/tremor), de
  Nicolás Silva Andújar (licencia MIT): `insumos-clase2/radios.csv`.
- **Grabaciones propias** de las radios. No se publican los audios ni las transcripciones
  completas (material de terceros con letras de canciones): solo las citas de `datos/radios.csv`.

## Cómo repetirlo

Requiere Python 3.9 o más nuevo. Los PDFs escaneados van en `insumos-clase2/pdfs-escaneados/`
(no se suben a GitHub; se descargan del enlace de la Defensoría).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

.venv/bin/python scripts/ocr_pdfs.py --procesos 1        # OCR, ~4 min por PDF en un M1 de 8 GB
.venv/bin/python scripts/armar_cuadros.py                 # un CSV por cuadro
.venv/bin/python scripts/aplicar_correcciones.py          # correcciones revisadas a mano
.venv/bin/python scripts/verificar_cuadros.py             # lista de lo que no cuadra

.venv/bin/python scripts/grabar_radios.py --departamento Ica --maximo 3 --minutos 3
.venv/bin/python scripts/transcribir_radios.py            # escribe en audio/transcripciones/
# datos/radios.csv se armó leyendo esas transcripciones y escuchando los tramos con voz

.venv/bin/python scripts/hacer_informe.py                 # informe/informe.docx
```

Las radios cambian: otra grabación dará otro contenido. Con 8 GB de RAM conviene correr el OCR
con un solo proceso; con tres a la vez fue cinco veces más lento.

## Qué no está en el repositorio

Los PDFs escaneados, los audios, las transcripciones completas y el entorno de Python
(`.venv/`) quedan solo en la computadora; los excluye `.gitignore`.
