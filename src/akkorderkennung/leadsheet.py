"""Druckfertiges A4-Leadsheet (HTML mit Print-Stylesheet) mit Mini-Tastaturen."""
from __future__ import annotations

import datetime as _dt
import html

from .bars import BarChord, BarGrid
from .key import key_name_de
from .vocabulary import NOTE_NAMES_FLAT, NOTE_NAMES_SHARP, chord_symbol, spell_pc

_ROMAN = ["I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII"]
# In Moll auf die natürliche Molltonleiter bezogen: III, VI, VII ohne b
_ROMAN_MINOR = ["I", "bII", "II", "III", "#III", "IV", "#IV", "V", "VI", "#VI", "VII", "#VII"]
_MINORISH = ("m", "dim", "m7b5", "dim7")


def roman(root: int, quality: str, bass: int | None, tonic: int, mode: str = "major") -> str:
    num = (_ROMAN_MINOR if mode == "minor" else _ROMAN)[(root - tonic) % 12]
    minor = (quality.startswith("m") and not quality.startswith("maj")) or quality.startswith("dim")
    suffix = quality
    if minor:
        num = num.lower() if num[0] not in "b#" else num[0] + num[1:].lower()
        suffix = quality[1:] if quality.startswith("m") and quality != "mmaj7" else quality
    if quality == "dim":
        suffix = "°"
    if quality == "m7b5":
        suffix = "ø7"
    out = num + suffix
    if bass is not None and bass != root:
        iv = (bass - root) % 12
        out += "/" + {3: "3", 4: "3", 6: "5", 7: "5", 8: "5", 10: "7", 11: "7"}.get(iv, NOTE_NAMES_SHARP[bass])
    return out


def _note(m: int, tonic: int, mode: str, root: int | None = None) -> str:
    """Tastenname; im Akkord nach dem Grundton geschrieben (F7: Eb, E7: G#, D#°: F#)."""
    pc = m % 12
    if root is None or NOTE_NAMES_SHARP[pc] == NOTE_NAMES_FLAT[pc]:
        name = spell_pc(pc, tonic, mode)
    else:
        rname = spell_pc(root, tonic, mode)
        iv = (pc - root) % 12
        if "#" in rname:
            flat = False
        elif "b" in rname[1:]:
            flat = True
        else:
            flat = iv in (1, 3, 8, 10)
        name = (NOTE_NAMES_FLAT if flat else NOTE_NAMES_SHARP)[pc]
    return f"{name}{m // 12 - 1}"


def keyboard_svg(lh, rh, lo: int, hi: int) -> str:
    """Mini-Klaviatur (wie Piano Songwriter Studio): blau = linke Hand, gold = rechte Hand."""
    ww, wh, bw, bh = 10, 42, 6.4, 26
    whites = [n for n in range(lo, hi + 1) if n % 12 in (0, 2, 4, 5, 7, 9, 11)]
    lhs, rhs = set(lh), set(rh)

    def col(n, d):
        return "#f5a524" if n in rhs else "#3b82f6" if n in lhs else d

    parts = [f'<svg class="kb" viewBox="0 0 {len(whites) * ww} {wh}" preserveAspectRatio="none">']
    pos = {}
    for i, n in enumerate(whites):
        pos[n] = i
        parts.append(f'<rect x="{i * ww}" y="0" width="{ww}" height="{wh}" fill="{col(n, "#fff")}" '
                     f'stroke="#555" stroke-width="0.8"/>')
        if n % 12 == 0:
            parts.append(f'<circle cx="{i * ww + ww / 2}" cy="{wh - 4}" r="1.6" fill="#999"/>')
    for n in range(lo, hi + 1):
        if n % 12 in (1, 3, 6, 8, 10) and n - 1 in pos:
            x = (pos[n - 1] + 1) * ww - bw / 2
            parts.append(f'<rect x="{x:.2f}" y="0" width="{bw}" height="{bh}" fill="{col(n, "#222")}" '
                         f'stroke="#222" stroke-width="0.6"/>')
    parts.append("</svg>")
    return "".join(parts)


def section_at(sections: list[dict], t: float) -> str:
    for sec in sections:
        if sec["start"] <= t < sec["end"]:
            return sec["name"]
    return ""


def _row_signature(bars) -> tuple:
    return tuple(tuple((c.beat, c.beats, c.root, c.quality, c.bass) for c in b.chords) for b in bars)


