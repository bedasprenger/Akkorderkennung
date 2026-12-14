// Komplette Erkennung in JS (onnxruntime-web, WASM, 1 Thread wie im Handy) gegen Python (pipeline.analyze ml)
import fs from 'fs';
import * as ort from 'onnxruntime-web';
import { analyzeAudio } from '../www/js/analyze.js';
ort.env.wasm.numThreads = 1;
const vocab = JSON.parse(fs.readFileSync('www/model/chord_vocab.json'));
const sess = await ort.InferenceSession.create(fs.readFileSync('www/model/chordnet.onnx'), { executionProviders: ['wasm'] });
const runModel = async (data, T) => {
  const out = await sess.run({ cqt: new ort.Tensor('float32', data, [T, 288]) });
  const probs = {}, dims = {};
  for (const k of ['triad', 'bass', 's7', 's9', 's11', 's13']) { probs[k] = out[k].data; dims[k] = out[k].dims[1]; }
  return { probs, dims };
};
let fails = 0;
const files = process.argv.slice(2).length ? process.argv.slice(2) : ['angels-dream-c-dur', 'michele-a-moll', 'patterns-f-dur', 'stadtfunk-c-dur'];
for (const s of files) {
  const y = new Float32Array(fs.readFileSync(`/home/claude/testaudio/${s}.f32`).buffer.slice(0));
  const t0 = Date.now();
  const a = await analyzeAudio(y, { runModel, vocab });
  const ms = Date.now() - t0;
  const ref = JSON.parse(fs.readFileSync(`/home/claude/ref/${s}.analysis.json`));
  // Grenzen dürfen um einen Frame (23 ms) abweichen: WASM rechnet in float32 leicht anders als PyTorch
  const sig = (c) => c.map((x) => `${x.root},${x.quality},${x.bass}`).join('|');
  const chordsOk = sig(a.chords) === sig(ref.chords) &&
    a.chords.every((x, i) => Math.abs(x.start - ref.chords[i].start) < 0.05 && Math.abs(x.end - ref.chords[i].end) < 0.05);
  const beatsOk = JSON.stringify(a.beats) === JSON.stringify(ref.beats);
  const keyOk = a.key.tonic === ref.key.tonic && a.key.mode === ref.key.mode;
  if (!chordsOk || !beatsOk || !keyOk) fails++;
  console.log(s, `${ms} ms`, 'chords', chordsOk, 'beats', beatsOk, 'tempo', a.tempo, ref.tempo, 'key', a.key, ref.key.name, keyOk ? 'ok' : 'ABWEICHUNG',
    'heap', Math.round(process.memoryUsage().rss / 1e6), 'MB');
}
process.exit(fails ? 1 : 0);
