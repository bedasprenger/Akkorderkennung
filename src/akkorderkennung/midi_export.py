"""Standard-MIDI-Datei (Format 1, 480 TPQ) des Leadsheets für Klavier.

Track 1: Tempo-Karte, Taktart, Titel, Akkordnamen als Marker.
Track 2: Acoustic Grand Piano, linke Hand (Bass + Oktave) und rechte Hand (Voicing).

Die Tempo-Karte folgt den erkannten Beats. Dadurch läuft die MIDI-Datei in einer
DAW synchron zur Original-Aufnahme, auch wenn das Tempo leicht schwankt.
"""
from __future__ import annotations

import re

from .bars import BarGrid, free_blocks
from .vocabulary import chord_symbol

TPQ = 480
VEL_LH, VEL_RH = 85, 72
GAP = 40           # Ticks Lücke vor dem nächsten Akkord (saubere Trennung)


def kebab(text: str) -> str:
    t = text.lower().replace("#", "is").replace("♭", "b")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def export_midi(grid: BarGrid, path: str, title: str, tonic: int | None = None,
                mode: str = "major", sections: list[dict] | None = None) -> None:
    from .leadsheet import section_at
    import mido

    mid = mido.MidiFile(type=1, ticks_per_beat=TPQ)
    meta = mido.MidiTrack()
    piano = mido.MidiTrack()
    mid.tracks += [meta, piano]
    meta.append(mido.MetaMessage("track_name", name=title[:60], time=0))
    meta.append(mido.MetaMessage("time_signature", numerator=grid.meter, denominator=4, time=0))
    piano.append(mido.MetaMessage("track_name", name="Klavier", time=0))
    piano.append(mido.Message("program_change", program=0, channel=0, time=0))

    # Absolute Ereignisse sammeln: (tick, Priorität, Track, Nachricht)
    meta_ev: list[tuple[int, int, object]] = []
    note_ev: list[tuple[int, int, object]] = []

    def put_chord(ch, t0: int, t1: int, label: str) -> None:
        sym = chord_symbol(ch.root, ch.quality, ch.bass, tonic, mode)
        meta_ev.append((t0, 1, mido.MetaMessage("marker", text=f"{label} {sym}")))
        for n, v in [(n, VEL_LH) for n in ch.lh] + [(n, VEL_RH) for n in ch.rh]:
            note_ev.append((t0, 1, mido.Message("note_on", note=n, velocity=v, channel=0)))
            note_ev.append((t1, 0, mido.Message("note_off", note=n, velocity=0, channel=0)))

    # Vor der ersten Eins: je Intro-Akkord bzw. Pause ein Takt, dessen Tempo genau
    # seine Dauer in der Aufnahme ergibt (freies Intro bleibt so synchron).
    tick = 0
    for i, (a_t, e_t, ch) in enumerate(free_blocks(grid)):
        per_beat = max(0.02, (e_t - a_t) / grid.meter)
        meta_ev.append((tick, 0, mido.MetaMessage("set_tempo", tempo=int(per_beat * 1e6))))
        if ch is None:
            meta_ev.append((tick, 1, mido.MetaMessage("marker", text="Vorlauf")))
        else:
            put_chord(ch, tick, tick + grid.meter * TPQ - GAP, "Intro" if grid.free_intro else "Auftakt")
        tick += grid.meter * TPQ

    last_sec = ""
    for bar in grid.bars:
        bar_tick = tick
        sec = section_at(sections or [], (bar.start + bar.end) / 2)
        if sec and sec != last_sec:
            meta_ev.append((bar_tick, 1, mido.MetaMessage("cue_marker", text=sec)))
        last_sec = sec
        bounds = bar.beat_times + [bar.end]
        for j in range(grid.meter):
            dur = max(0.05, bounds[j + 1] - bounds[j])
            meta_ev.append((bar_tick + j * TPQ, 0, mido.MetaMessage("set_tempo", tempo=int(dur * 1e6))))
        for ch in bar.chords:
            t0 = bar_tick + ch.beat * TPQ
            t1 = t0 + ch.beats * TPQ - GAP
            if ch.is_n:
                continue
            put_chord(ch, t0, t1, f"T{bar.number}")
        tick += grid.meter * TPQ

    for track, events in ((meta, meta_ev), (piano, note_ev)):
        events.sort(key=lambda e: (e[0], e[1]))
        last = 0
        for t, _, msg in events:
            msg.time = t - last
            track.append(msg)
            last = t
        track.append(mido.MetaMessage("end_of_track", time=0))
    mid.save(path)
