// Signalverarbeitung: FFT, CQT (Nachbau von librosa.hybrid_cqt mit den Parametern von
// lv-chordia), Stimmungsschätzung, Onset-Stärke und Beat-Tracking (wie librosa.beat).
// Vorlage und Referenz: mobile/tools/cqt_np.py

export const SR = 22050;
export const HOP = 512;
const BPO = 36;
const NBINS = 288;
const FMIN = 440 * Math.pow(2, (18 - 69) / 12); // F#0
const HANN_BW = 1.50018310546875;

// ---------- FFT (radix 2, komplex, in place) ----------
const fftCache = new Map();
function fftTables(n) {
  let t = fftCache.get(n);
  if (t) return t;
  const rev = new Uint32Array(n);
  const bits = Math.log2(n) | 0;
  for (let i = 0; i < n; i++) {
    let r = 0;
    for (let b = 0; b < bits; b++) r |= ((i >> b) & 1) << (bits - 1 - b);
    rev[i] = r;
  }
  const cos = new Float64Array(n / 2), sin = new Float64Array(n / 2);
  for (let i = 0; i < n / 2; i++) {
    cos[i] = Math.cos((2 * Math.PI * i) / n);
    sin[i] = -Math.sin((2 * Math.PI * i) / n);
  }
  t = { rev, cos, sin };
  fftCache.set(n, t);
  return t;
}

export function fft(re, im) {
  const n = re.length;
  const { rev, cos, sin } = fftTables(n);
  for (let i = 0; i < n; i++) {
    const j = rev[i];
    if (j > i) {
      let t = re[i]; re[i] = re[j]; re[j] = t;
      t = im[i]; im[i] = im[j]; im[j] = t;
    }
  }
  for (let size = 2; size <= n; size <<= 1) {
    const half = size >> 1, step = n / size;
    for (let s = 0; s < n; s += size) {
      for (let k = 0; k < half; k++) {
        const wr = cos[k * step], wi = sin[k * step];
        const a = s + k, b = a + half;
        const xr = re[b] * wr - im[b] * wi;
        const xi = re[b] * wi + im[b] * wr;
        re[b] = re[a] - xr; im[b] = im[a] - xi;
        re[a] += xr; im[a] += xi;
      }
    }
  }
}

function hann(n) { // periodisch wie scipy get_window('hann', n)
  const w = new Float64Array(n);
  for (let i = 0; i < n; i++) w[i] = 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / n);
  return w;
}

// ---------- Dezimierung um 2 ----------
function besselI0(x) {
  let s = 1, t = 1;
  for (let k = 1; k < 50; k++) { t *= (x / (2 * k)) * (x / (2 * k)); s += t; if (t < 1e-12 * s) break; }
  return s;
}
const FIR = (() => {
  const n = 161, cutoff = 0.47, beta = 9.0;
  const h = new Float64Array(n);
  let sum = 0;
  for (let i = 0; i < n; i++) {
    const m = i - (n - 1) / 2;
    const x = cutoff * m;
    const sinc = x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x);
    const r = (2 * i) / (n - 1) - 1;
    const kais = besselI0(beta * Math.sqrt(Math.max(0, 1 - r * r))) / besselI0(beta);
    h[i] = cutoff * sinc * kais;
    sum += h[i];
  }
  for (let i = 0; i < n; i++) h[i] /= sum;
  return h;
})();

export function downsample2(y) {
  const nOut = Math.ceil(y.length / 2);
  const out = new Float32Array(nOut);
  const nt = FIR.length, c = (nt - 1) >> 1, n = y.length, g = Math.SQRT2;
  for (let o = 0; o < nOut; o++) {
    const i = 2 * o;
    let acc = 0;
    const k0 = Math.max(0, i + c - (n - 1)), k1 = Math.min(nt - 1, i + c);
    for (let k = k0; k <= k1; k++) acc += FIR[k] * y[i + c - k];
    out[o] = acc * g;
  }
  return out;
}

// ---------- CQT ----------
function alphaConst() { const r = Math.pow(2, 2 / BPO); return (r - 1) / (r + 1); }
function waveletLengths(freqs, sr) {
  const Q = 1 / alphaConst();
  const lengths = freqs.map((f) => (Q * sr) / f);
  const cutoff = Math.max(...freqs.map((f) => f * (1 + (0.5 * HANN_BW) / Q)));
  return { lengths, cutoff };
}

