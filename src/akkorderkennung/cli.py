"""Kommandozeile: akkorderkennung song.mp3 --format table|json|lab"""
from __future__ import annotations

import argparse
import sys

from .audio import AudioError
from .decoder import DecoderConfig
from .export import to_json, to_lab, to_table
from .pipeline import analyze


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="akkorderkennung",
                                description="Erkennt Akkorde (inkl. Erweiterungen und Umkehrungen) in WAV/MP3.")
    p.add_argument("input", help="Audiodatei (.wav, .mp3, .flac, .ogg)")
    p.add_argument("--format", choices=["table", "json", "lab"], default="table")
    p.add_argument("--output", "-o", help="Ausgabedatei (sonst Bildschirm)")
    p.add_argument("--backend", choices=["auto", "dsp", "ml", "hybrid"], default="auto",
                   help="auto: ml, falls installiert, sonst dsp; dsp: Signalanalyse (leicht); ml: vortrainiertes Modell (braucht PyTorch); "
                        "hybrid: ML-Abschnitte + DSP-Feinbestimmung der Akkordqualität")
    p.add_argument("--min-duration", type=float, default=0.4,
                   help="kürzere Akkorde (Sekunden) werden mit Nachbarn verschmolzen")
    p.add_argument("--simplify", action="store_true", help="auf Dreiklänge/Septakkorde vereinfachen")
    p.add_argument("--triads-sevenths-only", action="store_true",
                   help="nur Dreiklänge und Septakkorde als Vokabular verwenden")
    args = p.parse_args(argv)

    cfg = DecoderConfig(min_duration=args.min_duration)
    if args.backend == "auto":
        from .ml_backend import available
        args.backend = "ml" if available() else "dsp"
    if args.triads_sevenths_only:
        cfg.qualities = ["", "m", "dim", "aug", "sus4", "7", "maj7", "m7", "m7b5", "dim7"]
    try:
        a = analyze(args.input, backend=args.backend, cfg=cfg, do_simplify=args.simplify)
    except AudioError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    text = {"table": to_table, "json": to_json, "lab": to_lab}[args.format](a)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Gespeichert: {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
