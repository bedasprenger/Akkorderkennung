// A4-Leadsheet (HTML) und Klavier-MIDI. 1:1 aus leadsheet.py und midi_export.py übertragen.
import { chordSymbol, roman, noteLabel, NOTE_NAMES_SHARP } from "./theory.js";
import { freeBlocks } from "./bars.js";

const KEY_NAMES = {
  major: ["C-Dur", "Des-Dur", "D-Dur", "Es-Dur", "E-Dur", "F-Dur", "Fis-Dur", "G-Dur", "As-Dur", "A-Dur", "B-Dur", "H-Dur"],
  minor: ["c-Moll", "cis-Moll", "d-Moll", "es-Moll", "e-Moll", "f-Moll", "fis-Moll", "g-Moll", "gis-Moll", "a-Moll", "b-Moll", "h-Moll"],
};
export const keyNameDe = (tonic, mode) => KEY_NAMES[mode][((tonic % 12) + 12) % 12];

const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
  .replace(/"/g, "&quot;").replace(/'/g, "&#x27;");

/** Zahl wie Pythons format (Rundung exakter Binärwerte, Gleichstand zur geraden Ziffer). */
export function pyFixed(x, d) {
  // toFixed rundet die exakte Binärzahl korrekt; nur echte Gleichstände (…5000…) gehen bei
  // Python zur geraden Ziffer statt nach oben.
  const long = Math.abs(x).toFixed(d + 30);
  const tail = long.slice(long.length - 30);
  if (!/^50*$/.test(tail)) return x.toFixed(d);
  const f = Math.pow(10, d), fl = Math.floor(Math.abs(x) * f);
  const n = fl % 2 === 0 ? fl : fl + 1;
  return (Math.sign(x) * n / f).toFixed(d);
}
function mmss(t) {
  let secs = t % 60;                       // wie Pythons divmod (exakt)
  if (secs < 0) secs += 60;
  const mins = Math.round((t - secs) / 60);
  return `${mins}:${pyFixed(secs, 1).padStart(4, "0")}`;
}

function keyboardSvg(lh, rh, lo, hi) {
  const ww = 10, wh = 42, bw = 6.4, bh = 26;
  const whites = [];
  for (let n = lo; n <= hi; n++) if ([0, 2, 4, 5, 7, 9, 11].includes(n % 12)) whites.push(n);
  const lhs = new Set(lh), rhs = new Set(rh);
  const col = (n, d) => (rhs.has(n) ? "#f5a524" : lhs.has(n) ? "#3b82f6" : d);
  const parts = [`<svg class="kb" viewBox="0 0 ${whites.length * ww} ${wh}" preserveAspectRatio="none">`];
  const pos = {};
  whites.forEach((n, i) => {
    pos[n] = i;
    parts.push(`<rect x="${i * ww}" y="0" width="${ww}" height="${wh}" fill="${col(n, "#fff")}" stroke="#555" stroke-width="0.8"/>`);
    if (n % 12 === 0) parts.push(`<circle cx="${pyNum(i * ww + ww / 2)}" cy="${wh - 4}" r="1.6" fill="#999"/>`);
  });
  for (let n = lo; n <= hi; n++) {
    if ([1, 3, 6, 8, 10].includes(n % 12) && n - 1 in pos) {
      const x = (pos[n - 1] + 1) * ww - bw / 2;
      parts.push(`<rect x="${x.toFixed(2)}" y="0" width="${bw}" height="${bh}" fill="${col(n, "#222")}" stroke="#222" stroke-width="0.6"/>`);
    }
  }
  parts.push("</svg>");
  return parts.join("");
}
const pyNum = (x) => (Number.isInteger(x) ? x + ".0" : String(x)); // Python-float-Darstellung

export function sectionAt(sections, t) {
  for (const s of sections || []) if (s.start <= t && t < s.end) return s.name;
  return "";
}
const rowSig = (bars) => JSON.stringify(bars.map((b) => b.chords.map((c) => [c.beat, c.beats, c.root, c.quality, c.bass])));

function chordCell(ch, tonic, mode, lo, hi, showKb) {
  if (ch.quality === "N") return '<div class="ch nc"><div class="sym">N.C.</div></div>';
  const sym = chordSymbol(ch.root, ch.quality, ch.bass, tonic, mode);
  const rn = roman(ch.root, ch.quality, ch.bass, tonic, mode);
  const lh = ch.lh.slice(0, 1).map((n) => noteLabel(n, tonic, mode, ch.root)).join("-");
  const rh = ch.rh.map((n) => noteLabel(n, tonic, mode, ch.root)).join("-");
  const kb = showKb ? keyboardSvg(ch.lh, ch.rh, lo, hi) : "";
  return `<div class="ch" style="flex:${ch.beats}"><div class="sym">${esc(sym)}</div>` +
    `<div class="rn">${esc(rn)}</div>` +
    `<div class="keys">LH ${lh} · RH ${rh}</div>${kb}</div>`;
}

export function buildLeadsheetHtml(grid, title, tonic, mode, opts = {}) {
  const { subtitle = "", source = "", barsPerRow = 4, keyboards = true, autoPrint = false,
    sections = [], comment = "", today = null } = opts;
  const notes = [];
  for (const b of grid.bars) for (const c of b.chords) notes.push(...c.lh, ...c.rh);
  for (const fc of grid.intro) notes.push(...fc.chord.lh, ...fc.chord.rh);
  const lo = notes.length ? Math.floor(Math.min(...notes) / 12) * 12 : 36;
  const hi = notes.length ? Math.floor(Math.max(...notes) / 12) * 12 + 11 : 83;

  const runs = [];
  for (const bar of grid.bars) {
    const name = sectionAt(sections, (bar.beat_times[0] + bar.end) / 2);
    if (runs.length && runs[runs.length - 1][0] === name) runs[runs.length - 1][1].push(bar);
    else runs.push([name, [bar]]);
  }
  const groupedRows = (bars) => {
    const rows = [];
    for (let i = 0; i < bars.length; i += barsPerRow) rows.push(bars.slice(i, i + barsPerRow));
    const grouped = [];
    for (const r of rows) {
      const g = grouped[grouped.length - 1];
      if (g && r.length === barsPerRow && rowSig(g[0]) === rowSig(r)) g[1] += 1;
      else grouped.push([r, 1]);
    }
    return grouped;
  };
  const rowStyle = `grid-template-columns:repeat(${barsPerRow},minmax(0,1fr))`;
  const body = [];
  if (grid.intro.length) {
    const head = grid.free_intro ? "Intro (frei, ohne festen Takt)" : "Auftakt";
    const cells = grid.intro.map((fc) =>
      `<div class="bar free"><div class="num"><span>${pyFixed(fc.end - fc.start, 1)} s</span>` +
      `<span class="t">${mmss(fc.start)}</span></div><div class="chords">` +
      `${chordCell(fc.chord, tonic, mode, lo, hi, keyboards)}</div></div>`);
    body.push(`<div class="sec">${head}</div>`);
    for (let i = 0; i < cells.length; i += barsPerRow) body.push(`<div class="row" style="${rowStyle}">${cells.slice(i, i + barsPerRow).join("")}</div>`);
    if (!sections.length) body.push(`<div class="sec">Im Takt (${grid.meter}/4, ♩ = ${pyFixed(grid.bpm, 0)})</div>`);
  }
  const rowsHtml = [];
  for (const [name, bars] of runs) {
    if (name) rowsHtml.push([`<div class="sec">${esc(name)}</div>`, 1]);
    for (const g of groupedRows(bars)) rowsHtml.push(g);
  }
  for (const [r, times] of rowsHtml) {
    if (typeof r === "string") { body.push(r); continue; }
    const cells = r.map((bar, k) => {
      const inner = bar.chords.map((c) => chordCell(c, tonic, mode, lo, hi, keyboards)).join("");
      let cls = "bar";
      if (times > 1 && k === 0) cls += " rep-start";
      if (times > 1 && k === r.length - 1) cls += " rep-end";
      return `<div class="${cls}"><div class="num">${bar.number}<span class="t">${mmss(bar.beat_times[0])}</span></div>` +
        `<div class="chords">${inner}</div></div>`;
    });
    const rep = times > 1 ? `<div class="times">${times}×</div>` : "";
    body.push(`<div class="row" style="${rowStyle}">${cells.join("")}${rep}</div>`);
  }
  const key = keyNameDe(tonic, mode);
  const d = new Date();
  const dateStr = today ?? `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}.${d.getFullYear()}`;
  const sub = esc(subtitle || "Automatisch erkannte Akkorde");
  const script = autoPrint ? "<script>window.addEventListener('load',()=>setTimeout(()=>window.print(),300));</script>" : "";
  return `<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8">
<title>${esc(title)} – Leadsheet</title>
<style>
  @page { size: A4 portrait; margin: 12mm; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #e9e7e2; font-family: "Segoe UI", system-ui, sans-serif; color: #1d1d1f; }
  .toolbar { position: sticky; top: 0; display: flex; gap: 8px; align-items: center; padding: 8px 16px;
             background: #1d1d1f; color: #eee; font-size: 13px; z-index: 2; }
  .toolbar button { font: inherit; padding: 6px 12px; border: 0; border-radius: 6px; background: #f5a524;
                    color: #1d1d1f; cursor: pointer; font-weight: 600; }
  .sheet { width: 210mm; min-height: 297mm; margin: 16px auto; background: #fff; padding: 12mm;
           box-shadow: 0 2px 12px rgba(0,0,0,.15); }
  header { display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #1d1d1f;
           padding-bottom: 6px; margin-bottom: 10px; }
  h1 { margin: 0; font-size: 24pt; letter-spacing: -.5px; }
  .sub { font-size: 9pt; color: #666; margin-top: 2px; }
  .badge { text-align: right; font-size: 10pt; line-height: 1.5; }
  .badge b { font-size: 11pt; }
  .row { display: grid; position: relative; margin-bottom: 6px; break-inside: avoid; }
  .bar { border-left: 1.5px solid #1d1d1f; padding: 2px 4px 4px; min-height: 30mm; }
  .bar:last-child { border-right: 1.5px solid #1d1d1f; }
  .rep-start { border-left: 4px double #1d1d1f; }
  .rep-end { border-right: 4px double #1d1d1f !important; }
  .times { position: absolute; right: -2px; top: -12px; font-size: 9pt; font-weight: 700; }
  .sec { font-size: 9pt; font-weight: 700; letter-spacing: .5px; text-transform: uppercase; margin: 8px 0 3px; }
  .comment { font-size: 8.5pt; color: #333; margin: 6px 0 0; }
  .free { border-left-style: dashed; }
  .free:last-child { border-right-style: dashed; }
  .num { font-size: 7pt; color: #888; display: flex; justify-content: space-between; }
  .chords { display: flex; gap: 4px; }
  .ch { flex: 1; min-width: 0; }
  .sym { font-size: 15pt; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .nc .sym { color: #aaa; font-weight: 400; }
  .rn { font-size: 8pt; color: #6b5ca5; font-style: italic; }
  .keys { font-size: 6.5pt; color: #555; white-space: nowrap; overflow: hidden; margin: 1px 0 2px; }
  .kb { width: 100%; height: 9mm; display: block; }
  footer { margin-top: 10px; border-top: 1px solid #ccc; padding-top: 6px; font-size: 8pt; color: #555; }
  .lines { height: 22mm; background: repeating-linear-gradient(#fff 0 6.5mm, #ddd 6.5mm 6.8mm); margin-top: 4px; }
  .dot { display: inline-block; width: 9px; height: 9px; border-radius: 2px; vertical-align: -1px; }
  @media print {
    body { background: #fff; }
    .toolbar { display: none !important; }
    .sheet { margin: 0; box-shadow: none; padding: 0; width: auto; min-height: 0; }
  }
</style></head><body>
<div class="toolbar"><button onclick="window.print()">Als PDF / A4 drucken</button>
<span>Takt 1 beginnt bei der ersten erkannten Eins. Zeiten oben rechts im Takt beziehen sich auf die Aufnahme.</span></div>
<div class="sheet">
<header><div><h1>${esc(title)}</h1><div class="sub">${sub} · ${dateStr}</div></div>
<div class="badge">Tonart: <b>${key}</b><br>♩ = ${pyFixed(grid.bpm, 0)} BPM · ${grid.meter}/4<br>${grid.bars.length} Takte</div></header>
${body.join("")}
<footer><span class="dot" style="background:#3b82f6"></span> linke Hand (Bass + Oktave) &nbsp;
<span class="dot" style="background:#f5a524"></span> rechte Hand (Voicing) &nbsp;·&nbsp; Stufen bezogen auf ${key}
${source ? " · Quelle: " + esc(source) : ""}
${comment ? '<p class="comment">' + esc(comment) + "</p>" : ""}
<div class="lines"></div></footer>
</div>${script}</body></html>`;
}

// ---------------------------------------------------------------- MIDI
const TPQ = 480, VEL_LH = 85, VEL_RH = 72, GAP = 40;

export function kebab(text) {
  const t = text.toLowerCase().replace(/#/g, "is").replace(/♭/g, "b");
  return t.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}

function vlq(n) {
  const out = [n & 0x7f];
  n >>= 7;
  while (n > 0) { out.unshift((n & 0x7f) | 0x80); n >>= 7; }
  return out;
}
const utf8 = (s) => Array.from(new TextEncoder().encode(s));
function meta(type, data) { return [0xff, type, ...vlq(data.length), ...data]; }

/** Standard-MIDI-Datei (Format 1) als Uint8Array */
export function buildMidi(grid, title, tonic = null, mode = "major", sections = []) {
  const metaEv = [], noteEv = [];
  const putChord = (ch, t0, t1, label) => {
    const sym = chordSymbol(ch.root, ch.quality, ch.bass, tonic, mode);
    metaEv.push([t0, 1, meta(0x06, utf8(`${label} ${sym}`))]);
    const notes = ch.lh.map((n) => [n, VEL_LH]).concat(ch.rh.map((n) => [n, VEL_RH]));
    for (const [n, v] of notes) {
      noteEv.push([t0, 1, [0x90, n, v]]);
      noteEv.push([t1, 0, [0x80, n, 0]]);
    }
  };
  const tempo = (sec) => { const t = Math.trunc(sec * 1e6); return meta(0x51, [(t >> 16) & 255, (t >> 8) & 255, t & 255]); };
  let tick = 0;
  for (const [aT, eT, ch] of freeBlocks(grid)) {
    const perBeat = Math.max(0.02, (eT - aT) / grid.meter);
    metaEv.push([tick, 0, tempo(perBeat)]);
    if (ch === null) metaEv.push([tick, 1, meta(0x06, utf8("Vorlauf"))]);
    else putChord(ch, tick, tick + grid.meter * TPQ - GAP, grid.free_intro ? "Intro" : "Auftakt");
    tick += grid.meter * TPQ;
  }
  let lastSec = "";
  for (const bar of grid.bars) {
    const barTick = tick;
    const sec = sectionAt(sections, (bar.beat_times[0] + bar.end) / 2);
    if (sec && sec !== lastSec) metaEv.push([barTick, 1, meta(0x07, utf8(sec))]);
    lastSec = sec;
    const bounds = bar.beat_times.concat([bar.end]);
    for (let j = 0; j < grid.meter; j++) {
      metaEv.push([barTick + j * TPQ, 0, tempo(Math.max(0.05, bounds[j + 1] - bounds[j]))]);
    }
    for (const ch of bar.chords) {
      const t0 = barTick + ch.beat * TPQ, t1 = t0 + ch.beats * TPQ - GAP;
      if (ch.quality === "N") continue;
      putChord(ch, t0, t1, `T${bar.number}`);
    }
    tick += grid.meter * TPQ;
  }
  const track = (head, events, headRunning = null) => {
    const bytes = [...head];
    events.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    let last = 0, running = headRunning;   // Running Status wie mido
    for (const [t, , msg] of events) {
      bytes.push(...vlq(t - last));
      if (msg[0] === 0xff) { bytes.push(...msg); running = null; }
      else { bytes.push(...(msg[0] === running ? msg.slice(1) : msg)); running = msg[0] < 0xf0 ? msg[0] : null; }
      last = t;
    }
    bytes.push(0, 0xff, 0x2f, 0);
    return [0x4d, 0x54, 0x72, 0x6b, ...u32(bytes.length), ...bytes];
  };
  const name = utf8(title.slice(0, 60));
  const metaHead = [0, ...meta(0x03, name), 0, ...meta(0x58, [grid.meter, 2, 24, 8])];
  const pianoHead = [0, ...meta(0x03, utf8("Klavier")), 0, 0xc0, 0];
  const out = [0x4d, 0x54, 0x68, 0x64, 0, 0, 0, 6, 0, 1, 0, 2, (TPQ >> 8) & 255, TPQ & 255,
    ...track(metaHead, metaEv), ...track(pianoHead, noteEv, 0xc0)];
  return Uint8Array.from(out);
}
const u32 = (n) => [(n >>> 24) & 255, (n >>> 16) & 255, (n >>> 8) & 255, n & 255];