// -> { n_fft, rows: [{idx:Int32Array, re:Float64Array, im:Float64Array}] } (dünn besetzt)
function filterFFT(sr, freqs, hop = null, sparsity = 0.01) {
  const { lengths } = waveletLengths(freqs, sr);
  const maxLen = Math.pow(2, Math.ceil(Math.log2(Math.max(...lengths))));
  let nfft = maxLen;
  if (hop !== null && nfft < Math.pow(2, 1 + Math.ceil(Math.log2(hop)))) nfft = Math.pow(2, 1 + Math.ceil(Math.log2(hop)));
  const nb = nfft / 2 + 1;
  const rows = [];
  for (let i = 0; i < freqs.length; i++) {
    const L = lengths[i], f = freqs[i];
    const kStart = Math.floor(-L / 2), kEnd = Math.floor(L / 2); // np.arange(-L//2, L//2)
    const len = Math.ceil(kEnd - kStart);
    const win = hann(len);
    const re = new Float64Array(nfft), im = new Float64Array(nfft);
    const sre = new Float64Array(len), sim = new Float64Array(len);
    let l1 = 0;
    for (let j = 0; j < len; j++) {
      const ph = (kStart + j) * 2 * Math.PI * f / sr;
      sre[j] = Math.cos(ph) * win[j]; sim[j] = Math.sin(ph) * win[j];
      l1 += Math.hypot(sre[j], sim[j]);
    }
    const lpad = Math.floor((maxLen - len) / 2);
    const sc = L / nfft / l1;
    for (let j = 0; j < len; j++) { re[lpad + j] = sre[j] * sc; im[lpad + j] = sim[j] * sc; }
    fft(re, im);
    // sparsify_rows
    const mags = new Float64Array(nb);
    let norm = 0;
    for (let k = 0; k < nb; k++) { mags[k] = Math.hypot(re[k], im[k]); norm += mags[k]; }
    const sorted = Float64Array.from(mags).sort();
    let cum = 0, thr = sorted[0];
    for (let k = 0; k < nb; k++) { cum += sorted[k] / norm; if (!(cum < sparsity)) { thr = sorted[k]; break; } }
    const idx = [], r = [], m = [];
    for (let k = 0; k < nb; k++) if (mags[k] >= thr) { idx.push(k); r.push(re[k]); m.push(im[k]); }
    rows.push({ idx: Int32Array.from(idx), re: Float64Array.from(r), im: Float64Array.from(m) });
  }
  return { nfft, rows };
}

// STFT-Frames (center=True, Null-Padding); ruft cb(frameIndex, re, im) für jeden Frame
function stftEach(y, nfft, hop, window, cb) {
  const pad = nfft >> 1;
  const nFrames = 1 + Math.floor((y.length + 2 * pad - nfft) / hop);
  const re = new Float64Array(nfft), im = new Float64Array(nfft);
  for (let t = 0; t < nFrames; t++) {
    const start = t * hop - pad;
    for (let j = 0; j < nfft; j++) {
      const i = start + j;
      re[j] = i >= 0 && i < y.length ? y[i] * (window ? window[j] : 1) : 0;
      im[j] = 0;
    }
    fft(re, im);
    cb(t, re, im);
  }
  return nFrames;
}

