import os
import time

import numpy as np
import pytest

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
pytest.importorskip("pygame")

from akkorderkennung.player import Player  # noqa: E402


def _wav(tmp_path, seconds=4.0):
    import soundfile as sf
    sr = 22050
    t = np.arange(int(seconds * sr)) / sr
    p = tmp_path / "a.wav"
    sf.write(str(p), 0.3 * np.sin(2 * np.pi * 220 * t), sr)
    return str(p)


def test_play_seek_loop_and_speed(tmp_path):
    pl = Player()
    if not pl.ok:
        pytest.skip(pl.error)
    pl.load(_wav(tmp_path))
    assert abs(pl.duration - 4.0) < 0.05
    pl.play(1.0)
    time.sleep(0.3)
    assert 1.2 < pl.position() < 1.6
    pl.set_loop(2.0, 2.5)
    time.sleep(0.8)
    assert 2.0 <= pl.position() < 2.5
    pl.pause()
    done = []
    pl.prepare_speed(0.5, on_done=done.append)
    for _ in range(100):
        if done:
            break
        time.sleep(0.1)
    assert done == [0.5] and pl.set_speed(0.5)
    pl.set_loop(None)
    pl.play(1.0)
    time.sleep(0.4)
    assert 1.1 < pl.position() < 1.35          # halbe Geschwindigkeit
    pl.stop()
