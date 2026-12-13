"""Benchmark auf synthetischen Akkorden: jede Qualität auf mehreren Grundtönen,
in Grundstellung und Umkehrung, mit und ohne Verstimmung.

    python tests/benchmark_synth.py
"""
from __future__ import annotations

import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "src")]

import numpy as np  # noqa: E402

from akkorderkennung import vocabulary as voc  # noqa: E402
from akkorderkennung.pipeline import analyze  # noqa: E402
from synth import render, write_wav  # noqa: E402


def main(seed: int = 1, detune_cents: float = 0.0, backend: str = "dsp") -> None:
    rng = np.random.default_rng(seed)
    quals = list(voc.QUALITIES)
    per_q = defaultdict(lambda: [0, 0])
    confusions = Counter()
    root_ok = bass_ok = total = 0
    with tempfile.TemporaryDirectory() as td:
        for rep in range(3):
            prog = []
            for q in rng.permutation(quals):
                root = int(rng.integers(12))
                ivs = voc.QUALITIES[q]
                bass = None
                if rng.random() < 0.3:  # Umkehrung: Terz/Quinte/Septime in den Bass
                    cand = [(root + iv) % 12 for iv in ivs[1:4] if iv < 12]
                    bass = int(rng.choice(cand))
                prog.append((root, str(q), bass))
            y, truth = render(prog, bpm=float(rng.uniform(80, 130)), seed=rep)
            if detune_cents:
                import librosa
                y = librosa.effects.pitch_shift(y, sr=22050, n_steps=detune_cents / 100)
            p = Path(td) / f"b{rep}.wav"
            write_wav(str(p), y)
            a = analyze(str(p), backend=backend)
            for (t0, t1, r, q, b) in truth:
                mid = (t0 + t1) / 2
                s = next((s for s in a.segments if s.start <= mid < s.end), None)
                total += 1
                got = (s.root, s.quality, s.bass) if s else (None, "N", None)
                ok = got == (r, q, b)
                per_q[q][0] += ok
                per_q[q][1] += 1
                root_ok += got[0] == r
                bass_ok += got[2] == b
                if not ok:
                    confusions[(voc.chord_symbol(r, q, b), "N.C." if got[0] is None
                                else voc.chord_symbol(*got))] += 1
    print(f"[{backend}] Verstimmung {detune_cents:+.0f} Cent: exakt {sum(v[0] for v in per_q.values())}/{total}, "
          f"Grundton {root_ok}/{total}, Basston {bass_ok}/{total}")
    for q, (ok, n) in sorted(per_q.items(), key=lambda kv: kv[1][0] / kv[1][1]):
        if ok < n:
            print(f"  {q or 'maj':8s} {ok}/{n}")
    for (e, g), n in confusions.most_common(15):
        print(f"    {e:>10s} -> {g}")


if __name__ == "__main__":
    main(detune_cents=float(sys.argv[1]) if len(sys.argv) > 1 else 0.0,
         backend=sys.argv[2] if len(sys.argv) > 2 else "dsp")