/** |hybrid_cqt| -> { data: Float32Array(T*288), T } (zeilenweise: Frame t, Bin b) */
export function hybridCQT(y, tuning, onProgress) {
  const fmin = FMIN * Math.pow(2, tuning / BPO);
  const freqs = Array.from({ length: NBINS }, (_, i) => fmin * Math.pow(2, i / BPO));
  const { lengths } = waveletLengths(freqs, SR);
  let nPs = 0;
  for (const L of lengths) if (Math.pow(2, Math.ceil(Math.log2(L))) < 2 * HOP) nPs++;
  const nFull = NBINS - nPs;
  const nFramesTotal = 1 + Math.floor(y.length / HOP);

  // pseudo-CQT
  const ps = filterFFT(SR, freqs.slice(nFull), HOP);
  const psOut = new Float32Array(nFramesTotal * nPs);
  const win = hann(ps.nfft);
  const sq = Math.sqrt(ps.nfft);
  const nb = ps.nfft / 2 + 1;
  const mag = new Float64Array(nb);
  const absRows = ps.rows.map((r) => ({ idx: r.idx, w: r.re.map((v, k) => Math.hypot(v, r.im[k])) }));
  const nPsFrames = stftEach(y, ps.nfft, HOP, win, (t, re, im) => {
    if (t >= nFramesTotal) return;
    for (let k = 0; k < nb; k++) mag[k] = Math.hypot(re[k], im[k]);
    for (let b = 0; b < nPs; b++) {
      const { idx, w } = absRows[b];
      let acc = 0;
      for (let j = 0; j < idx.length; j++) acc += w[j] * mag[idx[j]];
      psOut[t * nPs + b] = acc / sq;
    }
  });
  onProgress && onProgress(0.2);

  // volle CQT, oktavweise mit Dezimierung
  const ff = freqs.slice(0, nFull);
  const { cutoff } = waveletLengths(ff, SR);
  const nOct = Math.ceil(nFull / BPO);
  const c1 = Math.max(0, Math.ceil(Math.log2(SR / 2 / cutoff)) - 1 - 1);
  let twos = 0, h = HOP;
  while (h % 2 === 0) { twos++; h /= 2; }
  const c2 = Math.max(0, twos - nOct + 1);
  const ds = Math.min(c1, c2);
  let myY = y, mySr = SR, myHop = HOP;
  for (let i = 0; i < ds; i++) { myY = downsample2(myY); mySr /= 2; myHop /= 2; }
  const srBase = mySr;
  const { lengths: Lb } = waveletLengths(ff, srBase);
  const fullOut = new Float32Array(nFramesTotal * nFull);
  let minT = Math.min(nFramesTotal, nPsFrames);
  for (let o = 0; o < nOct; o++) {
    const hi = nFull - BPO * o, lo = Math.max(0, hi - BPO);
    const fb = filterFFT(mySr, ff.slice(lo, hi));
    const g = Math.sqrt(srBase / mySr);
    const nT = stftEach(myY, fb.nfft, myHop, null, (t, re, im) => {
      if (t >= nFramesTotal) return;
      for (let b = 0; b < fb.rows.length; b++) {
        const r = fb.rows[b];
        let ar = 0, ai = 0;
        for (let j = 0; j < r.idx.length; j++) {
          const k = r.idx[j];
          ar += r.re[j] * re[k] - r.im[j] * im[k];
          ai += r.re[j] * im[k] + r.im[j] * re[k];
        }
        const bin = lo + b;
        fullOut[t * nFull + bin] = (g * Math.hypot(ar, ai)) / Math.sqrt(Lb[bin]);
      }
    });
    minT = Math.min(minT, nT);
    if (o < nOct - 1) {
      const fNext = ff[lo - 1];
      if (myHop % 2 === 0 && fNext <= mySr / 5) { myHop /= 2; mySr /= 2; myY = downsample2(myY); }
    }
    onProgress && onProgress(0.2 + (0.8 * (o + 1)) / nOct);
  }
  const T = minT;
  const data = new Float32Array(T * NBINS);
  for (let t = 0; t < T; t++) {
    data.set(fullOut.subarray(t * nFull, (t + 1) * nFull), t * NBINS);
    data.set(psOut.subarray(t * nPs, (t + 1) * nPs), t * NBINS + nFull);
  }
  return { data, T, bins: NBINS };
}

// ---------- Stimmung (librosa.estimate_tuning, bins_per_octave=36) ----------
export function estimateTuning(y, bpo = BPO, nfft = 2048) {
  const hop = nfft / 4;
  const win = hann(nfft);
  const nb = nfft / 2 + 1;
  const kLo = Math.ceil((150 * nfft) / SR), kHi = Math.ceil((4000 * nfft) / SR); // f in [150, 4000)
  const pitches = [], mags = [];
  const S = new Float64Array(nb);
  stftEach(y, nfft, hop, win, (t, re, im) => {
    let mx = 0;
    for (let k = 0; k < nb; k++) { S[k] = Math.hypot(re[k], im[k]); if (S[k] > mx) mx = S[k]; }
    const ref = 0.1 * mx;
    for (let k = Math.max(1, kLo); k < Math.min(kHi, nb - 1); k++) {
      const c = S[k];
      if (!(c > S[k - 1] && c >= S[k + 1] && c > ref)) continue;
      const p = S[k + 1], m = S[k - 1];
      const a = p + m - 2 * c, b = 0.5 * (p - m);
      const shift = Math.abs(b) < Math.abs(a) ? -b / a : 0;
      const pitch = ((k + shift) * SR) / nfft;
      if (pitch > 0) { pitches.push(pitch); mags.push(c + 0.5 * b * shift); }
    }
  });
  if (!pitches.length) return 0;
  const sorted = Float64Array.from(mags).sort();
  const n = sorted.length;
  const thr = n % 2 ? sorted[(n - 1) / 2] : 0.5 * (sorted[n / 2 - 1] + sorted[n / 2]);
  const counts = new Int32Array(100);
  for (let i = 0; i < pitches.length; i++) {
    if (mags[i] < thr) continue;
    let r = (bpo * Math.log2(pitches[i] / 27.5)) % 1;
    if (r < 0) r += 1;
    if (r >= 0.5) r -= 1;
    let bi = Math.floor((r + 0.5) / 0.01 + 1e-9);
    if (bi > 99) bi = 99;
    if (bi < 0) bi = 0;
    counts[bi]++;
  }
  let best = 0;
  for (let i = 1; i < 100; i++) if (counts[i] > counts[best]) best = i;
  return -0.5 + best * 0.01;
}