def _chord_cell(ch: BarChord, tonic: int, mode: str, lo: int, hi: int, show_kb: bool) -> str:
    if ch.is_n:
        return '<div class="ch nc"><div class="sym">N.C.</div></div>'
    sym = chord_symbol(ch.root, ch.quality, ch.bass, tonic, mode)
    rn = roman(ch.root, ch.quality, ch.bass, tonic, mode)
    lh = "-".join(_note(n, tonic, mode, ch.root) for n in ch.lh[:1])
    rh = "-".join(_note(n, tonic, mode, ch.root) for n in ch.rh)
    kb = keyboard_svg(ch.lh, ch.rh, lo, hi) if show_kb else ""
    return (f'<div class="ch" style="flex:{ch.beats}"><div class="sym">{html.escape(sym)}</div>'
            f'<div class="rn">{html.escape(rn)}</div>'
            f'<div class="keys">LH {lh} · RH {rh}</div>{kb}</div>')


def build_leadsheet_html(grid: BarGrid, title: str, tonic: int, mode: str, *,
                         subtitle: str = "", source: str = "", bars_per_row: int = 4,
                         keyboards: bool = True, auto_print: bool = False,
                         sections: list[dict] | None = None, comment: str = "") -> str:
    notes = [n for b in grid.bars for c in b.chords for n in c.lh + c.rh]
    notes += [n for fc in grid.intro for n in fc.chord.lh + fc.chord.rh]
    lo = (min(notes) // 12 * 12) if notes else 36
    hi = (max(notes) // 12 * 12 + 11) if notes else 83

    # Takte nach Formteilen gruppieren (falls bekannt), darin Zeilen zu bars_per_row
    runs: list[tuple[str, list]] = []
    for bar in grid.bars:
        name = section_at(sections or [], (bar.start + bar.end) / 2)
        if runs and runs[-1][0] == name:
            runs[-1][1].append(bar)
        else:
            runs.append((name, [bar]))

    def grouped_rows(bars):
        rows = [bars[i:i + bars_per_row] for i in range(0, len(bars), bars_per_row)]
        # Gleiche aufeinanderfolgende Zeilen als Wiederholung zusammenfassen
        grouped: list[tuple[list, int]] = []
        for r in rows:
            if grouped and len(r) == bars_per_row and _row_signature(grouped[-1][0]) == _row_signature(r):
                grouped[-1] = (grouped[-1][0], grouped[-1][1] + 1)
            else:
                grouped.append((r, 1))
        return grouped

    body = []
    if grid.intro:
        head = ("Intro (frei, ohne festen Takt)" if grid.free_intro else "Auftakt")
        cells = []
        for fc in grid.intro:
            mins, secs = divmod(fc.start, 60)
            cells.append(f'<div class="bar free"><div class="num"><span>{fc.end - fc.start:.1f} s</span>'
                         f'<span class="t">{int(mins)}:{secs:04.1f}</span></div><div class="chords">'
                         f'{_chord_cell(fc.chord, tonic, mode, lo, hi, keyboards)}</div></div>')
        body.append(f'<div class="sec">{head}</div>')
        for i in range(0, len(cells), bars_per_row):
            body.append(f'<div class="row" style="grid-template-columns:repeat({bars_per_row},minmax(0,1fr))">'
                        f'{"".join(cells[i:i + bars_per_row])}</div>')
        if not sections:
            body.append(f'<div class="sec">Im Takt ({grid.meter}/4, ♩ = {grid.bpm:.0f})</div>')
    rows_html = []
    for name, bars in runs:
        if name:
            rows_html.append((f'<div class="sec">{html.escape(name)}</div>', 1))
        for r, times in grouped_rows(bars):
            rows_html.append((r, times))
    for r, times in rows_html:
        if isinstance(r, str):
            body.append(r)
            continue
        cells = []
        for k, bar in enumerate(r):
            inner = "".join(_chord_cell(c, tonic, mode, lo, hi, keyboards) for c in bar.chords)
            cls = "bar"
            if times > 1 and k == 0:
                cls += " rep-start"
            if times > 1 and k == len(r) - 1:
                cls += " rep-end"
            mins, secs = divmod(bar.start, 60)
            cells.append(f'<div class="{cls}"><div class="num">{bar.number}'
                         f'<span class="t">{int(mins)}:{secs:04.1f}</span></div>'
                         f'<div class="chords">{inner}</div></div>')
        rep = f'<div class="times">{times}×</div>' if times > 1 else ""
        body.append(f'<div class="row" style="grid-template-columns:repeat({bars_per_row},minmax(0,1fr))">'
                    f'{"".join(cells)}{rep}</div>')

    key = key_name_de(tonic, mode)
    today = _dt.date.today().strftime("%d.%m.%Y")
    sub = html.escape(subtitle or "Automatisch erkannte Akkorde")
    script = "<script>window.addEventListener('load',()=>setTimeout(()=>window.print(),300));</script>" \
        if auto_print else ""
    return f"""<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<title>{html.escape(title)} – Leadsheet</title>
<style>
  @page {{ size: A4 portrait; margin: 12mm; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #e9e7e2; font-family: "Segoe UI", system-ui, sans-serif; color: #1d1d1f; }}
  .toolbar {{ position: sticky; top: 0; display: flex; gap: 8px; align-items: center; padding: 8px 16px;
             background: #1d1d1f; color: #eee; font-size: 13px; z-index: 2; }}
  .toolbar button {{ font: inherit; padding: 6px 12px; border: 0; border-radius: 6px; background: #f5a524;
                    color: #1d1d1f; cursor: pointer; font-weight: 600; }}
  .sheet {{ width: 210mm; min-height: 297mm; margin: 16px auto; background: #fff; padding: 12mm;
           box-shadow: 0 2px 12px rgba(0,0,0,.15); }}
  header {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #1d1d1f;
           padding-bottom: 6px; margin-bottom: 10px; }}
  h1 {{ margin: 0; font-size: 24pt; letter-spacing: -.5px; }}
  .sub {{ font-size: 9pt; color: #666; margin-top: 2px; }}
  .badge {{ text-align: right; font-size: 10pt; line-height: 1.5; }}
  .badge b {{ font-size: 11pt; }}
  .row {{ display: grid; position: relative; margin-bottom: 6px; break-inside: avoid; }}
  .bar {{ border-left: 1.5px solid #1d1d1f; padding: 2px 4px 4px; min-height: 30mm; }}
  .bar:last-child {{ border-right: 1.5px solid #1d1d1f; }}
  .rep-start {{ border-left: 4px double #1d1d1f; }}
  .rep-end {{ border-right: 4px double #1d1d1f !important; }}
  .times {{ position: absolute; right: -2px; top: -12px; font-size: 9pt; font-weight: 700; }}
  .sec {{ font-size: 9pt; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; margin: 8px 0 3px; }}
  .comment {{ font-size: 8.5pt; color: #333; margin: 6px 0 0; }}
  .free {{ border-left-style: dashed; }}
  .free:last-child {{ border-right-style: dashed; }}
  .num {{ font-size: 7pt; color: #888; display: flex; justify-content: space-between; }}
  .chords {{ display: flex; gap: 4px; }}
  .ch {{ flex: 1; min-width: 0; }}
  .sym {{ font-size: 15pt; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .nc .sym {{ color: #aaa; font-weight: 400; }}
  .rn {{ font-size: 8pt; color: #6b5ca5; font-style: italic; }}
  .keys {{ font-size: 6.5pt; color: #555; white-space: nowrap; overflow: hidden; margin: 1px 0 2px; }}
  .kb {{ width: 100%; height: 9mm; display: block; }}
  footer {{ margin-top: 10px; border-top: 1px solid #ccc; padding-top: 6px; font-size: 8pt; color: #555; }}
  .lines {{ height: 22mm; background: repeating-linear-gradient(#fff 0 6.5mm, #ddd 6.5mm 6.8mm); margin-top: 4px; }}
  .dot {{ display: inline-block; width: 9px; height: 9px; border-radius: 2px; vertical-align: -1px; }}
  @media print {{
    body {{ background: #fff; }}
    .toolbar {{ display: none !important; }}
    .sheet {{ margin: 0; box-shadow: none; padding: 0; width: auto; min-height: 0; }}
  }}
</style></head><body>
<div class="toolbar"><button onclick="window.print()">Als PDF / A4 drucken</button>
<span>Takt 1 beginnt bei der ersten erkannten Eins. Zeiten oben rechts im Takt beziehen sich auf die Aufnahme.</span></div>
<div class="sheet">
<header><div><h1>{html.escape(title)}</h1><div class="sub">{sub} · {today}</div></div>
<div class="badge">Tonart: <b>{key}</b><br>♩ = {grid.bpm:.0f} BPM · {grid.meter}/4<br>{len(grid.bars)} Takte</div></header>
{"".join(body)}
<footer><span class="dot" style="background:#3b82f6"></span> linke Hand (Bass + Oktave) &nbsp;
<span class="dot" style="background:#f5a524"></span> rechte Hand (Voicing) &nbsp;·&nbsp; Stufen bezogen auf {key}
{(" · Quelle: " + html.escape(source)) if source else ""}
{('<p class="comment">' + html.escape(comment) + '</p>') if comment else ''}
<div class="lines"></div></footer>
</div>{script}</body></html>"""
