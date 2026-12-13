"""Ausgabe als Tabelle, JSON oder MIREX-.lab."""
from __future__ import annotations

import json

from .pipeline import Analysis


def _fmt_time(t: float) -> str:
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:05.2f}"


def to_table(a: Analysis) -> str:
    lines = [f"Datei:   {a.path}",
             f"Tonart:  {a.key_name}   Tempo: {a.tempo:.0f} BPM   Stimmung: {a.tuning_cents:+.0f} Cent",
             "",
             f"{'Start':>8} {'Ende':>8}  {'Akkord':<12} {'MIREX':<16} {'Sicherheit':>10}"]
    for s in a.segments:
        lines.append(f"{_fmt_time(s.start):>8} {_fmt_time(s.end):>8}  "
                     f"{s.symbol(a.tonic, a.mode):<12} {s.mirex():<16} {s.confidence:>9.0%}")
    return "\n".join(lines)


def to_lab(a: Analysis) -> str:
    return "\n".join(f"{s.start:.3f} {s.end:.3f} {s.mirex()}" for s in a.segments) + "\n"


def to_dict(a: Analysis) -> dict:
    return {
        "file": a.path, "duration": round(a.duration, 3), "tempo": round(a.tempo, 2),
        "key": {"tonic": a.tonic, "mode": a.mode, "name": a.key_name},
        "tuning_cents": round(a.tuning_cents, 1), "backend": a.backend,
        "beats": [round(b, 3) for b in a.beats],
        "chords": [{
            "start": round(s.start, 3), "end": round(s.end, 3),
            "symbol": s.symbol(a.tonic, a.mode), "mirex": s.mirex(),
            "root": s.root, "quality": s.quality, "bass": s.bass,
            "confidence": round(s.confidence, 3), "alternatives": s.alternatives,
        } for s in a.segments],
        "notes": a.notes,
    }


def to_json(a: Analysis) -> str:
    return json.dumps(to_dict(a), ensure_ascii=False, indent=2)