// ---------- Onset-Stärke und Beat-Tracking (librosa.beat.beat_track) ----------
function hzToMel(f) {
  const fsp = 200 / 3, minLogHz = 1000, minLogMel = minLogHz / fsp, step = Math.log(6.4) / 27;
  return f >= minLogHz ? minLogMel + Math.log(f / minLogHz) / step : f / fsp;
}
function melToHz(m) {
  const fsp = 200 / 3, minLogHz = 1000, minLogMel = minLogHz / fsp, step = Math.log(6.4) / 27;
  return m >= minLogMel ? minLogHz * Math.exp(step * (m - minLogMel)) : fsp * m;
}
function melFilterbank(nMels = 128, nfft = 2048, sr = SR) {
  const nb = nfft / 2 + 1;
  const fft = Array.from({ length: nb }, (_, k) => (k * sr) / 2 / (nb - 1));
  const mMax = hzToMel(sr / 2);
  const melF = Array.from({ length: nMels + 2 }, (_, i) => melToHz((mMax * i) / (nMels + 1)));
  const rows = [];
  for (let i = 0; i < nMels; i++) {
    const enorm = 2 / (melF[i + 2] - melF[i]);
    const d0 = melF[i + 1] - melF[i], d1 = melF[i + 2] - melF[i + 1];
    const idx = [], w = [];
    for (let k = 0; k < nb; k++) {
      const lower = (fft[k] - melF[i]) / d0, upper = (melF[i + 2] - fft[k]) / d1;
      const v = Math.max(0, Math.min(lower, upper));
      if (v > 0) { idx.push(k); w.push(v * enorm); }
    }
    rows.push({ idx, w });
  }
  return rows;
}

function median(arr) {
  const s = Float64Array.from(arr).sort();
  const n = s.length;
  return n % 2 ? s[(n - 1) / 2] : 0.5 * (s[n / 2 - 1] + s[n / 2]);
}

/** Onset-Hüllkurve wie librosa.onset.onset_strength(aggregate=np.median) */
export function onsetStrength(y) {
  const nfft = 2048, hop = HOP, nMels = 128;
  const fb = melFilterbank(nMels, nfft);
  const win = hann(nfft);
  const nb = nfft / 2 + 1;
  const P = new Float64Array(nb);
  const frames = [];
  let gmax = -Infinity;
  stftEach(y, nfft, hop, win, (t, re, im) => {
    for (let k = 0; k < nb; k++) P[k] = re[k] * re[k] + im[k] * im[k];
    const m = new Float64Array(nMels);
    for (let i = 0; i < nMels; i++) {
      const { idx, w } = fb[i];
      let acc = 0;
      for (let j = 0; j < idx.length; j++) acc += w[j] * P[idx[j]];
      m[i] = 10 * Math.log10(Math.max(1e-10, acc));
      if (m[i] > gmax) gmax = m[i];
    }
    frames.push(m);
  });
  const floor = gmax - 80;
  for (const m of frames) for (let i = 0; i < nMels; i++) if (m[i] < floor) m[i] = floor;
  const T = frames.length;
  const env = new Float64Array(T);
  const pad = 1 + nfft / (2 * hop);
  const d = new Float64Array(nMels);
  for (let t = 1; t < T; t++) {
    for (let i = 0; i < nMels; i++) d[i] = Math.max(0, frames[t][i] - frames[t - 1][i]);
    const o = t - 1 + pad;
    if (o < T) env[o] = median(d);
  }
  return env;
}

