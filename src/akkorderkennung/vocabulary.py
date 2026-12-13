"""Akkord-Vokabular: Qualitäten, Templates, Benennung (Studio-kompatibel und MIREX).

Die Qualitätsnamen entsprechen denen aus Piano Songwriter Studio (QUALITIES),
damit Voicing- und Leadsheet-Code dort direkt weiterverwendet werden kann.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

NOTE_NAMES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTE_NAMES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
MAJOR_SCALE = [0, 2, 4, 5, 7, 9, 11]
MINOR_SCALE = [0, 2, 3, 5, 7, 8, 10]

# Intervalle in Halbtönen über dem Grundton (>12 = Erweiterung), wie in Piano Songwriter Studio.
QUALITIES: dict[str, list[int]] = {
    "":        [0, 4, 7],
    "m":       [0, 3, 7],
    "dim":     [0, 3, 6],
    "aug":     [0, 4, 8],
    "sus2":    [0, 2, 7],
    "sus4":    [0, 5, 7],
    "add9":    [0, 4, 7, 14],
    "madd9":   [0, 3, 7, 14],
    "6":       [0, 4, 7, 9],
    "m6":      [0, 3, 7, 9],
    "69":      [0, 4, 7, 9, 14],
    "maj7":    [0, 4, 7, 11],
    "maj9":    [0, 4, 7, 11, 14],
    "maj13":   [0, 4, 11, 14, 21],
    "maj7#11": [0, 4, 7, 11, 18],
    "mmaj7":   [0, 3, 7, 11],
    "7":       [0, 4, 7, 10],
    "9":       [0, 4, 7, 10, 14],
    "13":      [0, 4, 10, 14, 21],
    "7sus4":   [0, 5, 7, 10],
    "9sus4":   [0, 5, 10, 14],
    "7b9":     [0, 4, 7, 10, 13],
    "7#9":     [0, 4, 7, 10, 15],
    "7#11":    [0, 4, 10, 18],
    "7b13":    [0, 4, 10, 20],
    "7alt":    [0, 4, 10, 13, 20],
    "m7":      [0, 3, 7, 10],
    "m9":      [0, 3, 7, 10, 14],
    "m11":     [0, 3, 7, 10, 14, 17],
    "m7b5":    [0, 3, 6, 10],
    "dim7":    [0, 3, 6, 9],
}

# Einfachere Ersatz-Qualität für --simplify (Dreiklang/Septakkord)
SIMPLIFY: dict[str, str] = {
    "add9": "", "madd9": "m", "6": "", "m6": "m", "69": "",
    "maj9": "maj7", "maj13": "maj7", "maj7#11": "maj7", "mmaj7": "m",
    "9": "7", "13": "7", "9sus4": "7sus4", "7b9": "7", "7#9": "7", "7#11": "7",
    "7b13": "7", "7alt": "7", "m9": "m7", "m11": "m7",
}

# MIREX/Harte-Notation (Isophonics) für .lab-Export
MIREX: dict[str, str] = {
    "": "maj", "m": "min", "dim": "dim", "aug": "aug", "sus2": "sus2", "sus4": "sus4",
    "add9": "maj(9)", "madd9": "min(9)", "6": "maj6", "m6": "min6", "69": "maj6(9)",
    "maj7": "maj7", "maj9": "maj9", "maj13": "maj13", "maj7#11": "maj7(#11)",
    "mmaj7": "minmaj7", "7": "7", "9": "9", "13": "13", "7sus4": "sus4(b7)",
    "9sus4": "sus4(b7,9)", "7b9": "7(b9)", "7#9": "7(#9)", "7#11": "7(#11)",
    "7b13": "7(b13)", "7alt": "7(b9,b13)", "m7": "min7", "m9": "min9", "m11": "min11",
    "m7b5": "hdim7", "dim7": "dim7",
}

# Intervall (mod 12) -> Stufenname für Slash-Bass in MIREX-Notation
_DEGREE = {0: "1", 1: "b2", 2: "2", 3: "b3", 4: "3", 5: "4", 6: "b5", 7: "5",
           8: "b6", 9: "6", 10: "b7", 11: "7"}

def _tone_weight(interval: int, index: int) -> float:
    """Grundton, Terz und Septime stärker gewichten als Quinte und Optionstöne."""
    if interval == 0:
        return 1.0
    if interval > 12:          # Erweiterung 9/11/13
        return 0.6
    if interval in (3, 4):     # Terz
        return 0.95
    if interval in (10, 11):   # Septime
        return 0.85
    if interval in (7,):       # reine Quinte
        return 0.7
    return 0.8                 # sus-Töne, verminderte/übermäßige Quinte, Sexte


# A-priori-Malus je Qualität (größer = seltener). Verhindert Über-Klassifizierung.
_COMPLEXITY = {
    "": 0.0, "m": 0.0, "7": 0.015, "maj7": 0.02, "m7": 0.015,
    "sus4": 0.03, "sus2": 0.035, "dim": 0.04, "aug": 0.05, "6": 0.035, "m6": 0.04,
    "add9": 0.035, "madd9": 0.04, "7sus4": 0.035, "m7b5": 0.035, "dim7": 0.04, "mmaj7": 0.05,
}
_DEFAULT_COMPLEXITY = 0.035


@dataclass(frozen=True)
class ChordClass:
    root: int          # Pitchclass 0..11
    quality: str       # Schlüssel aus QUALITIES

    @property
    def pcs(self) -> frozenset[int]:
        return frozenset((self.root + iv) % 12 for iv in QUALITIES[self.quality])


def harmonic_profile(n_harmonics: int = 6, decay: float = 0.6) -> np.ndarray:
    """Chroma-Beitrag eines einzelnen Tons inkl. Obertönen (relativ zum Ton, 12 Werte).

    Damit passen die Templates zum gemessenen Chroma: Ein reiner C-Dur-Dreiklang
    erzeugt über die 3. und 5. Harmonische G und E, über die 9. aber kaum D – der
    Abgleich gegen obertonhaltige Templates stuft ihn deshalb nicht als Cmaj9 ein.
    """
    prof = np.zeros(12)
    for h in range(1, n_harmonics + 1):
        semis = int(round(12 * np.log2(h))) % 12
        prof[semis] += decay ** (h - 1)
    return prof


_HARM = harmonic_profile()


def chord_template(root: int, quality: str, harmonics: bool = True) -> np.ndarray:
    t = np.zeros(12)
    for i, iv in enumerate(QUALITIES[quality]):
        pc = (root + iv) % 12
        w = _tone_weight(iv, i)
        if harmonics:
            t += w * np.roll(_HARM, pc)
        else:
            t[pc] += w
    return t / np.linalg.norm(t)


def complexity(quality: str) -> float:
    return _COMPLEXITY.get(quality, _DEFAULT_COMPLEXITY)


def all_chords(qualities: list[str] | None = None) -> list[ChordClass]:
    qs = qualities if qualities is not None else list(QUALITIES)
    return [ChordClass(r, q) for q in qs for r in range(12)]


# --------------------------------------------------------------------------
# Benennung
# --------------------------------------------------------------------------
def use_flats(tonic: int, mode: str) -> bool:
    if mode == "major":
        return tonic in (5, 10, 3, 8, 1)
    return tonic in (2, 7, 0, 5, 10, 3)


def spell_pc(pc: int, tonic: int | None = None, mode: str = "major") -> str:
    """Tonartgerechte Schreibweise (wie spell_pc in Piano Songwriter Studio)."""
    pc %= 12
    if tonic is None or NOTE_NAMES_SHARP[pc] == NOTE_NAMES_FLAT[pc]:
        return NOTE_NAMES_SHARP[pc]
    iv = (pc - tonic) % 12
    scale = MAJOR_SCALE if mode == "major" else MINOR_SCALE
    if iv in scale:
        return (NOTE_NAMES_FLAT if use_flats(tonic, mode) else NOTE_NAMES_SHARP)[pc]
    if iv in (1, 3, 8, 10):
        return NOTE_NAMES_FLAT[pc]
    return NOTE_NAMES_SHARP[pc]


def chord_symbol(root: int, quality: str, bass: int | None,
                 tonic: int | None = None, mode: str = "major") -> str:
    if quality == "N":
        return "N.C."
    sym = spell_pc(root, tonic, mode) + quality
    if bass is not None and bass % 12 != root % 12:
        sym += "/" + spell_pc(bass, tonic, mode)
    return sym


def mirex_label(root: int, quality: str, bass: int | None) -> str:
    if quality == "N":
        return "N"
    lab = f"{NOTE_NAMES_SHARP[root % 12]}:{MIREX[quality]}"
    if bass is not None and bass % 12 != root % 12:
        lab += "/" + _DEGREE[(bass - root) % 12]
    return lab


# --------------------------------------------------------------------------
# Harte-/MIREX-Labels einlesen (z. B. aus dem ML-Backend): "C:maj7/3", "G:7(b9)"
# --------------------------------------------------------------------------
_HARTE_SHORT = {
    "maj": ["1", "3", "5"], "min": ["1", "b3", "5"], "dim": ["1", "b3", "b5"], "aug": ["1", "3", "#5"],
    "maj7": ["1", "3", "5", "7"], "min7": ["1", "b3", "5", "b7"], "7": ["1", "3", "5", "b7"],
    "dim7": ["1", "b3", "b5", "bb7"], "hdim7": ["1", "b3", "b5", "b7"], "minmaj7": ["1", "b3", "5", "7"],
    "maj6": ["1", "3", "5", "6"], "min6": ["1", "b3", "5", "6"], "9": ["1", "3", "5", "b7", "9"],
    "maj9": ["1", "3", "5", "7", "9"], "min9": ["1", "b3", "5", "b7", "9"],
    "11": ["1", "3", "5", "b7", "9", "11"], "min11": ["1", "b3", "5", "b7", "9", "11"],
    "13": ["1", "3", "5", "b7", "9", "11", "13"], "maj13": ["1", "3", "5", "7", "9", "11", "13"],
    "min13": ["1", "b3", "5", "b7", "9", "11", "13"], "sus2": ["1", "2", "5"], "sus4": ["1", "4", "5"],
    "5": ["1", "5"], "1": ["1"], "": [],
}
_DEG_SEMI = {"1": 0, "2": 2, "3": 4, "4": 5, "5": 7, "6": 9, "7": 11, "9": 14, "11": 17, "13": 21}


def _degree_semitones(d: str) -> int:
    d = str(d)
    acc = 0
    while d and d[0] in "b#":
        acc += -1 if d[0] == "b" else 1
        d = d[1:]
    return _DEG_SEMI[d] + acc


def parse_harte(label: str) -> tuple[int | None, str, int | None]:
    """-> (root, Studio-Qualität, bass). 'N'/'X' -> (None, 'N', None)."""
    label = label.strip()
    if label in ("N", "X", ""):
        return None, "N", None
    root_s, _, rest = label.partition(":")
    root = _parse_note(root_s)
    rest = rest or "maj"
    bass_deg = None
    if "/" in rest:
        rest, bass_deg = rest.split("/", 1)
    short, _, paren = rest.partition("(")
    if short == "" and paren:
        degs: list = []
    else:
        degs = list(_HARTE_SHORT.get(short, _HARTE_SHORT["maj"]))
    semis = {_degree_semitones(d) for d in degs}
    if paren:
        for item in paren.rstrip(")").split(","):
            item = item.strip()
            if not item:
                continue
            if item.startswith("*"):
                semis.discard(_degree_semitones(item[1:]))
            else:
                semis.add(_degree_semitones(item))
    semis.add(0)
    quality = closest_quality({s % 12 for s in semis}, has_seventh=bool(semis & {10, 11}))
    bass = root if bass_deg is None else (root + _degree_semitones(bass_deg)) % 12
    return root, quality, bass


def _parse_note(s: str) -> int:
    pc = NOTE_NAMES_SHARP.index(s[0].upper())
    for ch in s[1:]:
        pc += 1 if ch == "#" else -1 if ch == "b" else 0
    return pc % 12


def closest_quality(ivs: set[int], has_seventh: bool = False) -> str:
    """Studio-Qualität mit der ähnlichsten Intervallmenge (exakt, sonst Jaccard)."""
    best, best_score = "", -1.0
    for q, lst in QUALITIES.items():
        qs = {iv % 12 for iv in lst}
        if qs == ivs:
            return q
        # Quinte darf in Templates fehlen (13, 7#11 …)
        score = len(qs & ivs) / len(qs | ivs) - 0.01 * len(qs)
        if (7 in ivs) != (7 in qs):
            score += 0.05 if 7 in ivs else 0.0
        if score > best_score:
            best, best_score = q, score
    return best


# --------------------------------------------------------------------------
# Akkordsymbole einlesen ("Cmaj7", "F#m7b5", "Eb/G", "G7(b9)") – wie in Piano Songwriter Studio
# --------------------------------------------------------------------------
QUALITY_ALIASES = {
    "maj": "", "major": "", "M": "", "min": "m", "mi": "m", "-": "m",
    "M7": "maj7", "Maj7": "maj7", "Δ": "maj7", "Δ7": "maj7", "j7": "maj7", "ma7": "maj7",
    "M9": "maj9", "Maj9": "maj9", "Δ9": "maj9", "ma9": "maj9", "M13": "maj13", "Maj13": "maj13",
    "min7": "m7", "mi7": "m7", "-7": "m7", "min9": "m9", "-9": "m9", "min11": "m11",
    "ø": "m7b5", "ø7": "m7b5", "m7(b5)": "m7b5", "-7b5": "m7b5", "half-dim": "m7b5",
    "°": "dim", "o": "dim", "°7": "dim7", "o7": "dim7",
    "+": "aug", "sus": "sus4", "7sus": "7sus4", "9sus": "9sus4",
    "add2": "add9", "2": "add9", "madd2": "madd9", "m(add9)": "madd9", "(add9)": "add9",
    "6/9": "69", "6add9": "69", "m(maj7)": "mmaj7", "mM7": "mmaj7",
    "7(b9)": "7b9", "7(#9)": "7#9", "7(b13)": "7b13", "7(#11)": "7#11",
    "11": "9sus4", "13sus": "9sus4", "13sus4": "9sus4", "7b9b13": "7alt", "7#9b13": "7alt", "alt": "7alt",
    "maj7(#11)": "maj7#11", "m7(11)": "m11", "dom7": "7", "5": "", "N.C.": "N",
}


def parse_symbol(symbol: str) -> tuple[int | None, str, int | None] | None:
    """'Cmaj7', 'F#m7b5', 'Eb/G', 'H7' -> (root, Qualität, bass); 'N.C.' -> (None, 'N', None)."""
    import re
    if not isinstance(symbol, str):
        return None
    s = symbol.strip().replace("♭", "b").replace("♯", "#").replace(" ", "")
    if s.upper() in ("N", "N.C.", "NC", "X"):
        return None, "N", None
    m = re.match(r"^([A-Ha-h])([#b]?)(.*?)(?:/([A-Ha-h][#b]?))?$", s)
    if not m:
        return None
    letter = "B" if m.group(1).upper() == "H" else m.group(1).upper()
    root = _parse_note(letter + m.group(2))
    bass = _parse_note(("B" if m.group(4)[0].upper() == "H" else m.group(4)[0].upper()) + m.group(4)[1:]) \
        if m.group(4) else root
    q = m.group(3) or ""
    for cand in (q, q.replace("(", "").replace(")", "").replace(",", "")):
        if cand in QUALITIES:
            return root, cand, bass
        if cand in QUALITY_ALIASES:
            return root, QUALITY_ALIASES[cand], bass
    return None
