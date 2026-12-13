"""Audio laden (WAV/MP3), harmonischen Anteil abtrennen, Stimmung schätzen."""
from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SR = 22050


class AudioError(Exception):
    """Verständliche Fehlermeldung beim Laden."""


@dataclass
class Audio:
    y: np.ndarray            # Original (mono)
    y_harm: np.ndarray       # harmonischer Anteil (ohne Schlagzeug/Transienten)
    sr: int
    tuning: float            # Abweichung von A4=440 Hz in Bruchteilen eines Halbtons
    path: str

    @property
    def duration(self) -> float:
        return len(self.y) / self.sr


def load_audio(path: str | Path, sr: int = SR, hpss: bool = True) -> Audio:
    import librosa

    path = Path(path)
    if not path.exists():
        raise AudioError(f"Datei nicht gefunden: {path}")
    try:
        y, sr = librosa.load(str(path), sr=sr, mono=True)
    except Exception as exc:  # noqa: BLE001 – librosa/soundfile/audioread werfen viele Typen
        hint = ""
        if path.suffix.lower() in (".mp3", ".m4a", ".aac") and shutil.which("ffmpeg") is None:
            hint = " (Für MP3 wird ffmpeg benötigt, falls soundfile die Datei nicht selbst lesen kann.)"
        raise AudioError(f"Audiodatei konnte nicht gelesen werden: {path.name}: {exc}{hint}") from exc
    if y.size < sr:
        raise AudioError("Die Audiodatei ist kürzer als eine Sekunde.")
    peak = float(np.max(np.abs(y)))
    if peak < 1e-4:
        raise AudioError("Die Audiodatei ist (fast) still.")
    y = y / peak
    y_harm = librosa.effects.hpss(y, margin=2.0)[0] if hpss else y
    # in Halbton-Bruchteilen (-0.5 … 0.5); estimate_tuning mit 36 Bins würde je 1/3 Halbton umbrechen
    tuning = float(librosa.estimate_tuning(y=y_harm, sr=sr, bins_per_octave=12))
    return Audio(y=y, y_harm=y_harm, sr=sr, tuning=tuning, path=str(path))
