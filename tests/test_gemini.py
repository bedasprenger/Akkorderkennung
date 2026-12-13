from akkorderkennung.decoder import ChordSegment
from akkorderkennung.gemini_review import apply_review, build_prompt, review, review_schema
from akkorderkennung.pipeline import Analysis
from akkorderkennung.sheet import export_sheet
from akkorderkennung.vocabulary import parse_symbol


def _analysis():
    segs, t = [], 0.0
    for r, q in [(9, "m"), (2, "m7"), (7, "7"), (0, "maj7")] * 4:
        segs.append(ChordSegment(t, t + 2.0, r, q, r, 0.9, ["X"]))
        t += 2.0
    return Analysis(path="song.mp3", duration=t, tempo=120.0, beats=[i * 0.5 for i in range(64)],
                    tuning_cents=0.0, tonic=0, mode="major", segments=segs, backend="ml")


FAKE = {
    "key": {"tonic": "A", "mode": "minor", "confidence": 0.9},
    "sections": [{"name": "Strophe", "start": 0, "end": 16}, {"name": "Refrain", "start": 16, "end": 32}],
    "corrections": [
        {"index": 2, "chord": "G7/B", "confidence": 0.9, "reason": "H im Bass"},
        {"index": 3, "chord": "Cmaj9", "confidence": 0.5, "reason": "None hörbar?"},
        {"index": 99, "chord": "C", "confidence": 1.0, "reason": "ungültig"},
        {"index": 1, "chord": "Quatsch", "confidence": 1.0, "reason": "unlesbar"},
    ],
    "comment": "Kreisende ii-V-I in a-Moll.",
}


def test_parse_symbol():
    assert parse_symbol("F#m7b5") == (6, "m7b5", 6)
    assert parse_symbol("Eb/G") == (3, "", 7)
    assert parse_symbol("H7") == (11, "7", 11)
    assert parse_symbol("G7(b9)") == (7, "7b9", 7)
    assert parse_symbol("N.C.") == (None, "N", None)
    assert parse_symbol("Quatsch") is None


def test_apply_review():
    a = _analysis()
    log = apply_review(a, FAKE, 0.75)
    assert (a.tonic, a.mode) == (9, "minor")
    assert a.segments[2].bass == 11 and a.segments[2].alternatives[0] == "G7"
    assert a.segments[3].quality == "maj7" and a.segments[3].alternatives[0] == "Cmaj9"
    assert [s["name"] for s in a.sections] == ["Strophe", "Refrain"]
    assert any("nicht lesbar" in x for x in log)


def test_review_with_fake_call_and_export(tmp_path):
    a = _analysis()
    calls = {}

    def fake(key, model, prompt, audio):
        calls["prompt"] = prompt
        return FAKE

    review(a, "song.mp3", "KEY", "gemini-test", call=fake)
    assert "#2" in calls["prompt"] and "Dm7" in calls["prompt"]
    html, mid = export_sheet(a, str(tmp_path), title="Test")
    text = open(html, encoding="utf-8").read()
    assert "Refrain" in text and "Kreisende" in text
    import mido
    cues = [m.text for m in mido.MidiFile(mid).tracks[0] if m.type == "cue_marker"]
    assert cues == ["Strophe", "Refrain"]


def test_schema_and_prompt():
    assert set(review_schema()["required"]) == {"key", "sections", "corrections", "comment"}
    assert "Formteile" in build_prompt(_analysis())