/** Tempo wie librosa.feature.tempo (Autokorrelation, log-normaler Prior um 120 BPM) */
export function estimateTempo(env, startBpm = 120) {
  const winLen = Math.floor((8.0 * SR) / HOP);
  const n = env.length, half = winLen >> 1;
  // linear_ramp-Padding auf 0
  const padded = new Float64Array(n + 2 * half);
  for (let i = 0; i < half; i++) {
    padded[i] = (env[0] * i) / half;
    padded[half + n + i] = env[n - 1] * (1 - (i + 1) / half);
  }
  padded.set(env, half);
  const win = hann(winLen);
  const nfft = 1024;
  const acc = new Float64Array(winLen);
  const re = new Float64Array(nfft), im = new Float64Array(nfft);
  for (let t = 0; t < n; t++) {
    re.fill(0); im.fill(0);
    for (let j = 0; j < winLen; j++) re[j] = padded[t + j] * win[j];
    fft(re, im);
    for (let k = 0; k < nfft; k++) { re[k] = re[k] * re[k] + im[k] * im[k]; im[k] = 0; }
    // inverse FFT über konjugierte Vorwärts-FFT (Ergebnis reell)
    fft(re, im);
    let mx = 0;
    for (let k = 0; k < winLen; k++) mx = Math.max(mx, Math.abs(re[k] / nfft));
    if (mx > 0) for (let k = 0; k < winLen; k++) acc[k] += re[k] / nfft / mx;
  }
  let best = -1, bestScore = -Infinity;
  for (let k = 1; k < winLen; k++) {
    const bpm = (60 * SR) / (HOP * k);
    if (bpm >= 320) continue;
    const prior = -0.5 * Math.pow(Math.log2(bpm) - Math.log2(startBpm), 2);
    const s = Math.log1p((1e6 * acc[k]) / n) + prior;
    if (s > bestScore) { bestScore = s; best = k; }
  }
  return best > 0 ? (60 * SR) / (HOP * best) : startBpm;
}

/** Beat-Frames wie librosa.beat.beat_track (DP nach Ellis, tightness 100, trim) */
export function beatTrack(y) {
  const env = onsetStrength(y);
  const N = env.length;
  if (!env.some((v) => v > 0)) return { tempo: 0, beats: [] };
  const bpm = estimateTempo(env);
  const frameRate = SR / HOP;
  const fpb = Math.round((frameRate * 60) / bpm);
  // normalisieren (std, ddof=1)
  let mean = 0;
  for (const v of env) mean += v;
  mean /= N;
  let sd = 0;
  for (const v of env) sd += (v - mean) * (v - mean);
  sd = Math.sqrt(sd / (N - 1));
  const on = env.map((v) => v / (sd + 1e-300));
  // lokale Bewertung: Faltung mit Gauß-Fenster
  const K = 2 * fpb + 1;
  const w = new Float64Array(K);
  for (let k = 0; k < K; k++) w[k] = Math.exp(-0.5 * Math.pow(((k - fpb) * 32) / fpb, 2));
  const local = new Float64Array(N);
  for (let i = 0; i < N; i++) {
    let s = 0;
    for (let k = Math.max(0, i + (K >> 1) - N + 1); k < Math.min(i + (K >> 1), K); k++) s += w[k] * on[i + (K >> 1) - k];
    local[i] = s;
  }
  // dynamische Programmierung
  let lmax = -Infinity;
  for (const v of local) if (v > lmax) lmax = v;
  const thresh = 0.01 * lmax;
  const back = new Int32Array(N), cum = new Float64Array(N);
  let first = true;
  const lf = Math.log(fpb);
  for (let i = 0; i < N; i++) {
    let bestS = -Infinity, loc = -1;
    for (let l = i - Math.round(fpb / 2); l > Math.trunc(i - 2 * fpb - 1); l--) {
      if (l < 0) break;
      const s = cum[l] - 100 * Math.pow(Math.log(i - l) - lf, 2);
      if (s > bestS) { bestS = s; loc = l; }
    }
    cum[i] = loc >= 0 ? local[i] + bestS : local[i];
    if (first && local[i] < thresh) back[i] = -1;
    else { back[i] = loc; first = false; }
  }
  // letzter Beat: lokales Maximum über halbem Median der lokalen Maxima
  const isMax = new Uint8Array(N);
  for (let i = 0; i < N; i++) {
    const l = i > 0 ? cum[i - 1] : cum[0], r = i < N - 1 ? cum[i + 1] : cum[N - 1];
    isMax[i] = cum[i] > l && cum[i] >= r ? 1 : 0;
  }
  const maxVals = [];
  for (let i = 0; i < N; i++) if (isMax[i]) maxVals.push(cum[i]);
  const thr = maxVals.length ? 0.5 * median(maxVals) : 0;
  let tail = N - 1;
  for (let n = N - 1; n >= 0; n--) if (isMax[n] && cum[n] >= thr) { tail = n; break; }
  const isBeat = new Uint8Array(N);
  for (let n = tail; n >= 0; n = back[n]) isBeat[n] = 1;
  // trim: schwache Beats am Anfang und Ende entfernen
  const bl = [];
  for (let i = 0; i < N; i++) if (isBeat[i]) bl.push(local[i]);
  const hw = [0, 0.5, 1, 0.5, 0];
  let ss = 0;
  for (let i = 0; i < bl.length; i++) {
    let s = 0;
    for (let k = 0; k < 5; k++) { const j = i + 2 - k; if (j >= 0 && j < bl.length) s += hw[k] * bl[j]; }
    ss += s * s;
  }
  const trimThr = bl.length ? 0.5 * Math.sqrt(ss / bl.length) : 0;
  for (let n = 0; n < N && local[n] <= trimThr; n++) isBeat[n] = 0;
  for (let n = N - 1; n >= 0 && local[n] <= trimThr; n--) isBeat[n] = 0;
  const beats = [];
  for (let i = 0; i < N; i++) if (isBeat[i]) beats.push(i);
  return { tempo: bpm, beats };
}

