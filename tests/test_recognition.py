import numpy as np
import pytest

from akkorderkennung.decoder import DecoderConfig
from akkorderkennung.pipeline import analyze
from akkorderkennung import vocabulary as voc

from synth import render, write_wav


def label_at(segs, t):
    for s in segs:
        if s.start <= t < s.end:
            return s
    return None


def run(tmp_path, prog, **kw):
    y, truth = render(prog, **kw)
    p = tmp_path / "t.wav"
    write_wav(str(p), y)
    a = analyze(str(p))
    results = []
    for (t0, t1, root, q, bass) in truth:
        mid = (t0 + t1) / 2
        s = label_at(a.segments, mid)
        results.append(((root, q, bass), (s.root, s.quality, s.bass) if s else None))
    return a, results


def fmt(x):
    return "None" if x is None else voc.chord_symbol(*x)


PROGS = {
    "triads": [(0, "", None), (9, "m", None), (5, "", None), (7, "", None)],
    "sevenths": [(2, "m7", None), (7, "7", None), (0, "maj7", None), (11, "m7b5", None)],
    "extended": [(2, "m9", None), (7, "13", None), (0, "maj9", None), (9, "7b9", None)],
    "inversions": [(0, "", None), (0, "", 4), (9, "m", None), (7, "7", 2)],
}


@pytest.mark.parametrize("name", list(PROGS))
def test_progression(tmp_path, name):
    a, results = run(tmp_path, PROGS[name])
    wrong = [(fmt(e), fmt(g)) for e, g in results if e != g]
    assert not wrong, f"{name}: erwartet/erkannt {wrong}"


def test_pure_triad_not_overclassified(tmp_path):
    a, results = run(tmp_path, [(0, "", None), (7, "", None)] * 2)
    for e, g in results:
        assert g[1] == "", f"Dreiklang als {fmt(g)} erkannt"
