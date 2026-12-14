// Viterbi-Decoder von lv-chordia (extractors/xhmm_ismir.py, decode ohne Beat-Raster):
// Wahrscheinlichkeiten der Teilnetze -> Akkordnamen (Harte-Notation) pro Frame -> Abschnitte.

/**
 * probs: { triad, bass, s7, s9, s11, s13 } als Float32Array (T x Dim, zeilenweise), dims: {...}
 * vocab: { diff_trans_penalty, chords: [[triad, bass, s7, s9, s11, s13, name], ...] }
 * -> [{start, end, chord}]
 */
export function decodeChords(probs, dims, T, vocab, hopTime) {
  const keys = ["triad", "bass", "s7", "s9", "s11", "s13"];
  const rows = vocab.chords.filter((c) => keys.every((k, i) => c[i] < dims[k]));
  const n = rows.length;
  const names = rows.map((r) => r[6]);
  const tri = Int32Array.from(rows.map((r) => r[0]));
  const bas = Int32Array.from(rows.map((r) => r[1] + 1));          // bass adjust
  const suf = [2, 3, 4, 5].map((i) => Int32Array.from(rows.map((r) => r[i])));
  const sufKeys = ["s7", "s9", "s11", "s13"];
  const pen = vocab.diff_trans_penalty;

  // Log-Wahrscheinlichkeiten je Frame vorab als Log-Tabellen der Teilnetze
  const logs = {};
  for (const k of keys) {
    const p = probs[k], l = new Float64Array(p.length);
    for (let i = 0; i < p.length; i++) l[i] = Math.log(p[i]);
    logs[k] = l;
  }
  const obs = new Float64Array(n);
  const frameObs = (t) => {
    const lt = logs.triad, lb = logs.bass;
    const dt = dims.triad * t, db = dims.bass * t;
    for (let j = 0; j < n; j++) {
      let v = lt[dt + tri[j]];
      if (bas[j] >= 0) v += lb[db + bas[j]];
      for (let s = 0; s < 4; s++) {
        const id = suf[s][j];
        if (id >= 0) v += logs[sufKeys[s]][dims[sufKeys[s]] * t + id];
      }
      obs[j] = v;
    }
    return obs;
  };

  let prev = new Float64Array(n), cur = new Float64Array(n);
  // Vorgänger ist entweder derselbe Akkord (Bit gesetzt) oder der beste des Vorframes
  const stay = new Uint8Array(Math.ceil((T * n) / 8));
  const maxAts = new Int32Array(T);
  frameObs(0);
  for (let j = 0; j < n; j++) prev[j] = (j === 0 ? 0 : -Infinity) + obs[j];
  let maxAt = argmax(prev);
  maxAts[0] = maxAt;
  for (let t = 1; t < T; t++) {
    frameObs(t);
    const diff = prev[maxAt] - pen;
    const base = t * n;
    for (let j = 0; j < n; j++) {
      const same = prev[j];
      if (same > diff) { cur[j] = same + obs[j]; stay[(base + j) >> 3] |= 1 << ((base + j) & 7); }
      else cur[j] = diff + obs[j];
    }
    maxAt = argmax(cur);
    maxAts[t] = maxAt;
    const tmp = prev; prev = cur; cur = tmp;
  }
  const ids = new Int32Array(T);
  ids[T - 1] = maxAt;
  for (let t = T - 2; t >= 0; t--) {
    const q = (t + 1) * n + ids[t + 1];
    ids[t] = (stay[q >> 3] >> (q & 7)) & 1 ? ids[t + 1] : maxAts[t];
  }

  const out = [];
  let last = 0;
  for (let i = 0; i < T; i++) {
    if (i + 1 === T || ids[i + 1] !== ids[i]) {
      out.push({ start: round2(last * hopTime), end: round2((i + 1) * hopTime), chord: names[ids[i]] });
      last = i + 1;
    }
  }
  return out;
}

function argmax(a) {
  let b = 0;
  for (let i = 1; i < a.length; i++) if (a[i] > a[b]) b = i;
  return b;
}
function round2(x) { return Number(x.toFixed(2)); }
