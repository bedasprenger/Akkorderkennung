"""Standard-MIDI-Datei (Format 1, 480 TPQ) des Leadsheets für Klavier.

Track 1: Tempo-Karte, Taktart, Titel, Akkordnamen als Marker.
Track 2: Acoustic Grand Piano, linke Hand (Bass + Oktave) und rechte Hand (Voicing).

Die Tempo-Karte folgt den erkannten Beats. Dadurch läuft die MIDI-Datei in einer
DAW synchron zur Original-Aufnahme, auch wenn das Tempo leicht schwankt.
"""
from __future__ import annotations

import re

from .bars import BarGrid
from .vocabulary import chord_symbol

TPQ = 480
VEL_LH, VEL_RH = 85, 72
GAP = 40           # Ticks Lücke vor dem nächsten Akkord (saubere Trennung)


def kebab(text: str) -> str:
    t = text.lower().replace("#", "is").replace("♭", "b")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def export_midi(grid: BarGrid, path: str, title: str, tonic: int | None = None,
                mode: str = "major") -> None:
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

    tick = 0
    # Vorlauf bis zur ersten Eins als eigener (leerer) Takt
    if grid.pickup > 0.05:
        per_beat = grid.pickup / grid.meter
        meta_ev.append((0, 0, mido.MetaMessage("set_tempo", tempo=int(per_beat * 1e6))))
        meta_ev.append((0, 1, mido.MetaMessage("marker", text="Vorlauf")))
        tick = grid.meter * TPQ

    for bar in grid.bars:
        bar_tick = tick
        bounds = bar.beat_times + [bar.end]
        for j in range(grid.meter):
            dur = max(0.05, bounds[j + 1] - bounds[j])
            meta_ev.append((bar_tick + j * TPQ, 0, mido.MetaMessage("set_tempo", tempo=int(dur * 1e6))))
        for ch in bar.chords:
            t0 = bar_tick + ch.beat * TPQ
            t1 = t0 + ch.beats * TPQ - GAP
            if ch.is_n:
                continue
            sym = chord_symbol(ch.root, ch.quality, ch.bass, tonic, mode)
            meta_ev.append((t0, 1, mido.MetaMessage("marker", text=f"T{bar.number} {sym}")))
            for n, v in [(n, VEL_LH) for n in ch.lh] + [(n, VEL_RH) for n in ch.rh]:
                note_ev.append((t0, 1, mido.Message("note_on", note=n, velocity=v, channel=0)))
                note_ev.append((t1, 0, mido.Message("note_off", note=n, velocity=0, channel=0)))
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
