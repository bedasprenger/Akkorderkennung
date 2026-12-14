// Kleiner Klavierklang (Web Audio) zum Anhören von Akkorden und einzelnen Tasten.
let ctx = null;

function ac() {
  if (!ctx) ctx = new (window.AudioContext || window.webkitAudioContext)();
  if (ctx.state === "suspended") ctx.resume();
  return ctx;
}

export function playNotes(notes, dur = 1.6, vel = 0.22) {
  const c = ac();
  const t0 = c.currentTime + 0.02;
  const master = c.createGain();
  master.gain.value = Math.min(0.9, vel * 4 / Math.max(3, notes.length));
  master.connect(c.destination);
  for (const m of notes) {
    const f = 440 * Math.pow(2, (m - 69) / 12);
    for (const [h, amp] of [[1, 1], [2, 0.45], [3, 0.22], [4, 0.12], [5, 0.06]]) {
      if (f * h > 8000) continue;
      const o = c.createOscillator();
      const g = c.createGain();
      o.frequency.value = f * h * (1 + 0.0003 * h * h);
      g.gain.setValueAtTime(0, t0);
      g.gain.linearRampToValueAtTime(amp, t0 + 0.005);
      g.gain.exponentialRampToValueAtTime(amp * 0.25, t0 + 0.35 / Math.sqrt(h));
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      o.connect(g).connect(master);
      o.start(t0);
      o.stop(t0 + dur + 0.05);
    }
  }
}
