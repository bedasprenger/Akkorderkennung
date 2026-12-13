# Akkorderkennung

Erkennt Akkorde in Audiodateien (WAV, MP3, FLAC, OGG), auch erweiterte Akkorde
(7, maj7, m7, 9, 11, 13, sus, dim7, m7b5, alt) und Umkehrungen bzw. Slash-Akkorde
mit dem richtigen Basston. Ziel ist ein Windows-Übungsprogramm mit Leadsheet und
Tastaturbildern für Pianisten (später auch Android und iOS).

**Stand:** Schritt 1 von 4, der Erkennungs-Kern mit Kommandozeile.

## Schnellstart

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -e .
akkorderkennung song.mp3
akkorderkennung song.mp3 --format json -o song.json
akkorderkennung song.mp3 --format lab  -o song.lab
```

Optionen:

| Option | Wirkung |
|---|---|
| `--backend auto` | Standard: `ml`, wenn installiert, sonst `dsp` |
| `--backend dsp` | Signalanalyse (leicht, läuft später auch mobil) |
| `--backend ml` | Vortrainiertes Modell [lv-chordia](https://github.com/music-x-lab/ISMIR2019-Large-Vocabulary-Chord-Recognition) (ISMIR 2019, MIT), braucht `pip install -e .[ml]` |
| `--backend hybrid` | ML bestimmt Abschnitte, Grundton und Bass, die DSP-Templates die genaue Qualität |
| `--min-duration 0.4` | kürzere Akkorde werden mit den Nachbarn verschmolzen |
| `--simplify` | Ausgabe auf Dreiklänge und Septakkorde vereinfachen |
| `--triads-sevenths-only` | nur Dreiklänge und Septakkorde erkennen |

## Wie die DSP-Erkennung arbeitet

1. **Audio** (`audio.py`): Laden, Normalisieren, HPSS (nur harmonischer Anteil, Schlagzeug fällt weg), Stimmungsschätzung.
2. **Merkmale** (`features.py`): CQT mit 36 Bins pro Oktave, Halbton-Spektrum, getrennte **Voll-Chroma** (C2 bis C7) und **Bass-Chroma** (C1 bis G3, tiefe Töne stärker gewichtet), Beat-Tracking.
3. **Decoder** (`decoder.py`): Beat-synchrone Segmente (Achtel), Vergleich mit obertonhaltigen Akkord-Templates (Grundton, Terz und Septime stärker gewichtet, Komplexitäts-Malus gegen Über-Klassifizierung), HMM mit Viterbi-Glättung, danach Bassbestimmung pro Abschnitt (Umkehrung nur, wenn der Bass-Ton deutlich stärker ist als der Grundton).
4. **Tonart** (`key.py`): Krumhansl-Profile, für die tonartgerechte Schreibweise (Fis oder Ges).

Die Qualitätsnamen sind dieselben wie in Piano Songwriter Studio (`QUALITIES`), damit Voicing- und Leadsheet-Code von dort direkt weiterverwendet werden kann.

## Tests

```bat
pip install -e .[dev]
pytest
python tests\benchmark_synth.py          :: alle 31 Akkordtypen, zufällige Grundtöne und Umkehrungen
python tests\benchmark_synth.py 30       :: dasselbe, 30 Cent verstimmt
python tests\benchmark_synth.py 0 hybrid :: mit ML-Backend
```

Ergebnis auf synthetischen Akkorden (93 Akkorde, alle Typen, 30 % Umkehrungen):

| Backend | exakt | Grundton | Basston |
|---|---|---|---|
| dsp | 90 % | 91 % | 100 % |
| dsp, 30 Cent verstimmt | 78 % | 87 % | 100 % |
| ml | 26 % | 80 % | 100 % |
| hybrid | 68 % | 80 % | 100 % |

Die meisten verbleibenden DSP-Fehler sind tongleiche Akkorde (C#6 = A#m7/C#, Fm/Ab = Ab6). Synthetische Akkorde sind der Heimvorteil der Templates; das ML-Modell wurde auf echten Pop-Aufnahmen trainiert. Welches Backend in echten Songs besser ist, zeigt erst der Test mit echten Aufnahmen.

**Echte Songs (vier Suno-Stücke, Dezember 2026):** Das ML-Backend liefert deutlich ruhigere und musikalisch stimmigere Folgen (z. B. Cmaj7 · Fmaj7 · Bbmaj7 · Ebmaj7 · Abmaj7 · Dbmaj7 bei „Angels Dream“), die DSP-Analyse zerfällt in zu viele kurze Akkorde und erfindet Optionstöne (Ebmaj13, Cmaj13/A). Deshalb ist `ml` jetzt der Standard. Laufzeit für einen 3-Minuten-Song auf 4 CPU-Kernen: ml etwa 27 s, dsp etwa 13 s.
