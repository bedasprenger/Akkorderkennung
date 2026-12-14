// Akkord-Abschnitte (Sekunden) in Takte und Zählzeiten übertragen.
// 1:1 aus src/akkorderkennung/bars.py übertragen.
// Segment: {start, end, root, quality, bass, confidence, alternatives}

const FREE_INTRO_MIN = 4.0;
const isN = (s) => s.quality === "N";

function median(a) {
  const s = Float64Array.from(a).sort();
  const n = s.length;
  return n % 2 ? s[(n - 1) / 2] : 0.5 * (s[n / 2 - 1] + s[n / 2]);
}
const diff = (a) => a.slice(1).map((v, i) => v - a[i]);
function arange(start, stop, step) {
  const n = Math.max(0, Math.ceil((stop - start) / step));
  // wie numpy: a[1] = start + step, danach start + i * (a[1] - a[0])
  const delta = start + step - start;
  return Array.from({ length: n }, (_, i) => (i === 0 ? start : i === 1 ? start + step : start + i * delta));
}
function searchsorted(arr, x) { // links
  let lo = 0, hi = arr.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] < x) lo = m + 1; else hi = m; }
  return lo;
}

function extend(beats, duration) {
  const ibi = median(diff(beats));
  const tail = arange(beats[beats.length - 1] + ibi, duration - 0.5 * ibi, ibi);
  if (beats[0] > Math.max(FREE_INTRO_MIN, 4 * ibi)) return beats.concat(tail);
  const head = arange(beats[0] - ibi, -0.5 * ibi, -ibi).reverse();
  return head.filter((h) => h >= 0).concat(beats, tail);
}

function alignment(beats, segs) {
  const ch = segs.slice(1).map((s) => s.start);
  if (!ch.length) return 0;
  let sum = 0;
  for (const c of ch) {
    const idx = Math.min(Math.max(searchsorted(beats, c), 1), beats.length - 1);
    sum += Math.min(Math.abs(beats[idx] - c), Math.abs(beats[idx - 1] - c));
  }
  return sum / ch.length;
}

function beatLevel(beats, segs, factor, duration) {
  beats = extend(beats, duration);
  if (factor === null || factor === undefined) {
    const ibi = median(diff(beats));
    const durs = segs.filter((s) => !isN(s)).map((s) => (s.end - s.start) / ibi);
    factor = 60 / ibi > 140 && durs.length && median(durs) >= 6 ? 0.5 : 1.0;
  }
  if (factor === 0.5) {
    const a = beats.filter((_, i) => i % 2 === 0), b = beats.filter((_, i) => i % 2 === 1);
    return alignment(b, segs) < alignment(a, segs) ? b : a;
  }
  if (factor === 2.0) {
    const mids = beats.slice(0, -1).map((v, i) => (v + beats[i + 1]) / 2);
    return beats.concat(mids).sort((x, y) => x - y);
  }
  return beats;
}

function majority(segs, a, b) {
  let best = null, bestOv = 0;
  for (const s of segs) {
    const ov = Math.min(b, s.end) - Math.max(a, s.start);
    if (ov > bestOv) { best = s; bestOv = ov; }
  }
  return best;
}

const pyMod = (a, m) => ((a % m) + m) % m;

/** Zeit vor der ersten Eins lückenlos in Blöcke teilen: Intro-Akkorde und Pausen. */
export function freeBlocks(grid) {
  const out = [];
  let t = 0;
  for (const fc of grid.intro) {
    if (fc.start - t > 0.05) out.push([t, fc.start, null]);
    out.push([Math.max(t, fc.start), fc.end, fc.chord]);
    t = fc.end;
  }
  if (grid.pickup - t > 0.05) out.push([t, grid.pickup, null]);
  else if (out.length) { const [s0, , c] = out[out.length - 1]; out[out.length - 1] = [s0, grid.pickup, c]; }
  return out;
}

function chordOf(beat, beats, seg, segIndex) {
  return { beat, beats, root: seg ? seg.root : null, quality: seg ? seg.quality : "N", bass: seg ? seg.bass : null,
    lh: [], rh: [], seg_index: segIndex };
}

