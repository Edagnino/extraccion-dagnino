"""Transcribe con Whisper (faster-whisper) los audios de audio/.

Uso (desde la carpeta del repositorio):
    .venv/bin/python scripts/transcribir_radios.py                 # todos los audios nuevos
    .venv/bin/python scripts/transcribir_radios.py --modelo medium # más preciso, más lento

Para cada audio escribe audio/transcripciones/<audio>.csv (fuera de Git, como los audios) con un renglón por segmento:
minuto, inicio y fin en segundos, texto, y dos medidas de Whisper para revisar:
  - prob_sin_voz: probabilidad de que el segmento no tenga voz (música, ruido);
  - confianza: promedio del logaritmo de la probabilidad de las palabras (más cerca de 0, mejor).
También marca los segmentos con frases que Whisper suele inventar sobre música o silencio
("Suscríbete", "Gracias por ver"...). Los audios ya transcritos se omiten.
"""

import argparse
import csv
import re
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
AUDIO = RAIZ / "audio"
SALIDA = AUDIO / "transcripciones"  # fuera de Git: pueden contener letras de canciones
ALUCINACIONES = re.compile(r"suscr[ií]bete|gracias por ver|subt[ií]tulos|amara\.org|dale like|"
                           r"no olvides suscribirte|activa la campanita", re.I)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--modelo", default="small", help="tiny, base, small (por defecto), medium")
    p.add_argument("--rehacer", action="store_true", help="volver a transcribir los ya hechos")
    args = p.parse_args()

    audios = sorted(a for a in AUDIO.iterdir() if a.suffix.lower() in (".mp3", ".aac", ".ogg", ".wav", ".m4a"))
    SALIDA.mkdir(parents=True, exist_ok=True)
    pendientes = [a for a in audios if args.rehacer or not (SALIDA / f"{a.stem}.csv").exists()]
    if not pendientes:
        print("No hay audios nuevos por transcribir.")
        return

    from faster_whisper import WhisperModel

    print(f"Cargando el modelo '{args.modelo}' (la primera vez lo descarga)...")
    modelo = WhisperModel(args.modelo, device="cpu", compute_type="int8", cpu_threads=8)

    for audio in pendientes:
        inicio = time.time()
        # vad_filter salta los tramos sin voz: reduce las frases inventadas sobre música
        segmentos, info = modelo.transcribe(str(audio), language="es", vad_filter=True,
                                            beam_size=5, condition_on_previous_text=False)
        filas = []
        for s in segmentos:
            texto = s.text.strip()
            filas.append({"minuto": f"{int(s.start // 60)}:{int(s.start % 60):02d}",
                          "inicio_s": round(s.start, 1), "fin_s": round(s.end, 1), "texto": texto,
                          "prob_sin_voz": round(s.no_speech_prob, 2), "confianza": round(s.avg_logprob, 2),
                          "posible_alucinacion": "si" if ALUCINACIONES.search(texto) else ""})
        with open(SALIDA / f"{audio.stem}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0]) if filas else ["minuto", "texto"])
            w.writeheader()
            w.writerows(filas)
        voz = sum(f["fin_s"] - f["inicio_s"] for f in filas)
        print(f"  {audio.name}: {len(filas)} segmentos, {voz / 60:.1f} min con voz de "
              f"{info.duration / 60:.1f} min, {time.time() - inicio:.0f} s")


if __name__ == "__main__":
    main()
