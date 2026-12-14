// Parität Takte/Voicings/Leadsheet/MIDI mit der Python-Version (Referenzen aus tools/reference_analysis.py)
import fs from 'fs';
import { buildBars } from '../www/js/bars.js';
import { voiceBars } from '../www/js/theory.js';
import { buildLeadsheetHtml, buildMidi } from '../www/js/sheet.js';
const REF = new URL('./fixtures', import.meta.url).pathname;   // erzeugt mit tools/reference_analysis.py
const cases = ['angels-dream-c-dur', 'michele-a-moll', 'patterns-f-dur', 'stadtfunk-c-dur'].map((s) => [s, `${REF}/${s}.analysis.json`]);
let fails = 0;
const close = (a, b) => JSON.stringify(a, (k, v) => typeof v === 'number' ? +v.toFixed(6) : v) === JSON.stringify(b, (k, v) => typeof v === 'number' ? +v.toFixed(6) : v);
for (const [stem, path] of cases) {
  const a = JSON.parse(fs.readFileSync(path));
  const segs = a.chords.map(c => ({ start: c.start, end: c.end, root: c.root, quality: c.quality, bass: c.bass, confidence: c.confidence, alternatives: c.alternatives }));
  const ref = JSON.parse(fs.readFileSync(`${REF}/${stem}.grid.json`));
  for (const [key, meter, tf] of [['None_None', null, null], ['3_None', 3, null], ['4_2.0', 4, 2.0], ['None_0.5', null, 0.5]]) {
    const g = buildBars(segs, a.beats, a.duration, meter, tf);
    voiceBars(g);
    const r = ref[key];
    const mine = { meter: g.meter, bpm: g.bpm, pickup: g.pickup, free_intro: g.free_intro, intro: g.intro, bars: g.bars };
    if (!close(mine, r)) {
      fails++;
      console.log('GRID MISMATCH', stem, key, g.bars.length, r.bars.length, g.meter, r.meter);
      for (let i = 0; i < Math.min(g.bars.length, r.bars.length); i++) if (!close(g.bars[i], r.bars[i])) { console.log(JSON.stringify(g.bars[i]), '\n', JSON.stringify(r.bars[i])); break; }
      if (!close(g.intro, r.intro)) console.log('intro', JSON.stringify(g.intro).slice(0, 300), '\n', JSON.stringify(r.intro).slice(0, 300));
    }
    if (key === 'None_None') {
      const html = buildLeadsheetHtml(g, 'Test', a.key.tonic, a.key.mode, { subtitle: 'Akkorderkennung (ml)', source: 'x.mp3', today: 'DATE' });
      const pyHtml = fs.readFileSync(`${REF}/${stem}.html`, 'utf8').replace(/ · \d\d\.\d\d\.\d{4}<\/div>/, ' · DATE</div>');
      if (html !== pyHtml) { fails++; let i = 0; while (html[i] === pyHtml[i]) i++; console.log('HTML MISMATCH', stem, i, '\nJS:', html.slice(i - 80, i + 80), '\nPY:', pyHtml.slice(i - 80, i + 80)); }
      const mid = buildMidi(g, 'Test', a.key.tonic, a.key.mode);
      const pyMid = fs.readFileSync(`${REF}/${stem}.mid`);
      if (Buffer.compare(Buffer.from(mid), pyMid) !== 0) { fails++; let i = 0; while (mid[i] === pyMid[i]) i++; console.log('MIDI MISMATCH', stem, mid.length, pyMid.length, 'at', i, [...mid.slice(i - 8, i + 8)], [...pyMid.slice(i - 8, i + 8)]); }
    }
  }
  console.log(stem, 'ok so far, fails', fails);
}
process.exit(fails ? 1 : 0);
