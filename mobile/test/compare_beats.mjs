import fs from 'fs';
import { beatTrack, HOP, SR } from '../www/js/dsp.js';
for (const s of ['angels-dream-c-dur','michele-a-moll','patterns-f-dur','stadtfunk-c-dur']) {
  const y = new Float32Array(fs.readFileSync(`/home/claude/testaudio/${s}.f32`).buffer.slice(0));
  let pk = 0; for (const v of y) pk = Math.max(pk, Math.abs(v)); for (let i = 0; i < y.length; i++) y[i] /= pk;
  const t0 = Date.now();
  const { tempo, beats } = beatTrack(y);
  const ref = JSON.parse(fs.readFileSync(`/home/claude/ref/${s}.analysis.json`));
  const bt = beats.map(b => +(b * HOP / SR).toFixed(3));
  const same = bt.filter(b => ref.beats.some(r => Math.abs(r - b) < 0.03)).length;
  console.log(s, Date.now() - t0, 'ms tempo', tempo.toFixed(2), ref.tempo, 'beats', bt.length, ref.beats.length, 'match', same);
}