// ---------- Tonart (Krumhansl-Kessler) aus dem CQT der Erkennung ----------
const KK_MAJ = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88];
const KK_MIN = [6.33, 2.68, 3.52, 5.38, 2.6, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17];

function corr(a, b) {
  const n = a.length;
  const ma = a.reduce((s, v) => s + v, 0) / n, mb = b.reduce((s, v) => s + v, 0) / n;
  let num = 0, da = 0, db = 0;
  for (let i = 0; i < n; i++) { num += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2; }
  return num / Math.sqrt(da * db || 1e-300);
}

export function estimateKey(chromaSum) {
  let best = [0, "major", -2];
  for (const [mode, prof] of [["major", KK_MAJ], ["minor", KK_MIN]]) {
    for (let t = 0; t < 12; t++) {
      const rolled = prof.map((_, i) => prof[(i - t + 12) % 12]);
      const r = corr(chromaSum, rolled);
      if (r > best[2]) best = [t, mode, r];
    }
  }
  return { tonic: best[0], mode: best[1] };
}

/** Energiegewichtetes Voll-Chroma (C2–C7) aus dem CQT (36 Bins/Oktave ab F#0, MIDI 18). */
export function chromaFromCQT(cqt, T, y) {
  const NS = 96, base = 18;               // Halbtöne MIDI 18 … 113
  let cmax = 0;
  for (let i = 0; i < cqt.length; i++) if (cqt[i] > cmax) cmax = cqt[i];
  // RMS je Frame (wie librosa.feature.rms, center)
  const rms = new Float64Array(T);
  let rmax = 0;
  for (let t = 0; t < T; t++) {
    let s = 0, n = 0;
    for (let i = t * HOP - 1024; i < t * HOP + 1024; i++) { const v = i >= 0 && i < y.length ? y[i] : 0; s += v * v; n++; }
    rms[t] = Math.sqrt(s / n);
    if (rms[t] > rmax) rmax = rms[t];
  }
  const sum = new Float64Array(12);
  const P = new Float64Array(NS);
  for (let t = 0; t < T; t++) {
    const row = t * 288;
    for (let k = 0; k < NS; k++) {
      const c = cqt[row + 3 * k];
      const l = k > 0 ? cqt[row + 3 * k - 1] : c, r = cqt[row + 3 * k + 1];
      P[k] = Math.log1p((100 * (c + 0.5 * Math.min(l, r))) / (cmax + 1e-9));
    }
    const lo = 24 - base, hi = 107 - base;   // Median über C1 … B7
    const med = median(P.subarray(lo, hi + 1));
    const ch = new Float64Array(12);
    for (let m = 36; m <= 96; m++) ch[m % 12] += Math.max(0, P[m - base] - med);
    let nrm = 0;
    for (const v of ch) nrm += v * v;
    nrm = Math.sqrt(nrm) + 1e-9;
    const wgt = rms[t] / (rmax + 1e-9);
    for (let i = 0; i < 12; i++) sum[i] += (ch[i] / nrm) * wgt;
  }
  return sum;
}

