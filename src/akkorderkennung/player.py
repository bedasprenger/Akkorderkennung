"""Wiedergabe für das Übungsprogramm: Abspielen ab Position, Loop A–B und
langsameres Tempo ohne Tonhöhenänderung (Phase-Vocoder, im Hintergrund berechnet).

Positionen sind immer in Sekunden der Original-Aufnahme angegeben.
"""
from __future__ import annotations

import threading
import time

import numpy as np

SR = 44100


def load_stereo(path: str) -> np.ndarray:
    """-> float32-Array (N, 2) mit 44,1 kHz."""
    import librosa
    y, _ = librosa.load(path, sr=SR, mono=False)
    if y.ndim == 1:
        y = np.stack([y, y])
    peak = float(np.max(np.abs(y))) or 1.0
    return np.ascontiguousarray((y / max(peak, 1.0)).T.astype(np.float32))


def stretch(data: np.ndarray, speed: float) -> np.ndarray:
    """Tempo ändern, Tonhöhe bleibt (speed < 1 = langsamer)."""
    import librosa
    chans = [librosa.effects.time_stretch(np.ascontiguousarray(data[:, c]), rate=speed)
             for c in range(data.shape[1])]
    n = min(len(c) for c in chans)
    return np.ascontiguousarray(np.stack([c[:n] for c in chans], axis=1))


class Player:
    def __init__(self):
        self.ok = False
        self.error = ""
        self.data: np.ndarray | None = None
        self.duration = 0.0
        self.speed = 1.0
        self._buffers: dict[float, np.ndarray] = {}
        self._pending: set[float] = set()
        self._lock = threading.Lock()
        self.loop: tuple[float, float] | None = None
        self.playing = False
        self._pos = 0.0          # Position (Original-Sekunden), wenn nicht spielend
        self._t0 = 0.0           # monotonic beim Start
        self._start = 0.0        # Startposition (Original-Sekunden)
        self._channel = None
        self.volume = 1.0
        try:
            import pygame
            pygame.mixer.pre_init(SR, -16, 2, 1024)
            pygame.mixer.init()
            pygame.mixer.set_num_channels(32)
            pygame.mixer.set_reserved(1)
            self._pg = pygame
            self.ok = True
        except Exception as exc:  # noqa: BLE001 – kein Audiogerät, pygame fehlt
            self._pg = None
            self.error = f"Audio nicht verfügbar: {exc}"

    # ---------------------------------------------------------------- Daten
    def load(self, path: str) -> None:
        self.stop()
        self.data = load_stereo(path)
        self.duration = len(self.data) / SR
        with self._lock:
            self._buffers = {1.0: self.data}
        self._pos = 0.0
        self.loop = None

    def buffer_ready(self, speed: float) -> bool:
        return speed in self._buffers

    def prepare_speed(self, speed: float, on_done=None) -> None:
        """Zeitgedehnte Version im Hintergrund berechnen (einige Sekunden)."""
        speed = round(speed, 2)
        if self.data is None or speed in self._buffers or speed in self._pending:
            if on_done and speed in self._buffers:
                on_done(speed)
            return
        self._pending.add(speed)

        def work():
            buf = stretch(self.data, speed)
            with self._lock:
                self._buffers[speed] = buf
            self._pending.discard(speed)
            if on_done:
                on_done(speed)
        threading.Thread(target=work, daemon=True).start()

    def set_speed(self, speed: float) -> bool:
        """Tempo umschalten; False, wenn die Version noch berechnet wird."""
        speed = round(speed, 2)
        if speed not in self._buffers:
            return False
        was = self.playing
        pos = self.position()
        self.pause()
        self.speed = speed
        self._pos = pos
        if was:
            self.play()
        return True

    # ---------------------------------------------------------------- Transport
    def _sound(self, a: float, b: float):
        buf = self._buffers[self.speed]
        i0 = int(a / self.speed * SR)
        i1 = int(b / self.speed * SR)
        chunk = buf[max(0, i0):max(i0 + 1, min(len(buf), i1))]
        pcm = np.ascontiguousarray((np.clip(chunk, -1, 1) * 32000).astype(np.int16))
        return self._pg.sndarray.make_sound(pcm)

    def play(self, pos: float | None = None) -> None:
        if self.data is None:
            return
        if pos is not None:
            self._pos = pos
        if self.ok:
            self._stop_channel()
        start = min(max(0.0, self._pos), self.duration)
        if self.loop and not (self.loop[0] <= start < self.loop[1]):
            start = self.loop[0]
        self._start = start
        if self.ok:
            ch = self._pg.mixer.Channel(0)
            ch.set_volume(self.volume)
            if self.loop:
                a, b = self.loop
                if start > a + 0.05:      # erst bis zum Loop-Ende, dann Schleife
                    ch.play(self._sound(start, b))
                    ch.queue(self._sound(a, b))
                    self._loop_queue = (a, b)
                else:
                    ch.play(self._sound(a, b), loops=-1)
                    self._loop_queue = None
            else:
                ch.play(self._sound(start, self.duration))
            self._channel = ch
        self._t0 = time.monotonic()
        self.playing = True

    def pause(self) -> None:
        if self.playing:
            self._pos = self.position()
        self._stop_channel()
        self.playing = False

    def stop(self) -> None:
        self.pause()
        self._pos = self.loop[0] if self.loop else 0.0

    def seek(self, pos: float) -> None:
        pos = min(max(0.0, pos), self.duration)
        if self.playing:
            self.play(pos)
        else:
            self._pos = pos

    def set_loop(self, a: float | None, b: float | None = None) -> None:
        self.loop = (a, b) if a is not None and b is not None and b - a > 0.2 else None
        if self.playing:
            self.play(self.position())

    def _stop_channel(self) -> None:
        if self._channel is not None:
            try:
                self._channel.stop()
            except Exception:  # noqa: BLE001
                pass
            self._channel = None

    def position(self) -> float:
        if not self.playing:
            return self._pos
        elapsed = (time.monotonic() - self._t0) * self.speed     # in Original-Sekunden
        p = self._start + elapsed
        if self.loop:
            a, b = self.loop
            if p >= b:
                p = a + (p - b) % (b - a)
            return p
        if p >= self.duration:
            self.playing = False
            self._pos = 0.0
            return self.duration
        return p

    # Wiedergabe in der Queue nachschieben (Loop nach Teilstart)
    def tick(self) -> None:
        q = getattr(self, "_loop_queue", None)
        if self.ok and self.playing and q and self._channel is not None:
            if self._channel.get_queue() is None:
                self._channel.queue(self._sound(*q))


