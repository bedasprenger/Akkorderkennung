import fs from 'fs';
import * as ort from 'onnxruntime-node';
import { hybridCQT, estimateTuning, HOP, SR } from '/home/claude/akkorderkennung/mobile/www/js/dsp.js';
import { decodeChords } from '/home/claude/akkorderkennung/mobile/www/js/xhmm.js';
const vocab = JSON.parse(fs.readFileSync('/home/claude/akkorderkennung/mobile/www/model/chord_vocab.json'));
const sess = await ort.InferenceSession.create('/home/claude/akkorderkennung/mobile/www/model/chordnet.onnx');
for (const s of ['angels-dream-c-dur','michele-a-moll','patterns-f-dur','stadtfunk-c-dur']) {
  const y = new Float32Array(fs.readFileSync(`/home/claude/testaudio/${s}.f32`).buffer.slice(0));
  let t0 = Date.now();
  const tun = estimateTuning(y);
  const { data, T } = hybridCQT(y, tun);
  const t1 = Date.now();
  const out = await sess.run({ cqt: new ort.Tensor('float32', data, [T, 288]) });
  const t2 = Date.now();
  const probs = {}, dims = {};
  for (const k of ['triad','bass','s7','s9','s11','s13']) { probs[k] = out[k].data; dims[k] = out[k].dims[1]; }
  const segs = decodeChords(probs, dims, T, vocab, HOP / SR);
  const t3 = Date.now();
  const ref = JSON.parse(fs.readFileSync(`/home/claude/testaudio/${s}.lab.json`));
  // frame-weise Übereinstimmung (10 ms Raster)
  const at = (L, t) => { for (const x of L) if (t >= (x.start ?? x.start_time) && t < (x.end ?? x.end_time)) return x.chord; return 'N'; };
  let ok = 0, n = 0;
  for (let t = 0; t < 89; t += 0.01) { n++; if (at(segs, t) === at(ref, t)) ok++; }
  console.log(s, 'tuning', tun.toFixed(2), 'cqt', t1-t0, 'ms onnx', t2-t1, 'ms dec', t3-t2, 'ms', 'segs', segs.length, ref.length, 'agree', (100*ok/n).toFixed(1)+'%');
  if (ok/n < 0.99) { console.log(segs.slice(0,12).map(x=>x.start+' '+x.chord).join(' | ')); console.log(ref.slice(0,12).map(x=>x.start_time+' '+x.chord).join(' | ')); }
}
