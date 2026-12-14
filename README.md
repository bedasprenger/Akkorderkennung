# Akkorderkennung

Erkennt Akkorde in Audiodateien (WAV, MP3, FLAC, OGG), auch erweiterte Akkorde
(7, maj7, m7, 9, 11, 13, sus, dim7, m7b5, alt) und Umkehrungen bzw. Slash-Akkorde
mit dem richtigen Basston. Ziel ist ein Windows-Übungsprogramm mit Leadsheet und
Tastaturbildern für Pianisten (später auch Android und iOS).

**Stand:** Alle vier Schritte für Windows sind umgesetzt: Erkennung, Leadsheet und Klavier-MIDI sowie das Übungsprogramm. Dazu gibt es eine **Android-App** mit demselben Funktionsumfang und derselben Erkennung: siehe [mobile/README.md](mobile/README.md), fertige APK unter [Releases → android-latest](https://github.com/bedasprenger/Akkorderkennung/releases/tag/android-latest). iOS folgt später.

## Windows-Programm

**Bauen:** Repo als ZIP herunterladen und entpacken (oder `git clone`), dann `build_exe.bat` doppelklicken. Das Skript sucht Python 3.13 (alternativ 3.12, 3.14 oder 3.15), legt `.venv` an, installiert alles aus `requirements-app.txt` inklusive PyTorch (CPU) und baut mit PyInstaller den Ordner `dist\Akkorderkennung\`. Darin startet `Akkorderkennung.exe`. Der erste Build dauert einige Minuten. Den ganzen Ordner kann man an einen beliebigen Ort kopieren.

**Ohne Build testen:** `python -m venv .venv`, `.venv\Scripts\activate`, `pip install -r requirements-app.txt`, dann `Akkorderkennung.pyw` doppelklicken oder `python Akkorderkennung.pyw`.

**Bedienung:**

| Aktion | So geht's |
|---|---|
| Song laden | 📂 Audio öffnen (MP3, WAV, FLAC, OGG, M4A). Die Erkennung läuft im Hintergrund, mit dem Modell etwa 30 Sekunden. Das Ergebnis wird gespeichert, sodass der Song beim nächsten Öffnen sofort da ist. |
| Abspielen | ▶ oder Leertaste. Mit ←/→ springst du 5 s zurück oder vor, ein Klick auf einen Takt springt dorthin. |
| Mitlesen | Groß der aktuelle Akkord mit Stufe, daneben der nächste Akkord samt Countdown, darunter die Klaviatur (blau = linke Hand, gold = rechte Hand) und die Tastennamen |
| Langsamer üben | Tempo 50 bis 100 %. Die Tonhöhe bleibt gleich, die gedehnte Fassung wird einmal im Hintergrund berechnet. |
| Loop | Shift-Klick auf einen Takt wählt ihn als Loop, ein zweiter Shift-Klick erweitert den Bereich. Alternativ geht es mit A/B während der Wiedergabe (auf Taktgrenzen gerundet). Der Schalter „an“ aktiviert den Loop. |
| Akkord korrigieren | Rechtsklick auf einen Takt. Du kannst ein Symbol eingeben (z. B. `Fmaj7/A`, `Bb9`, `N.C.`) oder eine Alternative wählen und mit ▶ anhören. Die Korrektur wird automatisch gespeichert, der alte Akkord bleibt als Alternative erhalten. |
| Taktart/Puls | Mit „Takt“ (Auto/4/4/3/4) und „Puls“ (×½/×1/×2) korrigierst du das Raster, wenn die Erkennung daneben liegt |
| Export | 📄 Leadsheet + MIDI erzeugt beides in einem Ordner und öffnet das Leadsheet im Browser (dort als PDF drucken) |
| Neu erkennen | ↻ Neu erkennen verwirft die gespeicherte Analyse, mit „Erkennung“ wählst du Modell oder Signalanalyse |

Einstellungen und gespeicherte Analysen liegen unter `%APPDATA%\Akkorderkennung`.

## Kommandozeile

### Schnellstart

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -e .
akkorderkennung song.mp3
akkorderkennung song.mp3 --format json -o song.json
akkorderkennung song.mp3 --format lab  -o song.lab
akkorderkennung song.mp3 --export ausgabe --title "Mein Song"   :: Leadsheet (.html) + Klavier-MIDI (.mid)
akkorderkennung song.json --export ausgabe                      :: aus gespeicherter (korrigierter) Analyse
```

### Leadsheet und MIDI

- **Taktraster** (`bars.py`): Die Beats werden bis zum Anfang und Ende der Aufnahme fortgesetzt, doppeltes Tempo wird erkannt (z. B. 162 statt 81 BPM), Taktart (3/4 oder 4/4) und die Eins ergeben sich aus den Akkordwechseln. Akkorde werden auf halbe Takte gerastert, weil die Grenzen des Modells um Bruchteile eines Beats schwanken. Mit `--meter 3|4` und `--tempo-factor 0.5|1|2` lässt sich das korrigieren.
- **Voicings** (`voicing.py`): dieselbe Voice-Leading-Logik wie in Piano Songwriter Studio. Linke Hand Basston plus Oktave (C2 bis E3), rechte Hand 3 bis 4 Töne um C4 bis G5.
- **Leadsheet** (`leadsheet.py`): A4 hoch, 4 Takte pro Zeile, Akkordsymbol, Stufe, Tastennamen und Mini-Tastatur (blau links, gold rechts), Zeitangabe zur Aufnahme, gleiche Zeilen als Wiederholung zusammengefasst. Drucken oder „Als PDF speichern“ über den Browser.
- **MIDI** (`midi_export.py`): Format 1, 480 TPQ, Acoustic Grand Piano, LH Velocity 85, RH 72, Akkordnamen als Marker. Die Tempo-Karte folgt den erkannten Beats, damit die Datei in einer DAW synchron zur Original-Aufnahme läuft. Ein Vorlauf-Takt reicht bis zur ersten Eins.
- **Freies Intro:** Findet der Beat-Tracker erst spät einen festen Puls (rubato gespieltes Intro), stehen die Akkorde davor taktfrei mit Zeitangaben im Abschnitt „Intro“. Der Takt beginnt beim ersten Akkordwechsel auf der Eins, nach dem die Wechsel regelmäßig bleiben. Im MIDI bekommt jeder Intro-Akkord einen eigenen Takt, dessen Tempo genau seiner Dauer in der Aufnahme entspricht.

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

## Gemini als Gegenleser (optional, nur Kommandozeile)

```bat
pip install -e .[gemini]
set GEMINI_API_KEY=dein-key
akkorderkennung song.mp3 --gemini --export ausgabe
```

Gemini (Standard `gemini-3.8-flash`, änderbar mit `--gemini-model`) bekommt die Aufnahme und die erkannte Akkordliste und liefert strukturiert zurück:

- **Formteile** (Intro, Strophe, Pre-Refrain, Refrain, Bridge, Solo, Zwischenspiel, Outro). Sie gliedern das Leadsheet und stehen als Cue-Marker im MIDI.
- **Tonart**: Sie wird nur bei mindestens 80 % Sicherheit übernommen.
- **Korrekturen** einzelner Akkorde mit Sicherheit und Begründung. Ab `--gemini-min-confidence` (Standard 0,75) ersetzt Gemini den Akkord, darunter landet der Vorschlag nur in den Alternativen. Der ursprüngliche Akkord bleibt immer als Alternative erhalten.
- Einen **Kurzkommentar** zur Harmonik, der unten auf dem Leadsheet steht.

Der Key wird aus `--gemini-key`, `GEMINI_API_KEY`/`GOOGLE_API_KEY` oder `%APPDATA%\PianoSongwriterStudio\config.json` gelesen. Ohne Key oder bei einem Fehler läuft alles ohne Prüfung weiter.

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
