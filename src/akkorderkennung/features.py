"""CQT, Voll- und Bass-Chroma, Beat-Raster."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .audio import Audio

HOP = 512
BPO = 36                 # 3 Bins pro Halbton
FMIN_MIDI = 24           # C1
N_OCTAVES = 7            # C1 … B7
BASS_HIGH_MIDI = 55      # Bass-Chroma: C1 … G3
FULL_LOW_MIDI = 36       # Voll-Chroma: C2 …
FULL_HIGH_MIDI = 96      # … C7


@dataclass
class Features:
    times: np.ndarray        # Zeitpunkt jedes Frames (s)
    full: np.ndarray         # (12, T) Voll-Chroma, L2-normiert pro Frame
    bass: np.ndarray         # (12, T) Bass-Chroma, L1-normiert pro Frame
    energy: np.ndarray       # (T,) RMS des Originals, relativ zum Maximum
    beats: np.ndarray        # Beat-Zeitpunkte (s)
    tempo: float
    hop_time: float


def _semitone_pitch(C: np.ndarray) -> np.ndarray:
    """CQT (BPO=36, fmin eine Drittel-Halbtonstufe tiefer) -> Halbtonspektrum.

    Je drei Bins [-1/3, 0, +1/3] gehören zu einem Halbton; das Maximum toleriert
    leichte Verstimmung und Vibrato.
    """
    n_semi = C.shape[0] // 3
    R = C[: n_semi * 3].reshape(n_semi, 3, -1)
    return R[:, 1] + 0.5 * np.minimum(R[:, 0], R[:, 2])


def _fold(P: np.ndarray, lo: int, hi: int, weights: np.ndarray | None = None) -> np.ndarray:
    chroma = np.zeros((12, P.shape[1]))
    for m in range(lo, hi + 1):
        i = m - FMIN_MIDI
        if 0 <= i < P.shape[0]:
            w = 1.0 if weights is None else weights[m - lo]
            chroma[m % 12] += w * P[i]
    return chroma


def extract(audio: Audio) -> Features:
    import librosa

    y, sr = audio.y_harm, audio.sr
    C = np.abs(librosa.cqt(y, sr=sr, hop_length=HOP, fmin=librosa.midi_to_hz(FMIN_MIDI - 1.0 / 3.0),
                           n_bins=BPO * N_OCTAVES, bins_per_octave=BPO,
                           tuning=audio.tuning * BPO / 12))
    # Log-Kompression dämpft dominante Einzeltöne und Obertöne
    P = np.log1p(100.0 * _semitone_pitch(C) / (C.max() + 1e-9))
    # Pro Frame leises Grundrauschen abziehen (spektrale Aufhellung)
    P = np.maximum(P - np.median(P, axis=0, keepdims=True), 0.0)

    full = _fold(P, FULL_LOW_MIDI, FULL_HIGH_MIDI)
    full /= np.linalg.norm(full, axis=0, keepdims=True) + 1e-9

    # Bass: tiefere Töne stärker gewichten, damit der tiefste Ton dominiert
    bw = np.linspace(1.0, 0.35, BASS_HIGH_MIDI - FMIN_MIDI + 1)
    bass = _fold(P, FMIN_MIDI, BASS_HIGH_MIDI, bw)
    bass /= bass.sum(axis=0, keepdims=True) + 1e-9

    rms = librosa.feature.rms(y=audio.y, hop_length=HOP)[0]
    n = min(full.shape[1], rms.size)
    full, bass, rms = full[:, :n], bass[:, :n], rms[:n]
    energy = rms / (rms.max() + 1e-9)

    tempo, beat_frames = librosa.beat.beat_track(y=audio.y, sr=sr, hop_length=HOP, units="frames")
    tempo = float(np.atleast_1d(tempo)[0])
    times = librosa.frames_to_time(np.arange(n), sr=sr, hop_length=HOP)
    beats = librosa.frames_to_time(beat_frames, sr=sr, hop_length=HOP)
    return Features(times=times, full=full, bass=bass, energy=energy, beats=beats,
                    tempo=tempo, hop_time=HOP / sr)


def beat_grid(feat: Features, subdivide: int = 2) -> np.ndarray:
    """Segmentgrenzen in Frames: Beats, optional unterteilt (Achtel), inkl. Anfang/Ende."""
    n = feat.full.shape[1]
    b = np.round(feat.beats / feat.hop_time).astype(int)
    b = b[(b > 0) & (b < n)]
    if b.size < 2:  # kein brauchbarer Beat: festes Raster von 0,25 s
        step = max(1, int(round(0.25 / feat.hop_time)))
        return np.unique(np.r_[np.arange(0, n, step), n])
    pts = [b]
    if subdivide > 1:
        for k in range(1, subdivide):
            pts.append(np.round(b[:-1] + (b[1:] - b[:-1]) * k / subdivide).astype(int))
    # vor dem ersten und nach dem letzten Beat mit mittlerem Abstand auffüllen
    step = int(np.median(np.diff(b))) // max(1, subdivide) or 1
    head = np.arange(b[0] - step, 0, -step)
    tail = np.arange(b[-1] + step, n, step)
    grid = np.unique(np.r_[0, head, np.concatenate(pts), tail, n])
    return grid


def sync(X: np.ndarray, grid: np.ndarray, agg=np.median) -> np.ndarray:
    out = np.zeros((X.shape[0], len(grid) - 1)) if X.ndim == 2 else np.zeros(len(grid) - 1)
    for i in range(len(grid) - 1):
        a, b = grid[i], max(grid[i] + 1, grid[i + 1])
        out[..., i] = agg(X[..., a:b], axis=-1)
    return out
