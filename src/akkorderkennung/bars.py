"""Erkannte Akkord-Abschnitte (Sekunden) in Takte und Zählzeiten übertragen."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .decoder import ChordSegment


@dataclass
class BarChord:
    beat: int                  # Zählzeit im Takt, ab 0
    beats: int                 # Dauer in Zählzeiten
    root: int | None
    quality: str
    bass: int | None
    lh: list[int] = field(default_factory=list)
    rh: list[int] = field(default_factory=list)

    @property
    def is_n(self) -> bool:
        return self.quality == "N"


@dataclass
class Bar:
    number: int                # 1-basiert
    beat_times: list[float]    # Startzeit jeder Zählzeit (s)
    end: float
    chords: list[BarChord]

    @property
    def start(self) -> float:
        return self.beat_times[0]


@dataclass
class BarGrid:
    meter: int                 # Zählzeiten pro Takt (3 oder 4)
    bpm: float
    pickup: float              # Zeit vor dem ersten Takt (s)
    bars: list[Bar]


def _extend(beats: np.ndarray, duration: float) -> np.ndarray:
    """Beat-Raster bis zum Anfang und Ende der Aufnahme fortsetzen (z. B. freies Intro)."""
    ibi = float(np.median(np.diff(beats)))
    head = np.arange(beats[0] - ibi, -0.5 * ibi, -ibi)[::-1]
    tail = np.arange(beats[-1] + ibi, duration - 0.5 * ibi, ibi)
    return np.r_[head[head >= 0], beats, tail]


def _alignment(beats: np.ndarray, segs: list[ChordSegment]) -> float:
    """Mittlerer Abstand der Akkordwechsel zum nächsten Beat (kleiner = besser)."""
    ch = np.array([s.start for s in segs[1:]])
    if ch.size == 0:
        return 0.0
    idx = np.clip(np.searchsorted(beats, ch), 1, len(beats) - 1)
    d = np.minimum(np.abs(beats[idx] - ch), np.abs(beats[idx - 1] - ch))
    return float(np.mean(d))


def _beat_level(beats: np.ndarray, segs: list[ChordSegment], factor: float | None,
                duration: float) -> np.ndarray:
    """Doppeltes Tempo erkennen (z. B. 162 statt 81 BPM) und die passende Beat-Hälfte wählen."""
    beats = _extend(beats, duration)
    if factor is None:
        ibi = float(np.median(np.diff(beats)))
        durs = [(s.end - s.start) / ibi for s in segs if not s.is_n]
        factor = 0.5 if (60.0 / ibi > 140 and durs and np.median(durs) >= 6) else 1.0
    if factor == 0.5:
        return min((beats[0::2], beats[1::2]), key=lambda b: _alignment(b, segs))
    if factor == 2.0:
        mids = (beats[:-1] + beats[1:]) / 2
        return np.sort(np.r_[beats, mids])
    return beats


def _slot_labels(beats: np.ndarray, segs: list[ChordSegment]) -> list[int]:
    """Index des Akkord-Abschnitts, der jede Zählzeit überwiegend abdeckt."""
    ends = np.r_[beats[1:], beats[-1] + np.median(np.diff(beats))]
    out = []
    for a, b in zip(beats, ends):
        best, best_ov = -1, 0.0
        for i, s in enumerate(segs):
            ov = min(b, s.end) - max(a, s.start)
            if ov > best_ov:
                best, best_ov = i, ov
        out.append(best)
    return out


def _majority(segs: list[ChordSegment], a: float, b: float) -> ChordSegment | None:
    best, best_ov = None, 0.0
    for s in segs:
        ov = min(b, s.end) - max(a, s.start)
        if ov > best_ov:
            best, best_ov = s, ov
    return best


def _key(seg: ChordSegment | None):
    return None if seg is None else (seg.root, seg.quality, seg.bass)


def build_bars(segs: list[ChordSegment], beats: list[float], duration: float,
               meter: int | None = None, tempo_factor: float | None = None) -> BarGrid:
    b = _beat_level(np.asarray(beats, dtype=float), segs, tempo_factor, duration)
    if b.size < 4:
        raise ValueError("Zu wenige Beats erkannt, um Takte zu bilden.")
    labels = _slot_labels(b, segs)
    keys = [_key(segs[i]) if i >= 0 else None for i in labels]
    changes = [k for k in range(1, len(keys)) if keys[k] != keys[k - 1]]

    # Taktart und Phase: Akkordwechsel fallen meist auf die Eins
    best = (4, 0, -1.0)
    for m in ([meter] if meter else [4, 3]):
        for p in range(m):
            score = sum(1 for k in changes if (k - p) % m == 0) / max(1, len(changes))
            score += 0.08 if m == 4 else 0.0     # 4/4 bevorzugen, wenn nicht klar anders
            if score > best[2]:
                best = (m, p, score)
    m, p, _ = best

    ibi = float(np.median(np.diff(b)))
    bars: list[Bar] = []
    k = p
    while k < len(b):
        idx = list(range(k, min(k + m, len(b))))
        times = [float(b[i]) for i in idx]
        while len(times) < m:                     # letzten Takt auffüllen
            times.append(times[-1] + ibi)
        end = float(b[k + m]) if k + m < len(b) else times[-1] + ibi
        bounds = times + [end]
        chords: list[BarChord] = []
        # Raster im Takt: Halbe in 4/4 (Akkordgrenzen des Modells schwanken um Bruchteile
        # eines Beats), Viertel in 3/4. Feinere Wechsel nur, wenn sie klar sind.
        step = 2 if m == 4 else 1
        for j in range(0, m, step):
            a_t, b_t = bounds[j], bounds[min(m, j + step)]
            seg = _majority(segs, a_t, b_t)
            key = _key(seg) or (None, "N", None)
            if chords and (chords[-1].root, chords[-1].quality, chords[-1].bass) == key:
                chords[-1].beats += min(step, m - j)
            elif seg is None:
                chords.append(BarChord(j, min(step, m - j), None, "N", None))
            else:
                chords.append(BarChord(j, min(step, m - j), seg.root, seg.quality, seg.bass))
        bars.append(Bar(len(bars) + 1, times, end, chords))
        k += m
        if end >= duration:
            break
    # Leere Schluss-Takte entfernen
    while bars and all(c.is_n for c in bars[-1].chords):
        bars.pop()
    return BarGrid(meter=m, bpm=60.0 / ibi, pickup=float(b[p]), bars=bars)
