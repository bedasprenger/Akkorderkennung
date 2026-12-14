// Akkord-Vokabular, Schreibweise, Stufen und Voicings.
// 1:1 aus src/akkorderkennung/vocabulary.py, voicing.py und leadsheet.py (roman, _note) übertragen.

export const NOTE_NAMES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
export const NOTE_NAMES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
const MAJOR_SCALE = [0, 2, 4, 5, 7, 9, 11];
const MINOR_SCALE = [0, 2, 3, 5, 7, 8, 10];

export const QUALITIES = {
  "": [0, 4, 7], m: [0, 3, 7], dim: [0, 3, 6], aug: [0, 4, 8], sus2: [0, 2, 7], sus4: [0, 5, 7],
  add9: [0, 4, 7, 14], madd9: [0, 3, 7, 14], 6: [0, 4, 7, 9], m6: [0, 3, 7, 9], 69: [0, 4, 7, 9, 14],
  maj7: [0, 4, 7, 11], maj9: [0, 4, 7, 11, 14], maj13: [0, 4, 11, 14, 21], "maj7#11": [0, 4, 7, 11, 18],
  mmaj7: [0, 3, 7, 11], 7: [0, 4, 7, 10], 9: [0, 4, 7, 10, 14], 13: [0, 4, 10, 14, 21],
  "7sus4": [0, 5, 7, 10], "9sus4": [0, 5, 10, 14], "7b9": [0, 4, 7, 10, 13], "7#9": [0, 4, 7, 10, 15],
  "7#11": [0, 4, 10, 18], "7b13": [0, 4, 10, 20], "7alt": [0, 4, 10, 13, 20], m7: [0, 3, 7, 10],
  m9: [0, 3, 7, 10, 14], m11: [0, 3, 7, 10, 14, 17], m7b5: [0, 3, 6, 10], dim7: [0, 3, 6, 9],
};
// Reihenfolge wie im Python-Dict (für closest_quality bei Gleichstand)
export const QUALITY_ORDER = ["", "m", "dim", "aug", "sus2", "sus4", "add9", "madd9", "6", "m6", "69",
  "maj7", "maj9", "maj13", "maj7#11", "mmaj7", "7", "9", "13", "7sus4", "9sus4", "7b9", "7#9", "7#11",
  "7b13", "7alt", "m7", "m9", "m11", "m7b5", "dim7"];

const MIREX = {
  "": "maj", m: "min", dim: "dim", aug: "aug", sus2: "sus2", sus4: "sus4", add9: "maj(9)", madd9: "min(9)",
  6: "maj6", m6: "min6", 69: "maj6(9)", maj7: "maj7", maj9: "maj9", maj13: "maj13", "maj7#11": "maj7(#11)",
  mmaj7: "minmaj7", 7: "7", 9: "9", 13: "13", "7sus4": "sus4(b7)", "9sus4": "sus4(b7,9)", "7b9": "7(b9)",
  "7#9": "7(#9)", "7#11": "7(#11)", "7b13": "7(b13)", "7alt": "7(b9,b13)", m7: "min7", m9: "min9",
  m11: "min11", m7b5: "hdim7", dim7: "dim7",
};
const DEGREE = { 0: "1", 1: "b2", 2: "2", 3: "b3", 4: "3", 5: "4", 6: "b5", 7: "5", 8: "b6", 9: "6", 10: "b7", 11: "7" };

const mod12 = (x) => ((x % 12) + 12) % 12;

export function useFlats(tonic, mode) {
  return mode === "major" ? [5, 10, 3, 8, 1].includes(tonic) : [2, 7, 0, 5, 10, 3].includes(tonic);
}

export function spellPc(pc, tonic = null, mode = "major") {
  pc = mod12(pc);
  if (tonic === null || tonic === undefined || NOTE_NAMES_SHARP[pc] === NOTE_NAMES_FLAT[pc]) return NOTE_NAMES_SHARP[pc];
  const iv = mod12(pc - tonic);
  const scale = mode === "major" ? MAJOR_SCALE : MINOR_SCALE;
  if (scale.includes(iv)) return (useFlats(tonic, mode) ? NOTE_NAMES_FLAT : NOTE_NAMES_SHARP)[pc];
  if ([1, 3, 8, 10].includes(iv)) return NOTE_NAMES_FLAT[pc];
  return NOTE_NAMES_SHARP[pc];
}

