"""Gesamtablauf: Datei -> Akkordliste mit Tonart und Tempo."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .audio import load_audio
from .decoder import ChordSegment, DecoderConfig, decode, simplify
from .features import extract
from .key import estimate_key, key_name_de


@dataclass
class Analysis:
    path: str
    duration: float
    tempo: float
    beats: list[float]
    tuning_cents: float
    tonic: int
    mode: str
    segments: list[ChordSegment]
    backend: str = "dsp"
    notes: list[str] = field(default_factory=list)
    sections: list[dict] = field(default_factory=list)   # [{"name", "start", "end"}], z. B. von Gemini
    gemini_log: list[str] = field(default_factory=list)

    @property
    def key_name(self) -> str:
        return key_name_de(self.tonic, self.mode)


def analyze(path: str, backend: str = "dsp", cfg: DecoderConfig | None = None,
            do_simplify: bool = False) -> Analysis:
    if backend != "dsp":
        from . import ml_backend
        return ml_backend.analyze(path, cfg=cfg, do_simplify=do_simplify,
                                  hybrid=(backend == "hybrid"))
    audio = load_audio(path)
    feat = extract(audio)
    segs = decode(feat, cfg)
    if do_simplify:
        segs = simplify(segs)
    w = feat.energy[None, :]
    tonic, mode, _ = estimate_key((feat.full * w).sum(axis=1))
    return Analysis(path=str(path), duration=audio.duration, tempo=feat.tempo,
                    beats=[float(b) for b in feat.beats], tuning_cents=100 * audio.tuning,
                    tonic=tonic, mode=mode, segments=segs, backend="dsp")
