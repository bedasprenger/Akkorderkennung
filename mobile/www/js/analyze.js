// Gesamte Erkennung wie ml_backend.analyze (ohne Hybrid): Audio (mono, 22050 Hz) ->
// Akkordabschnitte, Beats, Tempo, Tonart. Läuft im Web Worker (worker.js) oder in Node (Tests).
import { SR, HOP, estimateTuning, hybridCQT, beatTrack, keyLikePython } from "./dsp.js";
import { decodeChords } from "./xhmm.js";
import { parseHarte, chordSymbol } from "./theory.js";
import { mergeShort } from "./bars.js";

/**
 * y: Float32Array (mono, 22050 Hz, unverändert wie librosa.load)
 * runModel: async (cqtData, T) -> { probs: {triad,...}, dims: {triad,...} }
 * vocab: chord_vocab.json
 */
export async function analyzeAudio(y, { runModel, vocab, onProgress = () => {} }) {
  const duration = y.length / SR;
  if (y.length < SR) throw new Error("Die Audiodatei ist kürzer als eine Sekunde.");
  let peak = 0;
  for (let i = 0; i < y.length; i++) { const a = Math.abs(y[i]); if (a > peak) peak = a; }
  if (peak < 1e-4) throw new Error("Die Audiodatei ist (fast) still.");

  onProgress(0.02, "Stimmung schätzen …");
  const tuning = estimateTuning(y);
  onProgress(0.05, "Spektrum berechnen …");
  const { data, T } = hybridCQT(y, tuning, (p) => onProgress(0.05 + 0.2 * p, "Spektrum berechnen …"));
  onProgress(0.25, "Erkennungsmodell läuft …");
  const { probs, dims } = await runModel(data, T);
  onProgress(0.8, "Akkordfolge bestimmen …");
  const raw = decodeChords(probs, dims, T, vocab, HOP / SR);
  let segs = raw.map((r) => {
    const { root, quality, bass } = parseHarte(r.chord);
    return { start: r.start, end: r.end, root, quality, bass, confidence: 1.0, alternatives: [] };
  });
  segs = mergeShort(segs, 0.4);

  onProgress(0.86, "Takt und Tempo …");
  const yn = new Float32Array(y.length);
  for (let i = 0; i < y.length; i++) yn[i] = y[i] / peak;
  const { tempo, beats } = beatTrack(yn);
  onProgress(0.9, "Tonart …");
  const { tonic, mode } = keyLikePython(yn, (p) => onProgress(0.9 + 0.09 * p, "Tonart …"));
  onProgress(1, "Fertig");
  return toDict({ duration, tempo, beats: beats.map((b) => (b * HOP) / SR), tuning_cents: (100 * tuning) / 3,
    tonic, mode, segments: segs });
}

const r = (x, d) => Number(x.toFixed(d));

/** gleiches JSON-Format wie export.to_dict in Python (Windows-Cache und Mobil austauschbar) */
export function toDict(a) {
  return {
    file: a.file ?? "", duration: r(a.duration, 3), tempo: r(a.tempo, 2),
    key: { tonic: a.tonic, mode: a.mode },
    tuning_cents: r(a.tuning_cents, 1), backend: "ml",
    beats: a.beats.map((b) => r(b, 3)),
    chords: a.segments.map((s) => ({
      start: r(s.start, 3), end: r(s.end, 3),
      symbol: chordSymbol(s.root, s.quality, s.bass, a.tonic, a.mode),
      root: s.root, quality: s.quality, bass: s.bass,
      confidence: s.confidence, alternatives: s.alternatives,
    })),
    notes: ["lv-chordia, Vokabular 'full' (ONNX, Android)"],
    sections: [],
  };
}