// ---------- Tonart wie die Python-Version: HPSS -> CQT (C1 … B7) -> Voll-Chroma ----------
function quickMedian(buf, n) { // Median von buf[0..n) (n ungerade), verändert buf
  let lo = 0, hi = n - 1;
  const k = n >> 1;
  while (hi > lo) {
    const pivot = buf[(lo + hi) >> 1];
    let i = lo, j = hi;
    while (i <= j) {
      while (buf[i] < pivot) i++;
      while (buf[j] > pivot) j--;
      if (i <= j) { const t = buf[i]; buf[i] = buf[j]; buf[j] = t; i++; j--; }
    }
    if (k <= j) hi = j; else if (k >= i) lo = i; else break;
  }
  return buf[k];
}
const reflectIdx = (i, n) => { // scipy.ndimage mode 'reflect' (d c b a | a b c d | d c b a)
  while (i < 0 || i >= n) i = i < 0 ? -i - 1 : 2 * n - i - 1;
  return i;
};

/** Harmonischer Anteil wie librosa.effects.hpss(y, margin=2.0)[0] */
export function hpssHarmonic(y, margin = 2.0, onProgress) {
  const nfft = 2048, hop = 512, nb = nfft / 2 + 1, K = 31, h = K >> 1;
  const win = hann(nfft);
  const frames = [];
  stftEach(y, nfft, hop, win, (t, re, im) => { frames.push([re.slice(0, nb), im.slice(0, nb)]); });
  const T = frames.length;
  const S = new Float32Array(T * nb);           // |X|, zeilenweise je Frame
  for (let t = 0; t < T; t++) for (let k = 0; k < nb; k++) S[t * nb + k] = Math.hypot(frames[t][0][k], frames[t][1][k]);
  const buf = new Float64Array(K);
  const out = new Float32Array(y.length + nfft);
  const wss = new Float64Array(y.length + nfft);
  const re = new Float64Array(nfft), im = new Float64Array(nfft);
  for (let t = 0; t < T; t++) {
    for (let k = 0; k < nb; k++) {
      for (let j = 0; j < K; j++) buf[j] = S[reflectIdx(t + j - h, T) * nb + k];
      const harm = quickMedian(buf, K);
      for (let j = 0; j < K; j++) buf[j] = S[t * nb + reflectIdx(k + j - h, nb)];
      const perc = quickMedian(buf, K) * margin;
      const Z = Math.max(harm, perc);
      let m = 0;
      if (Z >= 1.1754944e-38) { const a = (harm / Z) ** 2, b = (perc / Z) ** 2; m = a / (a + b); }
      re[k] = frames[t][0][k] * m; im[k] = frames[t][1][k] * m;
    }
    // inverse FFT (hermitesch ergänzen, konjugiert vorwärts)
    for (let k = 1; k < nb - 1; k++) { re[nfft - k] = re[k]; im[nfft - k] = -im[k]; }
    for (let k = 0; k < nfft; k++) im[k] = -im[k];
    fft(re, im);
    const off = t * hop;
    for (let j = 0; j < nfft; j++) {
      const idx = off + j;
      if (idx < out.length) { out[idx] += (re[j] / nfft) * win[j]; wss[idx] += win[j] * win[j]; }
    }
    if (onProgress && t % 500 === 0) onProgress(t / T);
  }
  const yh = new Float32Array(y.length);
  const pad = nfft >> 1;
  for (let i = 0; i < y.length; i++) {
    const w = wss[i + pad];
    yh[i] = w > 1.1754944e-38 ? out[i + pad] / w : out[i + pad];
  }
  return yh;
}