export function chordSymbol(root, quality, bass, tonic = null, mode = "major") {
  if (quality === "N") return "N.C.";
  let sym = spellPc(root, tonic, mode) + quality;
  if (bass !== null && bass !== undefined && mod12(bass) !== mod12(root)) sym += "/" + spellPc(bass, tonic, mode);
  return sym;
}

export function mirexLabel(root, quality, bass) {
  if (quality === "N") return "N";
  let lab = `${NOTE_NAMES_SHARP[mod12(root)]}:${MIREX[quality]}`;
  if (bass !== null && bass !== undefined && mod12(bass) !== mod12(root)) lab += "/" + DEGREE[mod12(bass - root)];
  return lab;
}

export function chordPcs(root, quality) {
  return new Set((QUALITIES[quality] || []).map((iv) => mod12(root + iv)));
}

// ---------- Harte-Labels (Ausgabe des Modells) ----------
const HARTE_SHORT = {
  maj: ["1", "3", "5"], min: ["1", "b3", "5"], dim: ["1", "b3", "b5"], aug: ["1", "3", "#5"],
  maj7: ["1", "3", "5", "7"], min7: ["1", "b3", "5", "b7"], 7: ["1", "3", "5", "b7"],
  dim7: ["1", "b3", "b5", "bb7"], hdim7: ["1", "b3", "b5", "b7"], minmaj7: ["1", "b3", "5", "7"],
  maj6: ["1", "3", "5", "6"], min6: ["1", "b3", "5", "6"], 9: ["1", "3", "5", "b7", "9"],
  maj9: ["1", "3", "5", "7", "9"], min9: ["1", "b3", "5", "b7", "9"],
  11: ["1", "3", "5", "b7", "9", "11"], min11: ["1", "b3", "5", "b7", "9", "11"],
  13: ["1", "3", "5", "b7", "9", "11", "13"], maj13: ["1", "3", "5", "7", "9", "11", "13"],
  min13: ["1", "b3", "5", "b7", "9", "11", "13"], sus2: ["1", "2", "5"], sus4: ["1", "4", "5"],
  5: ["1", "5"], 1: ["1"], "": [],
};
const DEG_SEMI = { 1: 0, 2: 2, 3: 4, 4: 5, 5: 7, 6: 9, 7: 11, 9: 14, 11: 17, 13: 21 };

function degreeSemitones(d) {
  d = String(d);
  let acc = 0;
  while (d && "b#".includes(d[0])) { acc += d[0] === "b" ? -1 : 1; d = d.slice(1); }
  return DEG_SEMI[d] + acc;
}

function parseNote(s) {
  let pc = NOTE_NAMES_SHARP.indexOf(s[0].toUpperCase());
  for (const ch of s.slice(1)) pc += ch === "#" ? 1 : ch === "b" ? -1 : 0;
  return mod12(pc);
}

export function closestQuality(ivs, hasSeventh = false) {
  let best = "", bestScore = -1;
  for (const q of QUALITY_ORDER) {
    const qs = new Set(QUALITIES[q].map(mod12));
    const inter = [...qs].filter((x) => ivs.has(x)).length;
    const union = new Set([...qs, ...ivs]).size;
    if (inter === qs.size && qs.size === ivs.size) return q;
    let score = inter / union - 0.01 * qs.size;
    if (ivs.has(7) !== qs.has(7)) score += ivs.has(7) ? 0.05 : 0;
    if (score > bestScore) { best = q; bestScore = score; }
  }
  return best;
}

