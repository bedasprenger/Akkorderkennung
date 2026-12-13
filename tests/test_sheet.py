import mido

from akkorderkennung.bars import build_bars
from akkorderkennung.decoder import ChordSegment
from akkorderkennung.leadsheet import build_leadsheet_html, roman
from akkorderkennung.midi_export import export_midi
from akkorderkennung.voicing import voice_bars


def _segs():
    # 120 BPM, ein Akkord pro Takt (2 s), Wechsel leicht verfrüht wie beim ML-Modell
    prog = [(0, "maj7", 0), (5, "maj7", 5), (9, "m7", 9), (7, "7", 11)]
    segs, t = [], 0.0
    for r, q, b in prog * 2:
        segs.append(ChordSegment(max(0.0, t - 0.2), t + 1.8, r, q, b, 1.0))
        t += 2.0
    return segs, [i * 0.5 for i in range(32)], 16.0


def test_bars_one_chord_per_bar():
    segs, beats, dur = _segs()
    g = build_bars(segs, beats, dur)
    assert g.meter == 4
    assert [len(b.chords) for b in g.bars] == [1] * 8
    assert g.bars[3].chords[0].bass == 11          # G7/B


def test_voicing_ranges_and_midi(tmp_path):
    segs, beats, dur = _segs()
    g = build_bars(segs, beats, dur)
    voice_bars(g)
    for b in g.bars:
        ch = b.chords[0]
        assert 36 <= ch.lh[0] <= 55 and ch.lh[0] % 12 == ch.bass
        assert all(57 <= n <= 79 for n in ch.rh)
    p = tmp_path / "x.mid"
    export_midi(g, str(p), "Test", 0, "major")
    m = mido.MidiFile(str(p))
    assert m.ticks_per_beat == 480 and len(m.tracks) == 2
    assert abs(m.length - 16.0) < 0.6                # synchron zur Aufnahme
    html = build_leadsheet_html(g, "Test", 0, "major")
    assert "Cmaj7" in html and "@page" in html


def test_roman_minor():
    assert roman(7, "7", 7, 9, "minor") == "VII7"
    assert roman(4, "7", 4, 9, "minor") == "V7"
    assert roman(0, "", 4, 0) == "I/3"


def test_free_intro_kept_out_of_bars():
    # 20 s freies Intro (keine Beats), danach 120 BPM mit einem Akkord pro Takt
    segs = [ChordSegment(0.0, 8.0, 9, "m", 9, 1.0), ChordSegment(8.0, 20.0, 2, "m", 2, 1.0)]
    t = 20.0
    for r, q in [(9, "m"), (2, "m"), (4, "7"), (9, "m")]:
        segs.append(ChordSegment(t, t + 2.0, r, q, r, 1.0))
        t += 2.0
    beats = [16.0 + i * 0.5 for i in range(24)]      # Puls schon 4 s vor dem Takt erkannt
    g = build_bars(segs, beats, t)
    assert g.free_intro and g.bars[0].start == 20.0
    assert [fc.chord.root for fc in g.intro] == [9, 2]
    voice_bars(g)
    import mido as _m  # noqa: F401
