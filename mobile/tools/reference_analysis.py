"""Vollständige Python-Referenz für die JS-Tests: Analyse (ml), Taktraster mit Voicings,
Leadsheet-HTML und MIDI zu einer Audiodatei oder einer gespeicherten Analyse (.json)."""
import json, sys, warnings
from pathlib import Path
warnings.simplefilter("ignore")
from akkorderkennung.export import to_dict, from_dict
from akkorderkennung.bars import build_bars
from akkorderkennung.voicing import voice_bars
from akkorderkennung.leadsheet import build_leadsheet_html
from akkorderkennung.midi_export import export_midi

src, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
stem = Path(src).stem.split(".")[0]
if src.endswith(".json"):
    a = from_dict(json.load(open(src)))
else:
    from akkorderkennung.pipeline import analyze
    a = from_dict(to_dict(analyze(src, backend="ml")))   # wie die App: über die gespeicherte JSON
    json.dump(to_dict(a), open(out / f"{stem}.analysis.json", "w"), ensure_ascii=False, indent=1)
res = {}
for meter, tf in [(None, None), (3, None), (4, 2.0), (None, 0.5)]:
    try:
        g = build_bars(a.segments, a.beats, a.duration, meter=meter, tempo_factor=tf)
    except ValueError as e:
        res[f"{meter}_{tf}"] = {"error": str(e)}
        continue
    voice_bars(g)
    res[f"{meter}_{tf}"] = {
        "meter": g.meter, "bpm": g.bpm, "pickup": g.pickup, "free_intro": g.free_intro,
        "intro": [{"start": f.start, "end": f.end, "chord": vars(f.chord)} for f in g.intro],
        "bars": [{"number": b.number, "beat_times": b.beat_times, "end": b.end,
                  "chords": [vars(c) for c in b.chords]} for b in g.bars],
    }
    if meter is None and tf is None:
        html = build_leadsheet_html(g, "Test", a.tonic, a.mode, subtitle="Akkorderkennung (ml)", source="x.mp3")
        (out / f"{stem}.html").write_text(html)
        export_midi(g, str(out / f"{stem}.mid"), "Test", a.tonic, a.mode)
json.dump(res, open(out / f"{stem}.grid.json", "w"), indent=0)
print(stem, a.key_name, len(a.segments))
