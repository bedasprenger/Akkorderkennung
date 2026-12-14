// Web Worker: Akkorderkennung im Hintergrund (ONNX-Modell über onnxruntime-web, WASM).
import * as ort from "../lib/ort.wasm.bundle.min.mjs";
import { analyzeAudio } from "./analyze.js";

ort.env.wasm.wasmPaths = new URL("../lib/", import.meta.url).href;
ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;

let session = null, vocab = null;

async function init() {
  if (session) return;
  const [model, voc] = await Promise.all([
    fetch(new URL("../model/chordnet.onnx", import.meta.url)).then((r) => r.arrayBuffer()),
    fetch(new URL("../model/chord_vocab.json", import.meta.url)).then((r) => r.json()),
  ]);
  session = await ort.InferenceSession.create(model, { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
  vocab = voc;
}

self.onmessage = async (ev) => {
  const { id, y } = ev.data;
  const progress = (p, text) => self.postMessage({ id, type: "progress", p, text });
  try {
    progress(0, "Modell laden …");
    await init();
    const runModel = async (data, T) => {
      // Fortschritt grob schätzen, solange das Modell rechnet
      const t0 = Date.now(), est = Math.max(3000, T * 3.5);
      const timer = setInterval(() => progress(0.25 + 0.55 * Math.min(0.97, (Date.now() - t0) / est), "Erkennungsmodell läuft …"), 400);
      try {
        const out = await session.run({ cqt: new ort.Tensor("float32", data, [T, 288]) });
        const probs = {}, dims = {};
        for (const k of ["triad", "bass", "s7", "s9", "s11", "s13"]) { probs[k] = out[k].data; dims[k] = out[k].dims[1]; }
        return { probs, dims };
      } finally { clearInterval(timer); }
    };
    const result = await analyzeAudio(y, { runModel, vocab, onProgress: progress });
    self.postMessage({ id, type: "done", result });
  } catch (e) {
    self.postMessage({ id, type: "error", message: String(e && e.message ? e.message : e) });
  }
};