/** "C:maj7/3" -> {root, quality, bass}; "N" -> {root:null, quality:"N", bass:null} */
export function parseHarte(label) {
  label = label.trim();
  if (["N", "X", ""].includes(label)) return { root: null, quality: "N", bass: null };
  const ci = label.indexOf(":");
  const rootS = ci >= 0 ? label.slice(0, ci) : label;
  let rest = ci >= 0 ? label.slice(ci + 1) : "";
  const root = parseNote(rootS);
  rest = rest || "maj";
  let bassDeg = null;
  const si = rest.indexOf("/");
  if (si >= 0) { bassDeg = rest.slice(si + 1); rest = rest.slice(0, si); }
  const pi = rest.indexOf("(");
  const short = pi >= 0 ? rest.slice(0, pi) : rest;
  const paren = pi >= 0 ? rest.slice(pi + 1) : "";
  const degs = short === "" && paren ? [] : [...(HARTE_SHORT[short] ?? HARTE_SHORT.maj)];
  const semis = new Set(degs.map(degreeSemitones));
  if (paren) {
    for (let item of paren.replace(/\)+$/, "").split(",")) {
      item = item.trim();
      if (!item) continue;
      if (item.startsWith("*")) semis.delete(degreeSemitones(item.slice(1)));
      else semis.add(degreeSemitones(item));
    }
  }
  semis.add(0);
  const quality = closestQuality(new Set([...semis].map(mod12)), semis.has(10) || semis.has(11));
  const bass = bassDeg === null ? root : mod12(root + degreeSemitones(bassDeg));
  return { root, quality, bass };
}

// ---------- Akkordsymbole von Hand ("Cmaj7", "F#m7b5", "Eb/G", "H7") ----------
const QUALITY_ALIASES = {
  maj: "", major: "", M: "", min: "m", mi: "m", "-": "m",
  M7: "maj7", Maj7: "maj7", "Δ": "maj7", "Δ7": "maj7", j7: "maj7", ma7: "maj7",
  M9: "maj9", Maj9: "maj9", "Δ9": "maj9", ma9: "maj9", M13: "maj13", Maj13: "maj13",
  min7: "m7", mi7: "m7", "-7": "m7", min9: "m9", "-9": "m9", min11: "m11",
  "ø": "m7b5", "ø7": "m7b5", "m7(b5)": "m7b5", "-7b5": "m7b5", "half-dim": "m7b5",
  "°": "dim", o: "dim", "°7": "dim7", o7: "dim7",
  "+": "aug", sus: "sus4", "7sus": "7sus4", "9sus": "9sus4",
  add2: "add9", 2: "add9", madd2: "madd9", "m(add9)": "madd9", "(add9)": "add9",
  "6/9": "69", "6add9": "69", "m(maj7)": "mmaj7", mM7: "mmaj7",
  "7(b9)": "7b9", "7(#9)": "7#9", "7(b13)": "7b13", "7(#11)": "7#11",
  11: "9sus4", "13sus": "9sus4", "13sus4": "9sus4", "7b9b13": "7alt", "7#9b13": "7alt", alt: "7alt",
  "maj7(#11)": "maj7#11", "m7(11)": "m11", dom7: "7", 5: "", "N.C.": "N",
};