/** |librosa.cqt| (volle CQT, ohne pseudo-Teil) -> {data (T x nbins), T} */
export function cqtFull(y, fminHz, nbins, tuningBins) {
  const fmin = fminHz * Math.pow(2, tuningBins / BPO);
  const freqs = Array.from({ length: nbins }, (_, i) => fmin * Math.pow(2, i / BPO));
  const { cutoff } = waveletLengths(freqs, SR);
  const nOct = Math.ceil(nbins / BPO);
  const c1 = Math.max(0, Math.ceil(Math.log2(SR / 2 / cutoff)) - 1 - 1);
  let twos = 0, hh = HOP;
  while (hh % 2 === 0) { twos++; hh /= 2; }
  const ds = Math.min(c1, Math.max(0, twos - nOct + 1));
  let myY = y, mySr = SR, myHop = HOP;
  for (let i = 0; i < ds; i++) { myY = downsample2(myY); mySr /= 2; myHop /= 2; }
  const srBase = mySr;
  const { lengths: Lb } = waveletLengths(freqs, srBase);
  const nT = 1 + Math.floor(y.length / HOP);
  const out = new Float32Array(nT * nbins);
  let minT = nT;
  for (let o = 0; o < nOct; o++) {
    const hi = nbins - BPO * o, lo = Math.max(0, hi - BPO);
    const fb = filterFFT(mySr, freqs.slice(lo, hi));
    const g = Math.sqrt(srBase / mySr);
    const n = stftEach(myY, fb.nfft, myHop, null, (t, re, im) => {
      if (t >= nT) return;
      for (let b = 0; b < fb.rows.length; b++) {
        const r = fb.rows[b];
        let ar = 0, ai = 0;
        for (let j = 0; j < r.idx.length; j++) {
          const k = r.idx[j];
          ar += r.re[j] * re[k] - r.im[j] * im[k];
          ai += r.re[j] * im[k] + r.im[j] * re[k];
        }
        out[t * nbins + lo + b] = (g * Math.hypot(ar, ai)) / Math.sqrt(Lb[lo + b]);
      }
    });
    minT = Math.min(minT, n);
    if (o < nOct - 1) {
      const fNext = freqs[lo - 1];
      if (myHop % 2 === 0 && fNext <= mySr / 5) { myHop /= 2; mySr /= 2; myY = downsample2(myY); }
    }
  }
  return { data: out.subarray(0, minT * nbins), T: minT };
}

/** Tonart wie features.extract + estimate_key der Python-Version (yNorm: auf Spitze 1 normiert) */
export function keyLikePython(yNorm, onProgress) {
  const yh = hpssHarmonic(yNorm, 2.0, onProgress);
  const tuning = estimateTuning(yh, 12);                      // Halbton-Bruchteile
  const FMIN_MIDI = 24, NB = 252;
  const fminHz = 440 * Math.pow(2, (FMIN_MIDI - 1 / 3 - 69) / 12);
  const { data: C, T } = cqtFull(yh, fminHz, NB, tuning * BPO / 12);
  let cmax = 0;
  for (let i = 0; i < C.length; i++) if (C[i] > cmax) cmax = C[i];
  const NS = 84;
  const rms = new Float64Array(T);
  let rmax = 0;
  for (let t = 0; t < T; t++) {
    let s = 0;
    for (let i = t * HOP - 1024; i < t * HOP + 1024; i++) { const v = i >= 0 && i < yNorm.length ? yNorm[i] : 0; s += v * v; }
    rms[t] = Math.sqrt(s / 2048);
    if (rms[t] > rmax) rmax = rms[t];
  }
  const sum = new Float64Array(12);
  const P = new Float64Array(NS), tmp = new Float64Array(NS);
  for (let t = 0; t < T; t++) {
    for (let k = 0; k < NS; k++) {
      const a = C[t * NB + 3 * k], b = C[t * NB + 3 * k + 1], c = C[t * NB + 3 * k + 2];
      P[k] = Math.log1p((100 * (b + 0.5 * Math.min(a, c))) / (cmax + 1e-9));
    }
    tmp.set(P);
    const med = median(tmp);
    const full = new Float64Array(12);
    for (let m = 36; m <= 96; m++) { const i = m - FMIN_MIDI; if (i < NS) full[m % 12] += Math.max(0, P[i] - med); }
    let nrm = 0;
    for (const v of full) nrm += v * v;
    nrm = Math.sqrt(nrm) + 1e-9;
    const w = rms[t] / (rmax + 1e-9);
    for (let i = 0; i < 12; i++) sum[i] += (full[i] / nrm) * w;
  }
  return estimateKey(sum);
}
