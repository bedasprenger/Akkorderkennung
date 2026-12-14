"""ML-Backend: vortrainiertes Ensemble aus lv-chordia (ISMIR 2019, MIT-Lizenz).

Erkennt Grundton, Akkordtyp und Basston getrennt (Chord Structure Decomposition),
mit großem Vokabular inkl. Umkehrungen. Benötigt PyTorch (optional installierbar).
"""
from __future__ import annotations

import warnings

import numpy as np

from . import vocabulary as voc
from .audio import load_audio
from .decoder import ChordSegment, DecoderConfig, merge_short, simplify
from .features import extract
from .key import estimate_key


def _ensure_h5py() -> None:
    """lv-chordia importiert h5py nur für Trainingsdaten. Für neue Python-Versionen
    (z. B. 3.15 unter Windows) gibt es teils noch kein h5py-Wheel: dann ein Platzhalter."""
    import sys
    import types
    try:
        import h5py  # noqa: F401
    except ImportError:
        stub = types.ModuleType("h5py")

        def _missing(*_a, **_k):
            raise RuntimeError("h5py wird nur zum Training von lv-chordia gebraucht.")
        stub.File = _missing
        sys.modules["h5py"] = stub


def available() -> bool:
    try:
        _ensure_h5py()
        import lv_chordia  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def analyze(path: str, cfg: DecoderConfig | None = None, do_simplify: bool = False,
            vocabulary: str = "full", hybrid: bool = True):
    from .pipeline import Analysis

    cfg = cfg or DecoderConfig()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _ensure_h5py()
        from lv_chordia import chord_recognition
        raw = chord_recognition(str(path), vocabulary)
    segs: list[ChordSegment] = []
    for r in raw:
        root, q, bass = voc.parse_harte(r["chord"])
        segs.append(ChordSegment(float(r["start_time"]), float(r["end_time"]), root, q, bass, 1.0))
    # Tempo, Beats und Tonart weiterhin aus der eigenen Analyse
    audio = load_audio(path)
    feat = extract(audio)
    if hybrid:
        segs = refine_with_dsp(segs, feat, cfg)
    segs = merge_short(segs, cfg.min_duration)
    if do_simplify:
        segs = simplify(segs)
    tonic, mode, _ = estimate_key((feat.full * feat.energy[None, :]).sum(axis=1))
    return Analysis(path=str(path), duration=audio.duration, tempo=feat.tempo,
                    beats=[float(b) for b in feat.beats], tuning_cents=100 * audio.tuning,
                    tonic=tonic, mode=mode, segments=segs, backend="hybrid" if hybrid else "ml",
                    notes=[f"lv-chordia, Vokabular '{vocabulary}'"])


# Qualitäten, die zur gleichen Grundfamilie gehören (Terz-/Quintstruktur)
_FAMILY = {
    "maj": ["", "6", "69", "add9", "maj7", "maj9", "maj13", "maj7#11", "7", "9", "13",
            "7b9", "7#9", "7#11", "7b13", "7alt", "sus4", "sus2", "7sus4", "9sus4", "aug"],
    "min": ["m", "m6", "madd9", "m7", "m9", "m11", "mmaj7", "m7b5", "dim", "dim7"],
}


def _family(q: str) -> str:
    return "min" if q in _FAMILY["min"] else "maj"


def refine_with_dsp(segs: list[ChordSegment], feat, cfg: DecoderConfig) -> list[ChordSegment]:
    """ML liefert Abschnitte, Grundton und Bass; die DSP-Templates bestimmen darin
    die genaue Qualität (Septimen, Optionstöne), beschränkt auf dieselbe Familie."""
    from .decoder import emission_scores
    out = []
    for s in segs:
        if s.is_n:
            out.append(s)
            continue
        a = int(np.searchsorted(feat.times, s.start))
        b = max(a + 1, int(np.searchsorted(feat.times, s.end)))
        full = np.median(feat.full[:, a:b], axis=1, keepdims=True)
        full /= np.linalg.norm(full) + 1e-9
        bass = feat.bass[:, a:b].mean(axis=1, keepdims=True)
        fam = _FAMILY[_family(s.quality)]
        cands = [voc.ChordClass(s.root, q) for q in fam]
        sc = emission_scores(full, bass, cands, cfg)[:, 0]
        # ML-Qualität leicht bevorzugen (sie hat den Kontext des ganzen Stücks gesehen)
        sc = sc + np.array([0.02 if c.quality == s.quality else 0.0 for c in cands])
        q = cands[int(np.argmax(sc))].quality
        bass_pc = s.bass if (s.bass is None or s.bass in voc.ChordClass(s.root, q).pcs
                             or s.bass == s.root) else s.bass
        out.append(ChordSegment(s.start, s.end, s.root, q, bass_pc, s.confidence, s.alternatives))
    return out
