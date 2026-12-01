"""Lee con PaddleOCR los PDFs escaneados y guarda el texto de cada página.

Uso (desde la carpeta del repositorio):
    .venv/bin/python scripts/ocr_pdfs.py                 # los 10 PDFs
    .venv/bin/python scripts/ocr_pdfs.py --solo reporte-258-2025-08-escaneado.pdf
    .venv/bin/python scripts/ocr_pdfs.py --procesos 2

Salida en datos/ocr/<nombre-del-pdf>/:
    pagina-01.txt ...  texto de la página, un renglón por línea; las celdas
                       de un mismo renglón van separadas por " | "
    cajas.csv          cada trozo de texto leído, con página, posición y
                       confianza del modelo (sirve para verificar)
"""

import argparse
import csv
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ENTRADA = RAIZ / "insumos-clase2" / "pdfs-escaneados"
SALIDA = RAIZ / "datos" / "ocr"
DPI = 200  # resolución a la que se convierte cada página en imagen

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

_ocr = None  # un lector de OCR por proceso


def iniciar_lector(hilos):
    global _ocr
    from paddleocr import PaddleOCR

    _ocr = PaddleOCR(
        lang="es",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        cpu_threads=hilos,
    )


def agrupar_renglones(cajas):
    """Junta las cajas que están a la misma altura en un solo renglón."""
    cajas = sorted(cajas, key=lambda c: (c["y1"] + c["y2"]) / 2)
    renglones = []
    for c in cajas:
        centro = (c["y1"] + c["y2"]) / 2
        if renglones:
            ultimo = renglones[-1]
            alto = max(ultimo["y2"] - ultimo["y1"], c["y2"] - c["y1"])
            if abs(centro - ultimo["centro"]) < alto * 0.5:
                ultimo["cajas"].append(c)
                ultimo["y1"] = min(ultimo["y1"], c["y1"])
                ultimo["y2"] = max(ultimo["y2"], c["y2"])
                continue
        renglones.append({"centro": centro, "y1": c["y1"], "y2": c["y2"], "cajas": [c]})
    return [sorted(r["cajas"], key=lambda c: c["x1"]) for r in renglones]


def leer_pdf(ruta_pdf):
    import numpy as np
    import pypdfium2 as pdfium

    inicio = time.time()
    destino = SALIDA / ruta_pdf.stem
    destino.mkdir(parents=True, exist_ok=True)
    filas_csv = []

    pdf = pdfium.PdfDocument(str(ruta_pdf))
    n_paginas = len(pdf)
    for i in range(n_paginas):
        imagen = pdf[i].render(scale=DPI / 72).to_pil().convert("RGB")
        bgr = np.array(imagen)[:, :, ::-1].copy()
        resultado = _ocr.predict(bgr)[0]

        cajas = []
        for texto, conf, caja in zip(
            resultado["rec_texts"], resultado["rec_scores"], resultado["rec_boxes"]
        ):
            x1, y1, x2, y2 = (int(v) for v in caja)
            cajas.append({"texto": texto, "conf": float(conf), "x1": x1, "y1": y1, "x2": x2, "y2": y2})

        renglones = agrupar_renglones(cajas)
        lineas = [" | ".join(c["texto"] for c in r) for r in renglones]
        (destino / f"pagina-{i + 1:02d}.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")

        for n_renglon, r in enumerate(renglones, start=1):
            for c in r:
                filas_csv.append([ruta_pdf.name, i + 1, n_renglon, c["texto"], round(c["conf"], 4),
                                  c["x1"], c["y1"], c["x2"], c["y2"]])
    pdf.close()

    with open(destino / "cajas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pdf", "pagina", "renglon", "texto", "confianza", "x1", "y1", "x2", "y2"])
        w.writerows(filas_csv)

    return ruta_pdf.name, n_paginas, len(filas_csv), time.time() - inicio


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--solo", help="nombre de un PDF para probar solo ese")
    p.add_argument("--procesos", type=int, default=3,
                   help="cuántos PDFs leer a la vez (3 por defecto: con 8 GB de RAM no conviene más)")
    p.add_argument("--rehacer", action="store_true", help="volver a leer también los PDFs ya leídos")
    args = p.parse_args()

    pdfs = sorted(ENTRADA.glob("*.pdf"))
    if not args.rehacer:
        hechos = [r for r in pdfs if (SALIDA / r.stem / "cajas.csv").exists()]
        if hechos and not args.solo:
            print(f"Ya leídos, se omiten ({len(hechos)}): " + ", ".join(r.name for r in hechos))
            pdfs = [r for r in pdfs if r not in hechos]
    if args.solo:
        pdfs = [ENTRADA / args.solo]
        if not pdfs[0].exists():
            sys.exit(f"No existe {pdfs[0]}")
    procesos = max(1, min(args.procesos, len(pdfs)))
    hilos = max(1, (os.cpu_count() or 8) // procesos)

    print(f"{len(pdfs)} PDF(s), {procesos} proceso(s) de {hilos} hilo(s) cada uno")
    inicio = time.time()
    if procesos == 1:
        iniciar_lector(hilos)
        resultados = [leer_pdf(r) for r in pdfs]
        for nombre, pags, trozos, seg in resultados:
            print(f"  {nombre}: {pags} páginas, {trozos} trozos de texto, {seg:.0f} s")
    else:
        with Pool(procesos, initializer=iniciar_lector, initargs=(hilos,)) as pool:
            for nombre, pags, trozos, seg in pool.imap_unordered(leer_pdf, pdfs):
                print(f"  {nombre}: {pags} páginas, {trozos} trozos de texto, {seg:.0f} s", flush=True)
    print(f"Listo en {time.time() - inicio:.0f} s. Resultados en {SALIDA.relative_to(RAIZ)}/")


if __name__ == "__main__":
    main()