class ChordSynth:
    """Kurzer E-Piano-Klang zum Anhören eines Voicings (wie in Piano Songwriter Studio)."""

    def __init__(self, player: Player):
        self.player = player
        self.cache: dict[int, object] = {}

    def _render(self, midi: int):
        f = 440.0 * 2 ** ((midi - 69) / 12.0)
        t = np.arange(int(SR * 2.2)) / SR
        index = 1.5 * np.exp(-t * 7.0) + 0.22
        wave = np.sin(2 * np.pi * f * t + index * np.sin(2 * np.pi * f * t))
        wave += 0.12 * (2 / np.pi) * np.arcsin(np.sin(2 * np.pi * f * t))
        env = np.minimum(1.0, t / 0.006) * np.exp(-t * (0.9 + f / 900.0))
        wave = np.convolve(wave * env, [0.25, 0.5, 0.25], mode="same")
        wave[-int(SR * 0.06):] *= np.linspace(1, 0, int(SR * 0.06))
        mono = (wave * 0.16 * 32767).astype(np.int16)
        return self.player._pg.sndarray.make_sound(np.ascontiguousarray(np.column_stack([mono, mono])))

    def play(self, notes) -> None:
        if not self.player.ok:
            return
        for n in notes:
            snd = self.cache.get(n)
            if snd is None:
                snd = self.cache[n] = self._render(n)
            ch = snd.play()
            if ch is not None:
                ch.set_volume(0.8)
