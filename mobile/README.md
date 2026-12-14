# Akkorderkennung für Android

Dieselbe Übungs-App wie unter Windows, als APK fürs Handy. Die Erkennung läuft komplett auf dem Gerät, ohne Internet und ohne Server.

## Installieren

1. Auf dem Handy die Release-Seite öffnen: <https://github.com/bedasprenger/Akkorderkennung/releases/tag/android-latest>
2. `Akkorderkennung.apk` antippen und herunterladen.
3. Die Datei öffnen. Android fragt beim ersten Mal, ob der Browser (bzw. „Dateien“) Apps installieren darf: erlauben, dann „Installieren“.

Eine neue Version installiert man genauso, über die alte drüber. Gespeicherte Songs und Korrekturen bleiben erhalten.

Die APK wird bei jeder Änderung im Ordner `mobile/` automatisch von GitHub gebaut (Workflow `.github/workflows/android.yml`) und als Release `android-latest` veröffentlicht. Selbst bauen ist nicht nötig.

## Bedienung

| Aktion | So geht's |
|---|---|
| Song laden | 📂 Song öffnen (MP3, WAV, M4A, OGG, FLAC). Die Erkennung dauert beim ersten Mal etwa eine halbe bis eine Minute pro Song. Danach liegt der Song mit Analyse in der Liste „Zuletzt geöffnet“ und ist sofort da. |
| Abspielen | ▶, −5 s / +5 s, Schieberegler. Antippen eines Takts springt dorthin. |
| Mitlesen | Groß der aktuelle Akkord mit Stufe, daneben der nächste Akkord samt Countdown, darunter die Klaviatur (blau = linke Hand, gold = rechte Hand) mit Tastennamen. Antippen einer Taste spielt sie. |
| Langsamer üben | Tempo 50 bis 100 %, die Tonhöhe bleibt gleich. |
| Loop | „Takte wählen“, dann ersten und letzten Takt antippen. Oder A/B während der Wiedergabe (auf Taktgrenzen gerundet). Der Schalter schaltet den Loop an und aus. |
| Akkord korrigieren | Lange auf einen Akkord im Takt drücken. Symbol eintippen (`Fmaj7/A`, `Bb9`, `N.C.`) oder Grundton und Akkordtyp antippen, mit ▶ anhören, übernehmen. Wird sofort gespeichert, der alte Akkord bleibt als Alternative. |
| Taktart/Puls | Menü ⋮: Takt (Auto/4/4/3/4) und Puls (×½/×1/×2) |
| Export | Menü ⋮ → „Leadsheet + MIDI teilen“ (z. B. an Drive, Mail oder Chrome; in Chrome „Drucken → Als PDF speichern“). „Leadsheet ansehen“ zeigt es direkt in der App. |
| Analyse für Windows | Menü ⋮ → „Analyse teilen“ erzeugt dieselbe JSON-Datei, die auch das Windows-Programm und `akkorderkennung song.json --export` lesen. |
| Neu erkennen | Menü ⋮ → „Neu erkennen“ verwirft die gespeicherte Analyse samt Korrekturen. |

## Wie es gebaut ist

**Warum so:** PyTorch läuft nicht im Handy-Browser und nicht in Pyodide. Das Erkennungsmodell (lv-chordia, fünf Netze) ist deshalb als ONNX-Datei exportiert (`www/model/chordnet.onnx`, 9 MB) und läuft mit onnxruntime-web (WebAssembly) im Web Worker. Die übrige Kette ist eine direkte JavaScript-Übertragung des Python-Pakets. So erkennt das Handy genau dieselben Akkorde wie Windows, eine schwächere Signalanalyse als Ersatz war nicht nötig. Die Oberfläche ist eine Web-App, die Capacitor als APK verpackt (wie bei piano-songwriter-studio-mobile).

| Datei | Entspricht in Python |
|---|---|
| `www/js/dsp.js` | librosa: `hybrid_cqt`, `estimate_tuning`, `beat_track`, HPSS, `cqt`; `features.py`, `key.py` |
| `www/js/xhmm.js` | lv-chordia `XHMMDecoder.decode` |
| `www/js/analyze.js` | `ml_backend.analyze`, `export.to_dict` |
| `www/js/bars.js` | `bars.py`, `decoder.merge_short` |
| `www/js/theory.js` | `vocabulary.py`, `voicing.py`, `roman` |
| `www/js/sheet.js` | `leadsheet.py`, `midi_export.py` |
| `www/js/app.js` | `app.py` (Oberfläche) |

**Abgleich mit Python** (vier Testsongs, gerendert aus den Beispiel-MIDIs mit Schlagzeug):

- Akkordfolge identisch mit lv-chordia (gleiche Akkorde, Grenzen höchstens 1 Frame = 23 ms verschoben), Beats und Tempo identisch, Tonart identisch.
- Taktraster, Voicings, Leadsheet-HTML und MIDI-Datei Byte für Byte gleich wie die Windows-Version (auch für die vier echten Songs aus dem Dezember-Test).

Laufzeit für 90 s Audio: etwa 20 s auf einem Desktop-Prozessor mit einem Thread, auf dem Handy entsprechend länger.

## Entwickeln

Node 24 wird gebraucht (Capacitor 9).

```sh
cd mobile
npm ci
npm run serve                 # App im Browser: http://localhost:8765
node test/compare_sheet.mjs   # Parität Takte/Leadsheet/MIDI (Testdaten in test/fixtures)
npm run apk                   # APK lokal (braucht Android SDK, JDK 21)
```

Modell und Vokabular neu erzeugen (Python-Umgebung mit `pip install -e .[ml] onnx`):

```sh
python mobile/tools/export_onnx.py mobile/www/model/chordnet.onnx
python mobile/tools/export_vocab.py mobile/www/model/chord_vocab.json
```

`tools/reference_analysis.py`, `tools/make_test_audio.py` und `tools/reference.py` erzeugen die Python-Referenzen, gegen die `test/compare_*.mjs` prüfen.

Die APK ist mit einem festen Debug-Schlüssel (`android/app/debug.keystore`, Passwort `android`) signiert, damit Updates über die alte Version installiert werden können. Für den Play Store bräuchte es einen eigenen Release-Schlüssel.
