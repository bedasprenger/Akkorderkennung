"""Klavier-Voicings mit Voice Leading.

Übernommen aus Piano Songwriter Studio (rh_pitch_classes, _rh_candidates,
_movement, choose_voicing), damit beide Programme gleich greifen.
"""
from __future__ import annotations

from itertools import permutations

from .vocabulary import QUALITIES

BASS_LOW, BASS_HIGH = 36, 47      # linke Hand Grundton C2 … B2 (+ Oktave)
RH_LOW, RH_HIGH = 57, 79          # rechte Hand, Kernbereich C4 … G5


def rh_pitch_classes(root: int, quality: str, bass: int) -> list[int]:
    """Max. 4 Töne für die rechte Hand: Guide Tones (3, 7) > Tensions > Quinte > Grundton."""
    ivs = QUALITIES.get(quality, QUALITIES[""])
    if len(ivs) <= 4:
        pcs: list[int] = []
        for iv in ivs:
            pc = (root + iv) % 12
            if pc not in pcs:
                pcs.append(pc)
        return pcs

    def prio(iv: int) -> int:
        if iv in (3, 4) or (iv in (2, 5) and iv < 12 and "sus" in quality):
            return 0
        if iv in (10, 11):
            return 1
        if iv >= 12 or iv == 9:
            return 2
        if iv in (6, 7, 8):
            return 3
        return 4

    pcs = []
    for iv in sorted(ivs, key=prio):
        pc = (root + iv) % 12
        if pc not in pcs:
            pcs.append(pc)
        if len(pcs) == 4:
            break
    return pcs


def _rh_candidates(pcs: list[int], floor: int) -> list[tuple[int, ...]]:
    cands = set()
    for order in permutations(pcs):
        for start in range(max(RH_LOW, floor + 1), RH_LOW + 16):
            if start % 12 != order[0]:
                continue
            notes = [start]
            for pc in order[1:]:
                n = notes[-1] + 1
                while n % 12 != pc:
                    n += 1
                notes.append(n)
            if notes[-1] > RH_HIGH or notes[-1] - notes[0] > 14:
                continue
            cands.add(tuple(notes))
    return sorted(cands)


def _movement(prev, cand) -> float:
    if len(prev) == len(cand):
        return float(sum(abs(a - b) for a, b in zip(sorted(prev), sorted(cand))))
    a = sum(min(abs(c - p) for p in prev) for c in cand)
    b = sum(min(abs(p - c) for c in cand) for p in prev)
    return (a + b) / 2.0


def choose_voicing(root: int, quality: str, bass: int, prev_rh=None, prev_bass=None):
    """-> (LH, RH) als MIDI-Listen. LH: Basston + Oktave, RH: 3–4 Töne mit kleinen Wegen."""
    b_opts = [n for n in range(BASS_LOW, BASS_HIGH + 1) if n % 12 == bass]
    b_opts += [n + 12 for n in b_opts if n + 12 <= 52]
    if prev_bass is None:
        low = min(b_opts, key=lambda n: abs(n - 43))
    else:
        low = min(b_opts, key=lambda n: (abs(n - prev_bass), abs(n - 43)))
    lh = [low, low + 12]
    floor = max(lh)

    pcs = rh_pitch_classes(root, quality, bass)
    cands = _rh_candidates(pcs, floor) or _rh_candidates(pcs, 50)
    best, best_cost = None, 1e9
    for cand in cands:
        cost = 0.0
        mean = sum(cand) / len(cand)
        top = cand[-1]
        if prev_rh is None:
            cost += abs(mean - 66) + abs(top - 71) * 0.5
        else:
            cost += _movement(prev_rh, cand)
            leap = abs(top - prev_rh[-1])
            if leap > 4:
                cost += (leap - 4) * 3.0
            max_move = max(min(abs(c - p) for p in prev_rh) for c in cand)
            if max_move > 4:
                cost += (max_move - 4) * 2.0
            cost += abs(mean - 66) * 0.25
            if prev_bass is not None:
                iv_prev = (prev_rh[-1] - prev_bass) % 12
                iv_now = (top - low) % 12
                same_dir = (top - prev_rh[-1]) * (low - prev_bass) > 0
                if iv_prev == iv_now and iv_now in (0, 7) and same_dir:
                    cost += 6.0
        cost += sum(2.0 for n in cand if n < 60)
        if cand[1] - cand[0] == 1 and cand[0] < 62:
            cost += 3.0
        if cost < best_cost:
            best, best_cost = cand, cost
    rh = list(best) if best else [60 + p for p in pcs]
    return lh, rh


def voice_bars(grid) -> None:
    """Setzt lh/rh für jeden Akkord im Taktraster (fortlaufendes Voice Leading)."""
    prev_rh, prev_bass = None, None
    seq = [[fc.chord for fc in grid.intro]] + [bar.chords for bar in grid.bars]
    for chords in seq:
        for ch in chords:
            if ch.is_n:
                continue
            bass = ch.bass if ch.bass is not None else ch.root
            ch.lh, ch.rh = choose_voicing(ch.root, ch.quality, bass, prev_rh, prev_bass)
            prev_rh, prev_bass = tuple(ch.rh), ch.lh[0]
