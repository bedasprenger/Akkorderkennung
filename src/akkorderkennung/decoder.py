"""Template-Abgleich + HMM/Viterbi-Glättung + Bass-/Umkehrungsbestimmung."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import vocabulary as voc
from .features import Features, beat_grid, sync


@dataclass
class ChordSegment:
    start: float
    end: float
    root: int | None          # None = kein Akkord (N)
    quality: str              # Studio-Qualität oder "N"
    bass: int | None
    confidence: float = 0.0
    alternatives: list[str] = field(default_factory=list)

    @property
    def is_n(self) -> bool:
        return self.quality == "N"

    def symbol(self, tonic: int | None = None, mode: str = "major") -> str:
        if self.is_n:
            return "N.C."
        return voc.chord_symbol(self.root, self.quality, self.bass, tonic, mode)

    def mirex(self) -> str:
        if self.is_n:
            return "N"
        return voc.mirex_label(self.root, self.quality, self.bass)


@dataclass
class DecoderConfig:
    qualities: list[str] | None = None   # None = ganzes Vokabular
    subdivide: int = 2                   # Segmente pro Beat (2 = Achtel)
    self_prob: float = 0.9               # HMM: Wahrscheinlichkeit, im Akkord zu bleiben
    temperature: float = 40.0            # Schärfe der Emissions-Verteilung
    bass_root_bonus: float = 0.03        # Grundton im Bass belohnt die Grundstellung
    silence_threshold: float = 0.02      # relative RMS-Energie für N
    slash_ratio: float = 1.25            # Bass-Ton muss so viel stärker als der Grundton sein
    min_duration: float = 0.4            # kürzere Akkorde werden mit Nachbarn verschmolzen


def emission_scores(full: np.ndarray, bass: np.ndarray, chords: list[voc.ChordClass],
                    cfg: DecoderConfig) -> np.ndarray:
    """(K, T) Ähnlichkeit jedes Akkords zu jedem Segment."""
    T = np.stack([voc.chord_template(c.root, c.quality) for c in chords])     # (K,12)
    cos = T @ full                                                            # (K,T)
    pen = np.array([voc.complexity(c.quality) for c in chords])[:, None]
    roots = np.array([c.root for c in chords])
    bass_root = bass[roots, :]                                                # (K,T)
    return cos - pen + cfg.bass_root_bonus * bass_root


def _transition(K: int, p_self: float) -> np.ndarray:
    A = np.full((K, K), (1.0 - p_self) / (K - 1))
    np.fill_diagonal(A, p_self)
    return A


def _softmax(S: np.ndarray, temp: float) -> np.ndarray:
    Z = temp * (S - S.max(axis=0, keepdims=True))
    P = np.exp(Z)
    return P / P.sum(axis=0, keepdims=True)


def _decide_bass(chord: voc.ChordClass, bass_vec: np.ndarray, cfg: DecoderConfig) -> int:
    """Bass-Ton eines Abschnitts: Grundton, sonst stärkster Akkordton (Umkehrung)."""
    root = chord.root
    best = int(np.argmax(bass_vec))
    if best == root:
        return root
    if bass_vec[best] < cfg.slash_ratio * bass_vec[root]:
        return root
    if best in chord.pcs:
        return best
    # Fremder Basston (z. B. Orgelpunkt C/D): nur bei deutlicher Dominanz
    if bass_vec[best] > 2.0 * max(bass_vec[p] for p in chord.pcs):
        return best
    return root


def decode(feat: Features, cfg: DecoderConfig | None = None) -> list[ChordSegment]:
    import librosa

    cfg = cfg or DecoderConfig()
    chords = voc.all_chords(cfg.qualities)
    grid = beat_grid(feat, cfg.subdivide)
    full = sync(feat.full, grid)
    full /= np.linalg.norm(full, axis=0, keepdims=True) + 1e-9
    bass = sync(feat.bass, grid, agg=np.mean)
    energy = sync(feat.energy, grid, agg=np.mean)
    t_edges = np.r_[feat.times, feat.times[-1] + feat.hop_time][grid]

    S = emission_scores(full, bass, chords, cfg)
    P = _softmax(S, cfg.temperature)
    # Zustand N (kein Akkord) anhängen
    silent = energy < cfg.silence_threshold
    pN = np.where(silent, 0.98, 1e-4)
    P = np.vstack([P * (1 - pN), pN])
    K = P.shape[0]
    path = librosa.sequence.viterbi(P, _transition(K, cfg.self_prob))

    # Läufe gleicher Zustände bilden
    segs: list[ChordSegment] = []
    i = 0
    n = len(path)
    while i < n:
        j = i
        while j + 1 < n and path[j + 1] == path[i]:
            j += 1
        k = int(path[i])
        conf = float(P[k, i:j + 1].mean())
        if k == K - 1:
            segs.append(ChordSegment(t_edges[i], t_edges[j + 1], None, "N", None, conf))
        else:
            c = chords[k]
            segs.extend(_split_by_bass(c, bass[:, i:j + 1], t_edges[i:j + 2], conf, cfg))
            # Alternativen (Top 3) für spätere Korrektur in der Oberfläche
            mean_s = S[:, i:j + 1].mean(axis=1)
            top = [int(x) for x in np.argsort(-mean_s)[:4] if int(x) != k][:3]
            segs[-1].alternatives = [voc.chord_symbol(chords[t].root, chords[t].quality, None)
                                     for t in top]
        i = j + 1
    return merge_short(segs, cfg.min_duration)


def _split_by_bass(c: voc.ChordClass, bass: np.ndarray, edges: np.ndarray, conf: float,
                   cfg: DecoderConfig) -> list[ChordSegment]:
    """Innerhalb eines Akkords kann der Bass wechseln (C – C/E): nach Bass teilen."""
    m = bass.shape[1]
    per = [_decide_bass(c, bass[:, t], cfg) for t in range(m)]
    # Ausreißer glätten: einzelne abweichende Segmente übernehmen den Nachbarn
    for t in range(1, m - 1):
        if per[t - 1] == per[t + 1] != per[t]:
            per[t] = per[t - 1]
    whole = _decide_bass(c, bass.mean(axis=1), cfg)
    if len(set(per)) == 1 or m < 4:
        return [ChordSegment(edges[0], edges[-1], c.root, c.quality, whole, conf)]
    out: list[ChordSegment] = []
    s = 0
    for t in range(1, m + 1):
        if t == m or per[t] != per[s]:
            b = _decide_bass(c, bass[:, s:t].mean(axis=1), cfg)
            if out and out[-1].bass == b:
                out[-1].end = edges[t]
            else:
                out.append(ChordSegment(edges[s], edges[t], c.root, c.quality, b, conf))
            s = t
    return out


def merge_short(segs: list[ChordSegment], min_dur: float) -> list[ChordSegment]:
    if min_dur <= 0 or len(segs) < 2:
        return segs
    segs = [s for s in segs]
    changed = True
    while changed and len(segs) > 1:
        changed = False
        for idx, s in enumerate(segs):
            if s.end - s.start >= min_dur:
                continue
            # an den Nachbarn mit höherer Konfidenz anhängen
            prev = segs[idx - 1] if idx > 0 else None
            nxt = segs[idx + 1] if idx + 1 < len(segs) else None
            target = prev if (nxt is None or (prev is not None and prev.confidence >= nxt.confidence)) else nxt
            if target is prev:
                prev.end = s.end
            else:
                nxt.start = s.start
            del segs[idx]
            changed = True
            break
    # gleiche Nachbarn zusammenfassen
    out = [segs[0]]
    for s in segs[1:]:
        o = out[-1]
        if (o.root, o.quality, o.bass) == (s.root, s.quality, s.bass):
            o.end = s.end
        else:
            out.append(s)
    return out


def simplify(segs: list[ChordSegment]) -> list[ChordSegment]:
    out = []
    for s in segs:
        q = voc.SIMPLIFY.get(s.quality, s.quality)
        bass = s.bass
        if not s.is_n and bass is not None and bass not in voc.ChordClass(s.root, q).pcs:
            bass = s.root
        out.append(ChordSegment(s.start, s.end, s.root, q, bass, s.confidence, s.alternatives))
    return _join_equal(out)


def _join_equal(segs):
    out = []
    for s in segs:
        if out and (out[-1].root, out[-1].quality, out[-1].bass) == (s.root, s.quality, s.bass):
            out[-1].end = s.end
        else:
            out.append(s)
    return out
