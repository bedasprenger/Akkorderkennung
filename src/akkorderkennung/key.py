"""Tonart-Schätzung (Krumhansl-Kessler) aus den erkannten Akkorden und dem Chroma."""
from __future__ import annotations

import numpy as np

_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def estimate_key(chroma_mean: np.ndarray) -> tuple[int, str, float]:
    """-> (Grundton-Pitchclass, 'major'|'minor', Korrelation)."""
    best = (0, "major", -2.0)
    for mode, prof in (("major", _MAJ), ("minor", _MIN)):
        for t in range(12):
            r = float(np.corrcoef(chroma_mean, np.roll(prof, t))[0, 1])
            if r > best[2]:
                best = (t, mode, r)
    return best


KEY_NAMES_DE = {
    ("major", 0): "C-Dur", ("major", 1): "Des-Dur", ("major", 2): "D-Dur", ("major", 3): "Es-Dur",
    ("major", 4): "E-Dur", ("major", 5): "F-Dur", ("major", 6): "Fis-Dur", ("major", 7): "G-Dur",
    ("major", 8): "As-Dur", ("major", 9): "A-Dur", ("major", 10): "B-Dur", ("major", 11): "H-Dur",
    ("minor", 0): "c-Moll", ("minor", 1): "cis-Moll", ("minor", 2): "d-Moll", ("minor", 3): "es-Moll",
    ("minor", 4): "e-Moll", ("minor", 5): "f-Moll", ("minor", 6): "fis-Moll", ("minor", 7): "g-Moll",
    ("minor", 8): "gis-Moll", ("minor", 9): "a-Moll", ("minor", 10): "b-Moll", ("minor", 11): "h-Moll",
}


def key_name_de(tonic: int, mode: str) -> str:
    return KEY_NAMES_DE[(mode, tonic % 12)]