export function parseSymbol(symbol) {
  if (typeof symbol !== "string") return null;
  const s = symbol.trim().replace(/♭/g, "b").replace(/♯/g, "#").replace(/ /g, "");
  if (["N", "N.C.", "NC", "X"].includes(s.toUpperCase())) return { root: null, quality: "N", bass: null };
  const m = s.match(/^([A-Ha-h])([#b]?)(.*?)(?:\/([A-Ha-h][#b]?))?$/);
  if (!m) return null;
  const letter = m[1].toUpperCase() === "H" ? "B" : m[1].toUpperCase();
  const root = parseNote(letter + m[2]);
  const bass = m[4] ? parseNote((m[4][0].toUpperCase() === "H" ? "B" : m[4][0].toUpperCase()) + m[4].slice(1)) : root;
  const q = m[3] || "";
  for (const cand of [q, q.replace(/[(),]/g, "")]) {
    if (cand in QUALITIES) return { root, quality: cand, bass };
    if (cand in QUALITY_ALIASES) return { root, quality: QUALITY_ALIASES[cand], bass };
  }
  return null;
}

// ---------- Stufen und Tastennamen ----------
const ROMAN = ["I", "bII", "II", "bIII", "III", "IV", "#IV", "V", "bVI", "VI", "bVII", "VII"];
const ROMAN_MINOR = ["I", "bII", "II", "III", "#III", "IV", "#IV", "V", "VI", "#VI", "VII", "#VII"];

export function roman(root, quality, bass, tonic, mode = "major") {
  let num = (mode === "minor" ? ROMAN_MINOR : ROMAN)[mod12(root - tonic)];
  const minor = (quality.startsWith("m") && !quality.startsWith("maj")) || quality.startsWith("dim");
  let suffix = quality;
  if (minor) {
    num = !"b#".includes(num[0]) ? num.toLowerCase() : num[0] + num.slice(1).toLowerCase();
    suffix = quality.startsWith("m") && quality !== "mmaj7" ? quality.slice(1) : quality;
  }
  if (quality === "dim") suffix = "°";
  if (quality === "m7b5") suffix = "ø7";
  let out = num + suffix;
  if (bass !== null && bass !== undefined && bass !== root) {
    const iv = mod12(bass - root);
    out += "/" + ({ 3: "3", 4: "3", 6: "5", 7: "5", 8: "5", 10: "7", 11: "7" }[iv] ?? NOTE_NAMES_SHARP[bass]);
  }
  return out;
}

/** Tastenname; im Akkord nach dem Grundton geschrieben (F7: Eb, E7: G#). */
export function noteLabel(m, tonic, mode, root = null) {
  const pc = mod12(m);
  let name;
  if (root === null || NOTE_NAMES_SHARP[pc] === NOTE_NAMES_FLAT[pc]) name = spellPc(pc, tonic, mode);
  else {
    const rname = spellPc(root, tonic, mode);
    const iv = mod12(pc - root);
    let flat;
    if (rname.includes("#")) flat = false;
    else if (rname.slice(1).includes("b")) flat = true;
    else flat = [1, 3, 8, 10].includes(iv);
    name = (flat ? NOTE_NAMES_FLAT : NOTE_NAMES_SHARP)[pc];
  }
  return `${name}${Math.floor(m / 12) - 1}`;
}

// ---------- Voicings (voicing.py) ----------
const BASS_LOW = 36, BASS_HIGH = 47, RH_LOW = 57, RH_HIGH = 79;

export function rhPitchClasses(root, quality) {
  const ivs = QUALITIES[quality] ?? QUALITIES[""];
  const pcs = [];
  if (ivs.length <= 4) {
    for (const iv of ivs) { const pc = mod12(root + iv); if (!pcs.includes(pc)) pcs.push(pc); }
    return pcs;
  }
  const prio = (iv) => {
    if (iv === 3 || iv === 4 || ((iv === 2 || iv === 5) && iv < 12 && quality.includes("sus"))) return 0;
    if (iv === 10 || iv === 11) return 1;
    if (iv >= 12 || iv === 9) return 2;
    if (iv === 6 || iv === 7 || iv === 8) return 3;
    return 4;
  };
  const sorted = ivs.map((iv, i) => [prio(iv), i, iv]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((x) => x[2]);
  for (const iv of sorted) {
    const pc = mod12(root + iv);
    if (!pcs.includes(pc)) pcs.push(pc);
    if (pcs.length === 4) break;
  }
  return pcs;
}

function permutations(arr) {
  if (arr.length <= 1) return [arr.slice()];
  const out = [];
  arr.forEach((x, i) => {
    for (const p of permutations(arr.slice(0, i).concat(arr.slice(i + 1)))) out.push([x, ...p]);
  });
  return out;
}

function cmpTuple(a, b) {
  for (let i = 0; i < Math.min(a.length, b.length); i++) if (a[i] !== b[i]) return a[i] - b[i];
  return a.length - b.length;
}

function rhCandidates(pcs, floor) {
  const seen = new Set(), cands = [];
  for (const order of permutations(pcs)) {
    for (let start = Math.max(RH_LOW, floor + 1); start < RH_LOW + 16; start++) {
      if (start % 12 !== order[0]) continue;
      const notes = [start];
      for (const pc of order.slice(1)) {
        let n = notes[notes.length - 1] + 1;
        while (n % 12 !== pc) n++;
        notes.push(n);
      }
      if (notes[notes.length - 1] > RH_HIGH || notes[notes.length - 1] - notes[0] > 14) continue;
      const k = notes.join(",");
      if (!seen.has(k)) { seen.add(k); cands.push(notes); }
    }
  }
  return cands.sort(cmpTuple);
}

function movement(prev, cand) {
  if (prev.length === cand.length) {
    const a = [...prev].sort((x, y) => x - y), b = [...cand].sort((x, y) => x - y);
    return a.reduce((s, v, i) => s + Math.abs(v - b[i]), 0);
  }
  const a = cand.reduce((s, c) => s + Math.min(...prev.map((p) => Math.abs(c - p))), 0);
  const b = prev.reduce((s, p) => s + Math.min(...cand.map((c) => Math.abs(p - c))), 0);
  return (a + b) / 2;
}

function argminBy(list, keyFn) {
  let best = list[0], bk = keyFn(best);
  for (const x of list.slice(1)) {
    const k = keyFn(x);
    if (cmpTuple(k, bk) < 0) { best = x; bk = k; }
  }
  return best;
}

/** -> {lh, rh} als MIDI-Listen (LH: Bass + Oktave, RH: 3–4 Töne mit kleinen Wegen) */
export function chooseVoicing(root, quality, bass, prevRh = null, prevBass = null) {
  let bOpts = [];
  for (let n = BASS_LOW; n <= BASS_HIGH; n++) if (n % 12 === bass) bOpts.push(n);
  bOpts = bOpts.concat(bOpts.filter((n) => n + 12 <= 52).map((n) => n + 12));
  const low = prevBass === null
    ? argminBy(bOpts, (n) => [Math.abs(n - 43)])
    : argminBy(bOpts, (n) => [Math.abs(n - prevBass), Math.abs(n - 43)]);
  const lh = [low, low + 12];
  const floor = Math.max(...lh);
  const pcs = rhPitchClasses(root, quality);
  let cands = rhCandidates(pcs, floor);
  if (!cands.length) cands = rhCandidates(pcs, 50);
  let best = null, bestCost = 1e9;
  for (const cand of cands) {
    let cost = 0;
    const mean = cand.reduce((s, v) => s + v, 0) / cand.length;
    const top = cand[cand.length - 1];
    if (prevRh === null) cost += Math.abs(mean - 66) + Math.abs(top - 71) * 0.5;
    else {
      cost += movement(prevRh, cand);
      const leap = Math.abs(top - prevRh[prevRh.length - 1]);
      if (leap > 4) cost += (leap - 4) * 3.0;
      const maxMove = Math.max(...cand.map((c) => Math.min(...prevRh.map((p) => Math.abs(c - p)))));
      if (maxMove > 4) cost += (maxMove - 4) * 2.0;
      cost += Math.abs(mean - 66) * 0.25;
      if (prevBass !== null) {
        const ivPrev = mod12(prevRh[prevRh.length - 1] - prevBass);
        const ivNow = mod12(top - low);
        const sameDir = (top - prevRh[prevRh.length - 1]) * (low - prevBass) > 0;
        if (ivPrev === ivNow && (ivNow === 0 || ivNow === 7) && sameDir) cost += 6.0;
      }
    }
    cost += cand.filter((n) => n < 60).length * 2.0;
    if (cand[1] - cand[0] === 1 && cand[0] < 62) cost += 3.0;
    if (cost < bestCost) { best = cand; bestCost = cost; }
  }
  const rh = best ? [...best] : pcs.map((p) => 60 + p);
  return { lh, rh };
}

/** lh/rh für jeden Akkord im Taktraster setzen (fortlaufendes Voice Leading) */
export function voiceBars(grid) {
  let prevRh = null, prevBass = null;
  const seq = [grid.intro.map((fc) => fc.chord), ...grid.bars.map((b) => b.chords)];
  for (const chords of seq) {
    for (const ch of chords) {
      if (ch.quality === "N") continue;
      const bass = ch.bass ?? ch.root;
      const v = chooseVoicing(ch.root, ch.quality, bass, prevRh, prevBass);
      ch.lh = v.lh; ch.rh = v.rh;
      prevRh = [...ch.rh]; prevBass = ch.lh[0];
    }
  }
}
