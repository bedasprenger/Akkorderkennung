"""Synthetische Test-Audios: Akkorde aus obertonreichen Tönen (deterministisch)."""
from __future__ import annotations

import numpy as np

from akkorderkennung.vocabulary import QUALITIES

SR = 22050


def tone(midi: float, dur: float, sr: int = SR, n_harm: int = 10, decay: float = 2.5,
         inharm: float = 0.0004) -> np.ndarray:
    t = np.arange(int(dur * sr)) / sr
    f0 = 440.0 * 2 ** ((midi - 69) / 12)
    y = np.zeros_like(t)
    for h in range(1, n_harm + 1):
        fh = f0 * h * np.sqrt(1 + inharm * h * h)
        if fh > sr / 2:
            break
        y += (1.0 / h) * np.sin(2 * np.pi * fh * t) * np.exp(-decay * (1 + 0.3 * h) * t)
    att = np.minimum(1.0, t / 0.005)
    return y * att


def voicing(root: int, quality: str, bass: int | None = None) -> list[int]:
    """Bass in Oktave 2, rechte Hand eng ab etwa G3."""
    bass_pc = root if bass is None else bass
    notes = [36 + bass_pc % 12]
    for iv in QUALITIES[quality]:
        pc = (root + iv) % 12
        m = 55 + (pc - 55) % 12
        notes.append(m)
    return sorted(set(notes))


def render(progression: list[tuple[int, str, int | None]], bpm: float = 100.0,
           beats_per_chord: int = 4, drums: bool = True, seed: int = 0) -> tuple[np.ndarray, list]:
    """-> (Audio, [(start, end, root, quality, bass)])"""
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    total = len(progression) * beats_per_chord * beat + 1.0
    y = np.zeros(int(total * SR))
    truth = []
    for i, (root, q, bass) in enumerate(progression):
        t0 = i * beats_per_chord * beat
        notes = voicing(root, q, bass)
        for b in range(beats_per_chord):
            ts = t0 + b * beat
            s = int(ts * SR)
            for m in notes:
                vel = 1.3 if m < 48 else 0.7
                seg = vel * tone(m, beat * 1.6)
                e = min(len(y), s + len(seg))
                y[s:e] += seg[: e - s]
            if drums:  # Kick/Snare-artiges Rauschen
                n = int(0.06 * SR)
                env = np.exp(-np.arange(n) / (0.012 * SR))
                y[s:s + n] += 0.8 * rng.standard_normal(n) * env
        truth.append((t0, t0 + beats_per_chord * beat, root, q, root if bass is None else bass))
    y /= np.max(np.abs(y))
    return y.astype(np.float32), truth


def write_wav(path: str, y: np.ndarray, sr: int = SR) -> None:
    import soundfile as sf
    sf.write(path, y, sr)
