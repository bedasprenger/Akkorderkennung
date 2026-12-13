"""Analyse -> Taktraster -> Voicings -> Leadsheet (HTML) und Klavier-MIDI."""
from __future__ import annotations

from pathlib import Path

from .bars import build_bars
from .leadsheet import build_leadsheet_html
from .midi_export import export_midi, kebab
from .pipeline import Analysis
from .voicing import voice_bars


def export_sheet(a: Analysis, out_dir: str, title: str | None = None, meter: int | None = None,
                 tempo_factor: float | None = None) -> list[str]:
    title = title or Path(a.path).stem.replace("_", " ").title()
    grid = build_bars(a.segments, a.beats, a.duration, meter=meter, tempo_factor=tempo_factor)
    voice_bars(grid)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = kebab(f"{title} {a.key_name}")
    html_path = out / f"{base}.html"
    midi_path = out / f"{base}.mid"
    html_path.write_text(build_leadsheet_html(grid, title, a.tonic, a.mode,
                                              subtitle=f"Akkorderkennung ({a.backend})",
                                              source=Path(a.path).name, sections=a.sections,
                                              comment=" ".join(n[8:] for n in a.notes
                                                               if n.startswith("Gemini: "))),
                         encoding="utf-8")
    export_midi(grid, str(midi_path), title, a.tonic, a.mode, sections=a.sections)
    return [str(html_path), str(midi_path)]
