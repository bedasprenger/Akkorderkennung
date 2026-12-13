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
    p.add_argument("input", help="Audiodatei (.wav, .mp3, .flac, .ogg) oder gespeicherte Analyse (.json)")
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
    g = p.add_argument_group("Leadsheet und MIDI")
    g.add_argument("--export", metavar="ORDNER",
                   help="Leadsheet (.html) und Klavier-MIDI (.mid) in diesen Ordner schreiben")
    g.add_argument("--title", help="Titel für Leadsheet/MIDI (Standard: Dateiname)")
    g.add_argument("--meter", type=int, choices=[3, 4], help="Taktart erzwingen (sonst automatisch)")
    g.add_argument("--tempo-factor", type=float, choices=[0.5, 1.0, 2.0],
                   help="erkanntes Tempo halbieren/verdoppeln (sonst automatisch)")
    gg = p.add_argument_group("Gemini (optional)")
    gg.add_argument("--gemini", action="store_true",
                    help="Ergebnis von Gemini gegenhören lassen (Formteile, Tonart, Korrekturen)")
    gg.add_argument("--gemini-key", help="API-Key (sonst GEMINI_API_KEY oder config.json von Piano Songwriter Studio)")
    gg.add_argument("--gemini-model", default="gemini-3.8-flash")
    gg.add_argument("--gemini-min-confidence", type=float, default=0.75,
                    help="Korrekturen erst ab dieser Sicherheit übernehmen (darunter nur als Alternative)")
    args = p.parse_args(argv)

    cfg = DecoderConfig(min_duration=args.min_duration)
    if args.backend == "auto":
        from .ml_backend import available
        args.backend = "ml" if available() else "dsp"
    if args.triads_sevenths_only:
        cfg.qualities = ["", "m", "dim", "aug", "sus4", "7", "maj7", "m7", "m7b5", "dim7"]
    try:
        if args.input.lower().endswith(".json"):
            from .export import load_json
            a = load_json(args.input)
        else:
            a = analyze(args.input, backend=args.backend, cfg=cfg, do_simplify=args.simplify)
    except AudioError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    if args.gemini:
        from .gemini_review import GeminiError, find_api_key, review
        audio = args.input if not args.input.lower().endswith(".json") else a.path
        try:
            log = review(a, audio, find_api_key(args.gemini_key), args.gemini_model,
                         args.gemini_min_confidence)
            print(f"Gemini ({args.gemini_model}): {len(log)} Hinweise", file=sys.stderr)
        except GeminiError as exc:
            print(f"Gemini nicht verfügbar, Ergebnis ohne Prüfung: {exc}", file=sys.stderr)
    if args.export:
        from .sheet import export_sheet
        files = export_sheet(a, args.export, title=args.title, meter=args.meter,
                             tempo_factor=args.tempo_factor)
        for f in files:
            print(f"Gespeichert: {f}")
        if not args.output:
            return 0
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
