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
    seg_index: int = -1        # Index des zugrunde liegenden Analyse-Abschnitts (für Korrekturen)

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
class FreeChord:
    """Akkord vor dem ersten Takt (freies Intro oder Auftakt), nur mit Zeitangaben."""
    start: float
    end: float
    chord: BarChord


@dataclass
class BarGrid:
    meter: int                 # Zählzeiten pro Takt (3 oder 4)
    bpm: float
    pickup: float              # Zeit vor dem ersten Takt (s)
    bars: list[Bar]
    intro: list[FreeChord] = field(default_factory=list)
    free_intro: bool = False   # True: Intro ohne festen Puls (rubato)


FREE_INTRO_MIN = 4.0   # s ohne erkannten Puls am Anfang = freies Intro


def _extend(beats: np.ndarray, duration: float) -> np.ndarray:
    """Beat-Raster bis zum Ende fortsetzen, am Anfang nur bei kurzer Lücke.

    Findet der Beat-Tracker erst spät einen Puls (freies, rubato gespieltes Intro),
    wird das Raster nicht rückwärts verlängert: Die Intro-Akkorde bleiben taktfrei.
    """
    ibi = float(np.median(np.diff(beats)))
    tail = np.arange(beats[-1] + ibi, duration - 0.5 * ibi, ibi)
    if beats[0] > max(FREE_INTRO_MIN, 4 * ibi):
        return np.r_[beats, tail]
    head = np.arange(beats[0] - ibi, -0.5 * ibi, -ibi)[::-1]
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


def _majority(segs: list[ChordSegment], a: float, b: float) -> ChordSegment | None:
    best, best_ov = None, 0.0
    for s in segs:
        ov = min(b, s.end) - max(a, s.start)
        if ov > best_ov:
            best, best_ov = s, ov
    return best


def free_blocks(grid: "BarGrid") -> list[tuple[float, float, BarChord | None]]:
    """Zeit vor der ersten Eins lückenlos in Blöcke teilen: Intro-Akkorde und Pausen."""
    out: list[tuple[float, float, BarChord | None]] = []
    t = 0.0
    for fc in grid.intro:
        if fc.start - t > 0.05:
            out.append((t, fc.start, None))
        out.append((max(t, fc.start), fc.end, fc.chord))
        t = fc.end
    if grid.pickup - t > 0.05:
        out.append((t, grid.pickup, None))
    elif out:
        s0, _, c = out[-1]
        out[-1] = (s0, grid.pickup, c)
    return out


def _key(seg: ChordSegment | None):
    return None if seg is None else (seg.root, seg.quality, seg.bass)


def build_bars(segs: list[ChordSegment], beats: list[float], duration: float,
               meter: int | None = None, tempo_factor: float | None = None) -> BarGrid:
    b = _beat_level(np.asarray(beats, dtype=float), segs, tempo_factor, duration)
    if b.size < 4:
        raise ValueError("Zu wenige Beats erkannt, um Takte zu bilden.")
    # Akkordwechsel (nur im Bereich mit festem Puls) auf den nächsten Beat einrasten
    changes = []
    for sg in segs[1:]:
        if b[0] - 0.25 <= sg.start <= b[-1]:
            changes.append(int(np.argmin(np.abs(b - sg.start))))

    # Taktart und Phase: Akkordwechsel fallen meist auf die Eins
    best = (4, 0, -1.0)
    for m in ([meter] if meter else [4, 3]):
        for p in range(m):
            score = sum(1 for k in changes if (k - p) % m == 0) / max(1, len(changes))
            score += 0.08 if m == 4 else 0.0     # 4/4 bevorzugen, wenn nicht klar anders
            if score > best[2]:
                best = (m, p, score)
    m, p, _ = best

    # Freies Intro: Der Puls wird oft schon im Übergang erkannt, die Akkorde fallen aber
    # erst später regelmäßig auf die Eins. Der Takt beginnt beim ersten Wechsel auf der
    # Eins, nach dem die meisten folgenden Wechsel auf Eins oder Taktmitte liegen.
    if b[0] > max(FREE_INTRO_MIN, 4 * float(np.median(np.diff(b)))) and changes:
        half = m // 2 if m == 4 else m
        for i, c in enumerate(changes):
            if (c - p) % m:
                continue
            nxt = changes[i + 1:i + 9]
            if not nxt or sum(1 for k in nxt if (k - p) % half == 0) >= 0.8 * len(nxt):
                p = c
                break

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
                chords.append(BarChord(j, min(step, m - j), seg.root, seg.quality, seg.bass,
                                       seg_index=segs.index(seg)))
        bars.append(Bar(len(bars) + 1, times, end, chords))
        k += m
        if end >= duration:
            break
    # Akkorde vor der ersten Eins (freies Intro oder Auftakt)
    first = float(b[p])
    free = bool(b[0] > max(FREE_INTRO_MIN, 4 * float(np.median(np.diff(b)))))
    min_len = 0.3 if free else max(0.3, 0.9 * ibi)   # Auftakt: mindestens ein Beat
    intro = []
    for si, sg in enumerate(segs):
        a_t, e_t = sg.start, min(sg.end, first)
        if sg.is_n or e_t - a_t < min_len or a_t >= first:
            continue
        intro.append(FreeChord(a_t, e_t, BarChord(0, m, sg.root, sg.quality, sg.bass, seg_index=si)))
    # Leere Schluss-Takte entfernen
    while bars and all(c.is_n for c in bars[-1].chords):
        bars.pop()
    return BarGrid(meter=m, bpm=60.0 / ibi, pickup=first, bars=bars, intro=intro, free_intro=free)