/** -> {meter, bpm, pickup, bars:[{number, beat_times, end, chords}], intro:[{start,end,chord}], free_intro} */
export function buildBars(segs, beatsIn, duration, meter = null, tempoFactor = null) {
  const b = beatLevel([...beatsIn], segs, tempoFactor, duration);
  if (b.length < 4) throw new Error("Zu wenige Beats erkannt, um Takte zu bilden.");
  const changes = [];
  for (const sg of segs.slice(1)) {
    if (b[0] - 0.25 <= sg.start && sg.start <= b[b.length - 1]) {
      let bi = 0;
      for (let i = 1; i < b.length; i++) if (Math.abs(b[i] - sg.start) < Math.abs(b[bi] - sg.start)) bi = i;
      changes.push(bi);
    }
  }
  let best = [4, 0, -1.0];
  for (const m of meter ? [meter] : [4, 3]) {
    for (let p = 0; p < m; p++) {
      let score = changes.filter((k) => pyMod(k - p, m) === 0).length / Math.max(1, changes.length);
      score += m === 4 ? 0.08 : 0.0;
      if (score > best[2]) best = [m, p, score];
    }
  }
  const m = best[0];
  let p = best[1];
  const ibiB = median(diff(b));
  if (b[0] > Math.max(FREE_INTRO_MIN, 4 * ibiB) && changes.length) {
    const half = m === 4 ? Math.floor(m / 2) : m;
    for (let i = 0; i < changes.length; i++) {
      const c = changes[i];
      if (pyMod(c - p, m)) continue;
      const nxt = changes.slice(i + 1, i + 9);
      if (!nxt.length || nxt.filter((k) => pyMod(k - p, half) === 0).length >= 0.8 * nxt.length) { p = c; break; }
    }
  }
  const ibi = ibiB;
  const bars = [];
  let k = p;
  while (k < b.length) {
    const times = [];
    for (let i = k; i < Math.min(k + m, b.length); i++) times.push(b[i]);
    while (times.length < m) times.push(times[times.length - 1] + ibi);
    const end = k + m < b.length ? b[k + m] : times[times.length - 1] + ibi;
    const bounds = times.concat([end]);
    const chords = [];
    const step = m === 4 ? 2 : 1;
    for (let j = 0; j < m; j += step) {
      const aT = bounds[j], bT = bounds[Math.min(m, j + step)];
      const seg = majority(segs, aT, bT);
      const key = seg ? [seg.root, seg.quality, seg.bass] : [null, "N", null];
      const last = chords[chords.length - 1];
      if (last && last.root === key[0] && last.quality === key[1] && last.bass === key[2]) last.beats += Math.min(step, m - j);
      else if (seg === null) chords.push(chordOf(j, Math.min(step, m - j), null, -1));
      else chords.push(chordOf(j, Math.min(step, m - j), seg, segs.indexOf(seg)));
    }
    bars.push({ number: bars.length + 1, beat_times: times, end, chords });
    k += m;
    if (end >= duration) break;
  }
  const first = b[p];
  const free = b[0] > Math.max(FREE_INTRO_MIN, 4 * ibiB);
  const minLen = free ? 0.3 : Math.max(0.3, 0.9 * ibi);
  const intro = [];
  segs.forEach((sg, si) => {
    const aT = sg.start, eT = Math.min(sg.end, first);
    if (isN(sg) || eT - aT < minLen || aT >= first) return;
    intro.push({ start: aT, end: eT, chord: chordOf(0, m, sg, si) });
  });
  while (bars.length && bars[bars.length - 1].chords.every((c) => c.quality === "N")) bars.pop();
  return { meter: m, bpm: 60 / ibi, pickup: first, bars, intro, free_intro: free };
}

/** Kurze Abschnitte mit Nachbarn verschmelzen (decoder.merge_short) */
export function mergeShort(segs, minDur = 0.4) {
  if (minDur <= 0 || segs.length < 2) return segs;
  segs = segs.slice();
  let changed = true;
  while (changed && segs.length > 1) {
    changed = false;
    for (let idx = 0; idx < segs.length; idx++) {
      const s = segs[idx];
      if (s.end - s.start >= minDur) continue;
      const prev = idx > 0 ? segs[idx - 1] : null;
      const nxt = idx + 1 < segs.length ? segs[idx + 1] : null;
      const target = nxt === null || (prev !== null && prev.confidence >= nxt.confidence) ? prev : nxt;
      if (target === prev) prev.end = s.end; else nxt.start = s.start;
      segs.splice(idx, 1);
      changed = true;
      break;
    }
  }
  const out = [segs[0]];
  for (const s of segs.slice(1)) {
    const o = out[out.length - 1];
    if (o.root === s.root && o.quality === s.quality && o.bass === s.bass) o.end = s.end;
    else out.push(s);
  }
  return out;
}
