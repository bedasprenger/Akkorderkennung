"""Gemini als Gegenleser der erkannten Akkorde.

Gemini bekommt die Audiodatei und die erkannte Akkordliste und antwortet strukturiert:
- Formteile (Intro, Strophe, Refrain, Bridge …) mit Zeitbereichen,
- Bestätigung oder Korrektur der Tonart,
- Korrekturen einzelner Akkorde, jeweils mit Sicherheit und Begründung.

Korrekturen werden nur ab einer Mindest-Sicherheit übernommen. Der ursprüngliche
Akkord bleibt als Alternative erhalten, damit er in der Oberfläche zurückgeholt
werden kann. Ohne API-Key oder bei einem Fehler bleibt die Analyse unverändert.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Callable

from . import vocabulary as voc
from .key import key_name_de

DEFAULT_MODEL = "gemini-3.8-flash"
INLINE_LIMIT = 18 * 1024 * 1024        # größere Dateien über die Files-API
SECTION_NAMES = ["Intro", "Strophe", "Pre-Refrain", "Refrain", "Bridge", "Solo",
                 "Zwischenspiel", "Outro"]
_MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".flac": "audio/flac", ".ogg": "audio/ogg",
         ".m4a": "audio/mp4", ".aac": "audio/aac"}

SYSTEM_INSTRUCTION = (
    "Du bist ein erfahrener Pianist, Arrangeur und Musiktheoretiker mit absolutem Gehör. "
    "Du hörst Aufnahmen genau und prüfst automatisch erkannte Akkordfolgen. "
    "Du änderst einen Akkord nur, wenn du ihn in der Aufnahme klar anders hörst. "
    "Antworte ausschließlich im verlangten JSON-Format."
)


class GeminiError(Exception):
    pass


def review_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "key": {"type": "object", "properties": {
                "tonic": {"type": "string", "description": "Grundton, z. B. 'A' oder 'Eb'"},
                "mode": {"type": "string", "enum": ["major", "minor"]},
                "confidence": {"type": "number"}},
                "required": ["tonic", "mode", "confidence"]},
            "sections": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string", "enum": SECTION_NAMES},
                "start": {"type": "number", "description": "Sekunden"},
                "end": {"type": "number", "description": "Sekunden"}},
                "required": ["name", "start", "end"]}},
            "corrections": {"type": "array", "items": {"type": "object", "properties": {
                "index": {"type": "integer", "description": "Nummer aus der Akkordliste"},
                "chord": {"type": "string", "description": "Akkordsymbol, z. B. 'Fmaj7/A', 'G7b9', 'N.C.'"},
                "confidence": {"type": "number", "description": "0 bis 1"},
                "reason": {"type": "string"}},
                "required": ["index", "chord", "confidence", "reason"]}},
            "comment": {"type": "string", "description": "1–3 Sätze zur Harmonik des Stücks"},
        },
        "required": ["key", "sections", "corrections", "comment"],
    }


def build_prompt(a) -> str:
    def t(x: float) -> str:
        m, s = divmod(x, 60)
        return f"{int(m)}:{s:05.2f}"

    lines = []
    for i, s in enumerate(a.segments):
        alt = f"  Alternativen: {', '.join(s.alternatives)}" if s.alternatives else ""
        lines.append(f"#{i}  {t(s.start)}–{t(s.end)}  {s.symbol(a.tonic, a.mode)}{alt}")
    return (
        f"Die angehängte Aufnahme dauert {t(a.duration)}. Ein Erkennungsprogramm ({a.backend}) hat "
        f"Tonart {key_name_de(a.tonic, a.mode)}, Tempo {a.tempo:.0f} BPM und folgende Akkorde gefunden "
        f"(Zeiten in Minuten:Sekunden, Slash = Basston):\n\n" + "\n".join(lines) + "\n\n"
        "Aufgaben:\n"
        "1. Gliedere das Stück in Formteile (Intro, Strophe, Pre-Refrain, Refrain, Bridge, Solo, "
        "Zwischenspiel, Outro) mit Start und Ende in Sekunden. Die Teile sollen lückenlos sein.\n"
        "2. Bestätige oder korrigiere die Tonart.\n"
        "3. Prüfe die Akkorde beim Hören. Melde nur Akkorde, die du klar anders hörst: falscher Grundton, "
        "Dur/Moll vertauscht, fehlende oder erfundene Septime/Option, falscher Basston (Umkehrung). "
        "Gib für jede Korrektur die Nummer (#), das richtige Symbol, deine Sicherheit (0–1) und einen "
        "kurzen Grund an. Gleiche Akkorde in wiederholten Teilen sollen gleich heißen.\n"
        "4. Fasse die Harmonik in 1–3 Sätzen zusammen (Deutsch)."
    )


def _audio_part(client, path: str):
    from google.genai import types
    p = Path(path)
    mime = _MIME.get(p.suffix.lower(), "audio/mpeg")
    if p.stat().st_size <= INLINE_LIMIT:
        return types.Part.from_bytes(data=p.read_bytes(), mime_type=mime)
    return client.files.upload(file=str(p))


def gemini_call(api_key: str, model: str, prompt: str, audio_path: str) -> dict:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise GeminiError("Paket 'google-genai' ist nicht installiert (pip install google-genai).") from exc
    if not api_key:
        raise GeminiError("Kein Gemini-API-Key hinterlegt.")
    try:
        client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=300_000))
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            response_json_schema=review_schema(),
            temperature=0.2,
        )
        resp = client.models.generate_content(
            model=model, contents=[_audio_part(client, audio_path), prompt], config=config)
        text = (resp.text or "").strip()
    except Exception as exc:  # Netzwerk, Quota, ungültiger Key, Modell unbekannt …
        raise GeminiError(str(exc)) from exc
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise GeminiError(f"Antwort ist kein gültiges JSON: {exc}") from exc


def find_api_key(explicit: str | None = None) -> str:
    """Key aus Argument, Umgebungsvariable oder der config.json von Piano Songwriter Studio."""
    if explicit:
        return explicit
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        if os.environ.get(var):
            return os.environ[var]
    candidates = [Path(os.environ.get("APPDATA", Path.home())) / "PianoSongwriterStudio" / "config.json",
                  Path.home() / "PianoSongwriterStudio" / "config.json"]
    for c in candidates:
        try:
            key = json.loads(c.read_text(encoding="utf-8")).get("api_key", "")
            if key:
                return key
        except (OSError, json.JSONDecodeError):
            continue
    return ""


def apply_review(a, data: dict, min_confidence: float = 0.75) -> list[str]:
    """Antwort auf die Analyse anwenden. Gibt eine Liste lesbarer Änderungen zurück."""
    from .decoder import ChordSegment

    log: list[str] = []
    k = data.get("key") or {}
    tonic = voc.parse_symbol(str(k.get("tonic", "")))
    if tonic and tonic[0] is not None and k.get("mode") in ("major", "minor") \
            and float(k.get("confidence", 0)) >= 0.8 and (tonic[0], k["mode"]) != (a.tonic, a.mode):
        log.append(f"Tonart: {key_name_de(a.tonic, a.mode)} → {key_name_de(tonic[0], k['mode'])}")
        a.tonic, a.mode = tonic[0], k["mode"]

    for c in sorted(data.get("corrections") or [], key=lambda c: c.get("index", -1)):
        i = c.get("index")
        if not isinstance(i, int) or not 0 <= i < len(a.segments):
            continue
        conf = float(c.get("confidence", 0))
        parsed = voc.parse_symbol(str(c.get("chord", "")))
        s = a.segments[i]
        old = s.symbol(a.tonic, a.mode)
        if parsed is None:
            log.append(f"#{i} {old}: Vorschlag '{c.get('chord')}' nicht lesbar, ignoriert")
            continue
        if conf < min_confidence:
            new = voc.chord_symbol(*parsed) if parsed[0] is not None else "N.C."
            if new not in s.alternatives:
                s.alternatives = [new] + s.alternatives
            log.append(f"#{i} {old}: Gemini schlägt {new} vor ({conf:.0%}), nur als Alternative")
            continue
        root, q, bass = parsed
        a.segments[i] = ChordSegment(s.start, s.end, root, q, bass, conf,
                                     [old] + [x for x in s.alternatives if x != old])
        log.append(f"#{i} {old} → {a.segments[i].symbol(a.tonic, a.mode)} ({conf:.0%}): "
                   f"{c.get('reason', '')}".rstrip(": "))

    secs = []
    for sec in data.get("sections") or []:
        try:
            st, en = float(sec["start"]), float(sec["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if en > st and sec.get("name") in SECTION_NAMES:
            secs.append({"name": sec["name"], "start": max(0.0, st), "end": min(a.duration, en)})
    secs.sort(key=lambda x: x["start"])
    if secs:
        a.sections = secs
        log.append("Formteile: " + " · ".join(s["name"] for s in secs))
    if data.get("comment"):
        a.notes.append("Gemini: " + str(data["comment"]).strip())
    return log


def review(a, audio_path: str, api_key: str, model: str = DEFAULT_MODEL,
           min_confidence: float = 0.75,
           call: Callable[[str, str, str, str], dict] | None = None) -> list[str]:
    """Gemini befragen und die Antwort anwenden. call ist für Tests austauschbar."""
    data = (call or gemini_call)(api_key, model, build_prompt(a), audio_path)
    log = apply_review(a, data, min_confidence)
    a.notes.append(f"Gemini-Prüfung mit {model}")
    a.gemini_log = log
    return log
