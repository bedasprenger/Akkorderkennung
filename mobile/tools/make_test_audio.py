"""Test-Audios für den Vergleich Python <-> JavaScript: die Klavier-MIDIs aus den
Beispielen mit einfachem Klavier-Synth, Bass und Schlagzeug rendern."""
import sys
import mido
import numpy as np
import soundfile as sf

SR = 22050


def note(m, dur, vel, rng):
    n = int((dur + 0.6) * SR)
    t = np.arange(n) / SR
    f0 = 440 * 2 ** ((m - 69) / 12) * (1 + rng.normal(0, 0.0005))
    y = np.zeros(n)
    for h in range(1, 14):
        fh = f0 * h * np.sqrt(1 + 0.0004 * h * h)
        if fh > SR / 2.2:
            break
        y += (0.9 ** h / h) * np.sin(2 * np.pi * fh * t + rng.uniform(0, 6.28)) * np.exp(-(1.2 + 0.5 * h) * t)
    env = np.minimum(1, t / 0.004) * np.where(t < dur, 1, np.exp(-(t - dur) * 12))
    return vel / 127 * y * env


def render(mid_path, out, seconds=80, seed=1):
    rng = np.random.default_rng(seed)
    mf = mido.MidiFile(mid_path)
    y = np.zeros(int((seconds + 2) * SR))
    t = 0.0
    on = {}
    beats = []
    for msg in mf:
        t += msg.time
        if t > seconds:
            break
        if msg.type == "note_on" and msg.velocity > 0:
            on[(msg.channel, msg.note)] = (t, msg.velocity)
        elif msg.type in ("note_off", "note_on"):
            k = (msg.channel, msg.note)
            if k in on:
                t0, v = on.pop(k)
                s = note(msg.note, max(0.1, t - t0), v, rng)
                a = int(t0 * SR)
                y[a:a + len(s)] += s[: len(y) - a]
    # einfaches Schlagzeug: Kick auf jeder Viertel aus dem Tempo der MIDI-Datei (grob 1. Tempo)
    tempo = next((m.tempo for tr in mf.tracks for m in tr if m.type == "set_tempo"), 500000)
    beat = tempo / 1e6
    k = 0
    while k * beat < seconds:
        a = int(k * beat * SR)
        tt = np.arange(int(0.15 * SR)) / SR
        kick = np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 18)
        y[a:a + len(kick)] += 0.8 * kick
        if k % 2 == 1:
            sn = rng.normal(0, 1, int(0.12 * SR)) * np.exp(-np.arange(int(0.12 * SR)) / SR * 25)
            y[a:a + len(sn)] += 0.25 * sn
        hh = rng.normal(0, 1, int(0.03 * SR)) * np.exp(-np.arange(int(0.03 * SR)) / SR * 120)
        b = int((k + 0.5) * beat * SR)
        y[b:b + len(hh)] += 0.08 * hh
        k += 1
    y /= np.abs(y).max() * 1.1
    sf.write(out, y.astype(np.float32), SR)


if __name__ == "__main__":
    render(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 80)
