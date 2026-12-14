// Akkorderkennung für Android: Oberfläche, Wiedergabe, Übungsfunktionen, Export.
// Gleicher Funktionsumfang wie das Windows-Programm (src/akkorderkennung/app.py).
import { buildBars } from "./bars.js";
import { voiceBars, chordSymbol, roman, parseSymbol, chooseVoicing, useFlats, NOTE_NAMES_FLAT, NOTE_NAMES_SHARP, QUALITY_ORDER, spellPc } from "./theory.js";
import { buildLeadsheetHtml, buildMidi, kebab, keyNameDe } from "./sheet.js";
import * as store from "./store.js";
import { playNotes } from "./synth.js";

const $ = (id) => document.getElementById(id);
const SPEEDS = [50, 60, 70, 75, 80, 85, 90, 100];
const Cap = window.Capacitor;
const isNative = !!(Cap && Cap.isNativePlatform && Cap.isNativePlatform());

const state = {
  song: null,          // {id, name, analysis, meter, tf, added, lastOpened}
  grid: null,
  timeline: [],
  audio: new Audio(),
  url: null,
  loopA: null, loopB: null, loopOn: false, loopPick: null, pickMode: false,
  lastChordKey: undefined,
  prefs: store.loadPrefs(),
  editIdx: -1,
};
state.audio.preload = "auto";
state.audio.preservesPitch = true;
state.audio.mozPreservesPitch = true;
state.audio.webkitPreservesPitch = true;

// ---------------------------------------------------------------- Hilfen
function fmtTime(t) {
  if (!isFinite(t)) t = 0;
  const m = Math.floor(t / 60), s = t - 60 * m;
  return `${m}:${s.toFixed(1).padStart(4, "0")}`;
}
function status(text) { $("status").textContent = text; }
function show(id) { for (const s of ["library", "practice"]) $(s).classList.toggle("hidden", s !== id); }
const a = () => state.song.analysis;
function sym(c) { return c.quality === "N" ? "N.C." : chordSymbol(c.root, c.quality, c.bass, a().key.tonic, a().key.mode); }
function noteName(m, flats) { return (flats ? NOTE_NAMES_FLAT : NOTE_NAMES_SHARP)[m % 12] + (Math.floor(m / 12) - 1); }
function title(name) { return name.replace(/\.[^.]+$/, "").replace(/_/g, " "); }

// ---------------------------------------------------------------- Bibliothek
async function renderLibrary() {
  const songs = await store.listSongs();
  const ul = $("recent");
  ul.innerHTML = "";
  $("recentHead").classList.toggle("hidden", !songs.length);
  for (const s of songs) {
    const li = document.createElement("li");
    const k = s.analysis ? `${keyNameDe(s.analysis.key.tonic, s.analysis.key.mode)} · ${s.analysis.chords.length} Akkorde` : "noch nicht erkannt";
    li.innerHTML = `<button class="open"><div class="name"></div><div class="muted small">${k}</div></button><button class="del" aria-label="Löschen">🗑</button>`;
    li.querySelector(".name").textContent = title(s.name);
    li.querySelector(".open").onclick = () => openStored(s.id);
    li.querySelector(".del").onclick = async () => {
      if (!confirm(`„${title(s.name)}“ vom Handy entfernen?`)) return;
      await store.deleteSong(s.id);
      renderLibrary();
    };
    ul.appendChild(li);
  }
}

$("btnOpen").onclick = () => $("fileInput").click();
$("fileInput").onchange = async (ev) => {
  const f = ev.target.files[0];
  ev.target.value = "";
  if (!f) return;
  const id = store.songId(f);
  const existing = await store.getSong(id);
  await store.putAudio(id, f);
  const song = existing || { id, name: f.name, analysis: null, meter: null, tf: null, added: Date.now() };
  await openSong(song, f);
};

async function openStored(id) {
  const song = await store.getSong(id);
  const blob = await store.getAudio(id);
  if (!song || !blob) { alert("Die Audiodatei ist nicht mehr gespeichert. Bitte neu öffnen."); return; }
  await openSong(song, blob);
}

async function openSong(song, blob, force = false) {
  stopPlayback();
  state.song = song;
  state.loopA = state.loopB = null;
  state.loopOn = false;
  $("loopOn").checked = false;
  if (state.url) URL.revokeObjectURL(state.url);
  state.url = URL.createObjectURL(blob);
  state.audio.src = state.url;
  setSpeed(state.prefs.speed || 1, false);
  $("songTitle").textContent = title(song.name);
  $("selMeter").value = song.meter ? String(song.meter) : "";
  $("selTf").value = song.tf ? String(song.tf) : "";
  show("practice");
  history.pushState({ screen: "practice" }, "");
  song.lastOpened = Date.now();
  if (!song.analysis || force) {
    try {
      song.analysis = await analyze(blob, song.name);
    } catch (e) {
      busy(false);
      status("Fehler: " + e.message);
      alert("Die Erkennung ist fehlgeschlagen: " + e.message);
      return;
    }
    status(`${song.analysis.chords.length} Akkordabschnitte erkannt. Lange auf einen Takt drücken = Akkord korrigieren.`);
  } else {
    status("Gespeicherte Analyse geladen. Lange auf einen Takt drücken = Akkord korrigieren.");
  }
  await store.putSong(song);
  regrid();
  updateNow(0, true);
}

// ---------------------------------------------------------------- Erkennung
let worker = null, jobId = 0;
function getWorker() {
  if (!worker) worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
  return worker;
}

async function decodeMono22050(blob) {
  // Direkt mit 22050 Hz dekodieren (einmal umrechnen) und die Kanäle mitteln wie librosa.load(mono=True)
  const buf = await blob.arrayBuffer();
  const ctx = new OfflineAudioContext(1, 1, 22050);
  const decoded = await ctx.decodeAudioData(buf);
  const n = decoded.length, ch = decoded.numberOfChannels;
  if (ch === 1) return decoded.getChannelData(0).slice(0);
  const y = new Float32Array(n);
  for (let c = 0; c < ch; c++) { const d = decoded.getChannelData(c); for (let i = 0; i < n; i++) y[i] += d[i] / ch; }
  return y;
}

function busy(on, text = "", p = 0) {
  $("busy").classList.toggle("hidden", !on);
  if (on) { $("busyText").textContent = text; $("busyBar").style.width = `${Math.round(p * 100)}%`; }
}

async function analyze(blob, name) {
  busy(true, "Audio laden …", 0);
  let y;
  try { y = await decodeMono22050(blob); } catch (e) { throw new Error("Audiodatei konnte nicht gelesen werden (" + e.message + ")"); }
  const id = ++jobId;
  const w = getWorker();
  const result = await new Promise((resolve, reject) => {
    w.onmessage = (ev) => {
      const m = ev.data;
      if (m.id !== id) return;
      if (m.type === "progress") busy(true, m.text, m.p);
      else if (m.type === "done") resolve(m.result);
      else if (m.type === "error") reject(new Error(m.message));
    };
    w.onerror = (e) => reject(new Error(e.message || "Worker-Fehler"));
    w.postMessage({ id, y }, [y.buffer]);
  });
  busy(false);
  result.file = name;
  return result;
}

// ---------------------------------------------------------------- Raster und Timeline
function segments() {
  return a().chords.map((c) => ({ start: c.start, end: c.end, root: c.root, quality: c.quality, bass: c.bass,
    confidence: c.confidence ?? 1, alternatives: c.alternatives || [] }));
}

function regrid() {
  const an = a();
  try {
    state.grid = buildBars(segments(), an.beats, an.duration, state.song.meter, state.song.tf);
    voiceBars(state.grid);
  } catch (e) {
    state.grid = null;
    status(e.message);
  }
  buildTimeline();
  const g = state.grid;
  $("info").textContent = keyNameDe(an.key.tonic, an.key.mode) + (g ? `  ·  ♩ = ${Math.round(g.bpm)}  ·  ${g.meter}/4  ·  ${g.bars.length} Takte` : "");
  drawChart();
  state.lastChordKey = undefined;
}

function buildTimeline() {
  state.timeline = [];
  const g = state.grid;
  if (!g) return;
  for (const fc of g.intro) state.timeline.push({ start: fc.start, end: fc.end, chord: fc.chord, bar: 0 });
  for (const bar of g.bars) {
    const bounds = bar.beat_times.concat([bar.end]);
    for (const c of bar.chords) state.timeline.push({ start: bounds[c.beat], end: bounds[Math.min(bounds.length - 1, c.beat + c.beats)], chord: c, bar: bar.number });
  }
  state.timeline.sort((x, y) => x.start - y.start);
}

function chordAt(t) {
  const tl = state.timeline;
  if (!tl.length) return [null, null];
  let i = -1;
  for (let lo = 0, hi = tl.length; lo < hi;) { const m = (lo + hi) >> 1; if (tl[m].start <= t) { i = m; lo = m + 1; } else hi = m; }
  const cur = i >= 0 && t < tl[i].end + 0.05 ? tl[i] : null;
  let nxt = null;
  for (let j = Math.max(i + 1, 0); j < tl.length; j++) {
    const c = tl[j].chord;
    if (c.quality !== "N" && (!cur || c.root !== cur.chord.root || c.quality !== cur.chord.quality || c.bass !== cur.chord.bass)) { nxt = tl[j]; break; }
  }
  return [cur, nxt];
}

// ---------------------------------------------------------------- Klaviatur
const KB_LO = 36, KB_HI = 83;
function drawKeyboard(lh = [], rh = [], flats = false) {
  const svg = $("kb");
  const whites = [];
  for (let n = KB_LO; n <= KB_HI; n++) if ([0, 2, 4, 5, 7, 9, 11].includes(n % 12)) whites.push(n);
  const W = whites.length * 20, H = 100, bw = 12.4, bh = 62;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const L = new Set(lh), R = new Set(rh);
  const fill = (n, d) => (R.has(n) ? "#f5a524" : L.has(n) ? "#3b82f6" : d);
  const parts = [];
  const pos = {};
  whites.forEach((n, i) => {
    pos[n] = i;
    const f = fill(n, "#f4f4f2");
    parts.push(`<rect data-n="${n}" x="${i * 20}" y="0" width="19.4" height="${H}" fill="${f}" stroke="#444" stroke-width="0.6"/>`);
    if (n % 12 === 0) parts.push(`<text x="${i * 20 + 10}" y="${H - 5}" font-size="9" text-anchor="middle" fill="#777">C${n / 12 - 1}</text>`);
    if (f !== "#f4f4f2") parts.push(`<text x="${i * 20 + 10}" y="${H - 18}" font-size="9" font-weight="700" text-anchor="middle" fill="#111">${noteName(n, flats).replace(/\d+$/, "")}</text>`);
  });
  for (let n = KB_LO; n <= KB_HI; n++) {
    if ([1, 3, 6, 8, 10].includes(n % 12) && n - 1 in pos) {
      const x = (pos[n - 1] + 1) * 20 - bw / 2;
      const f = fill(n, "#1b1b1f");
      parts.push(`<rect data-n="${n}" x="${x}" y="0" width="${bw}" height="${bh}" rx="1.5" fill="${f}" stroke="#000" stroke-width="0.6"/>`);
      if (f !== "#1b1b1f") parts.push(`<text x="${x + bw / 2}" y="${bh - 6}" font-size="7.5" font-weight="700" text-anchor="middle" fill="#111">${noteName(n, flats).replace(/\d+$/, "")}</text>`);
    }
  }
  svg.innerHTML = parts.join("");
}
$("kb").addEventListener("click", (e) => {
  const n = e.target.getAttribute && e.target.getAttribute("data-n");
  if (n) playNotes([+n], 1.2);
});

// ---------------------------------------------------------------- Anzeige
function updateNow(t, force = false) {
  if (!state.song || !state.song.analysis) return;
  const an = a();
  const [cur, nxt] = chordAt(t);
  let barTxt = cur ? (cur.bar === 0 ? "Intro" : `Takt ${cur.bar}`) : "";
  if (cur && cur.bar && state.grid) {
    const bar = state.grid.bars[cur.bar - 1];
    let beat = 0;
    for (const bt of bar.beat_times) if (bt <= t) beat++;
    barTxt += `  ·  Schlag ${Math.max(1, beat)}`;
  }
  $("pos").textContent = barTxt || " ";
  const key = cur ? cur.chord : null;
  $("next").textContent = nxt ? `${sym(nxt.chord)}  in ${Math.max(0, nxt.start - t).toFixed(1)} s` : " ";
  if (key === state.lastChordKey && !force) return;
  state.lastChordKey = key;
  if (!cur || cur.chord.quality === "N") {
    $("chord").textContent = cur ? "N.C." : "–";
    $("roman").textContent = " ";
    $("keys").textContent = " ";
    drawKeyboard();
  } else {
    const c = cur.chord;
    const s = sym(c);
    $("chord").textContent = s;
    $("roman").textContent = roman(c.root, c.quality, c.bass, an.key.tonic, an.key.mode);
    const flats = useFlats(an.key.tonic, an.key.mode) || s.slice(1, 2) === "b";
    $("keys").textContent = "LH " + c.lh.slice(0, 1).map((n) => noteName(n, flats)).join(" ") + "   RH " + c.rh.map((n) => noteName(n, flats)).join(" ");
    drawKeyboard(c.lh, c.rh, flats);
  }
  highlightCell(t);
}

// ---------------------------------------------------------------- Akkordübersicht
let cells = [];   // {el, start, end, bar}
function drawChart() {
  const chart = $("chart");
  chart.innerHTML = "";
  cells = [];
  const g = state.grid;
  if (!g) { chart.innerHTML = '<p class="muted" style="padding:12px">Keine Takte erkannt.</p>'; return; }
  const an = a();
  const addHead = (txt) => { const h = document.createElement("div"); h.className = "head"; h.textContent = txt; chart.appendChild(h); };
  const mkGrid = () => { const d = document.createElement("div"); d.className = "grid"; chart.appendChild(d); return d; };
  const cell = (parent, label, start, end, chords, free, barNo) => {
    const el = document.createElement("div");
    el.className = "cell" + (free ? " free" : "");
    const chs = chords.map((c) => {
      if (c.quality === "N") return `<div class="c nc" data-seg="${c.seg_index}" style="flex:${c.beats}"><div class="s">N.C.</div><div class="r">&nbsp;</div></div>`;
      const rn = roman(c.root, c.quality, c.bass, an.key.tonic, an.key.mode);
      return `<div class="c" data-seg="${c.seg_index}" style="flex:${c.beats}"><div class="s">${esc(sym(c))}</div><div class="r">${esc(rn)}</div></div>`;
    }).join("");
    el.innerHTML = `<div class="lab"><span>${label}</span><span>${fmtTime(start)}</span></div><div class="chs">${chs}</div>`;
    parent.appendChild(el);
    const item = { el, start, end, bar: barNo };
    cells.push(item);
    attachCellHandlers(item);
  };
  if (g.intro.length) {
    addHead(g.free_intro ? "Intro (frei)" : "Auftakt");
    const grid = mkGrid();
    for (const fc of g.intro) cell(grid, "", fc.start, fc.end, [fc.chord], true, 0);
  }
  addHead(`Im Takt (${g.meter}/4)`);
  const grid = mkGrid();
  for (const bar of g.bars) cell(grid, String(bar.number), bar.beat_times[0], bar.end, bar.chords, false, bar.number);
  paintLoop();
  highlightCell(state.audio.currentTime || 0, true);
}
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

let activeCell = null;
function highlightCell(t, scroll = false) {
  let found = null;
  for (const c of cells) if (c.start - 0.01 <= t && t < c.end) { found = c; break; }
  if (found === activeCell && !scroll) return;
  if (activeCell) activeCell.el.classList.remove("cur");
  activeCell = found;
  if (found) {
    found.el.classList.add("cur");
    const chart = $("chart"), r = found.el.getBoundingClientRect(), cr = chart.getBoundingClientRect();
    if (r.top < cr.top + 10 || r.bottom > cr.bottom - 40) chart.scrollTo({ top: chart.scrollTop + (r.top - cr.top) - cr.height / 3, behavior: "smooth" });
  }
}

function attachCellHandlers(item) {
  let timer = null, long = false, startXY = null, pressedEl = null;
  const el = item.el;
  el.addEventListener("pointerdown", (e) => {
    long = false;
    startXY = [e.clientX, e.clientY];
    pressedEl = e.target.closest(".c");
    timer = setTimeout(() => {
      long = true;
      if (pressedEl) { pressedEl.classList.add("pressed"); setTimeout(() => pressedEl && pressedEl.classList.remove("pressed"), 300); }
      if (navigator.vibrate) navigator.vibrate(20);
      const seg = pressedEl ? +pressedEl.dataset.seg : -1;
      if (seg >= 0) openEdit(seg);
    }, 520);
  });
  const cancel = () => { clearTimeout(timer); timer = null; };
  el.addEventListener("pointermove", (e) => { if (startXY && Math.hypot(e.clientX - startXY[0], e.clientY - startXY[1]) > 10) cancel(); });
  el.addEventListener("pointercancel", cancel);
  el.addEventListener("pointerup", () => {
    const wasTimer = timer !== null;
    cancel();
    if (long || !wasTimer) return;
    if (state.pickMode) pickLoop(item);
    else seek(item.start);
  });
  el.addEventListener("contextmenu", (e) => e.preventDefault());
}

// ---------------------------------------------------------------- Wiedergabe
const audio = state.audio;
function stopPlayback() { audio.pause(); }
function seek(t) {
  if (!isFinite(audio.duration)) return;
  audio.currentTime = Math.max(0, Math.min(audio.duration - 0.05, t));
  updateNow(audio.currentTime, true);
}
$("btnPlay").onclick = () => {
  if (!audio.src) return;
  if (audio.paused) audio.play().catch((e) => status("Wiedergabe nicht möglich: " + e.message));
  else audio.pause();
};
audio.addEventListener("play", () => { $("btnPlay").textContent = "❚❚"; requestWakeLock(); });
audio.addEventListener("pause", () => { $("btnPlay").textContent = "▶"; });
audio.addEventListener("ended", () => { $("btnPlay").textContent = "▶"; });
$("btnBack5").onclick = () => seek(audio.currentTime - 5);
$("btnFwd5").onclick = () => seek(audio.currentTime + 5);
let dragging = false;
$("seek").addEventListener("input", () => { dragging = true; if (isFinite(audio.duration)) $("time").textContent = `${fmtTime($("seek").value / 1000 * audio.duration)} / ${fmtTime(audio.duration)}`; });
$("seek").addEventListener("change", () => { dragging = false; seek($("seek").value / 1000 * audio.duration); });

function tick() {
  if (state.song && !audio.paused) {
    let t = audio.currentTime;
    const lr = loopRange();
    if (lr && (t >= lr[1] || t < lr[0] - 0.3)) { audio.currentTime = lr[0]; t = lr[0]; }
    updateNow(t);
  }
  if (state.song && isFinite(audio.duration) && !dragging) {
    $("seek").value = Math.round((audio.currentTime / audio.duration) * 1000);
    $("time").textContent = `${fmtTime(audio.currentTime)} / ${fmtTime(audio.duration)}`;
  }
  requestAnimationFrame(tick);
}
requestAnimationFrame(tick);

let wakeLock = null;
async function requestWakeLock() {
  try { if ("wakeLock" in navigator && !wakeLock) { wakeLock = await navigator.wakeLock.request("screen"); wakeLock.addEventListener("release", () => { wakeLock = null; }); } } catch { /* nicht verfügbar */ }
}

// Tempo ohne Tonhöhenänderung (preservesPitch des Audio-Elements)
function setSpeed(v, save = true) {
  audio.playbackRate = v;
  audio.defaultPlaybackRate = v;
  for (const b of $("speedSeg").children) b.classList.toggle("on", +b.dataset.v === Math.round(v * 100));
  if (save) { state.prefs.speed = v; store.savePrefs(state.prefs); status(`Tempo ${Math.round(v * 100)} % (Tonhöhe bleibt gleich)`); }
}
for (const v of SPEEDS) {
  const b = document.createElement("button");
  b.textContent = `${v} %`;
  b.dataset.v = v;
  b.onclick = () => setSpeed(v / 100);
  $("speedSeg").appendChild(b);
}

// ---------------------------------------------------------------- Loop
function loopRange() {
  if (!state.loopOn || state.loopA === null || state.loopB === null || state.loopB <= state.loopA) return null;
  return [state.loopA, state.loopB];
}
function snap(t) {
  if (!state.grid || !state.grid.bars.length) return t;
  const edges = state.grid.bars.map((b) => b.beat_times[0]).concat([state.grid.bars[state.grid.bars.length - 1].end]);
  return edges.reduce((best, e) => (Math.abs(e - t) < Math.abs(best - t) ? e : best), edges[0]);
}
function paintLoop() {
  const lr = loopRange();
  for (const c of cells) c.el.classList.toggle("loop", !!lr && lr[0] <= c.start + 0.01 && c.end <= lr[1] + 0.05);
  const A = state.loopA, B = state.loopB;
  $("loopLabel").textContent = (A !== null ? `A ${fmtTime(A)}` : "A –") + "  ·  " + (B !== null ? `B ${fmtTime(B)}` : "B –");
  $("loopOn").checked = state.loopOn;
}
$("btnA").onclick = () => { state.loopA = snap(audio.currentTime); paintLoop(); };
$("btnB").onclick = () => {
  state.loopB = snap(audio.currentTime);
  if (state.loopA !== null) state.loopOn = true;
  paintLoop();
};
$("loopOn").onchange = (e) => { state.loopOn = e.target.checked; paintLoop(); };
$("btnLoopPick").onclick = () => {
  state.pickMode = !state.pickMode;
  state.loopPick = null;
  $("btnLoopPick").classList.toggle("on", state.pickMode);
  status(state.pickMode ? "Tippe auf den ersten Takt des Loops, dann auf den letzten." : "");
};
function pickLoop(item) {
  if (!state.loopPick) {
    state.loopA = item.start; state.loopB = item.end; state.loopPick = item;
    status("Erster Takt gewählt. Tippe auf den letzten Takt (oder nochmals auf denselben).");
  } else {
    state.loopA = Math.min(state.loopPick.start, item.start);
    state.loopB = Math.max(state.loopPick.end, item.end);
    state.loopPick = null;
    state.pickMode = false;
    $("btnLoopPick").classList.remove("on");
    status(`Loop ${fmtTime(state.loopA)} – ${fmtTime(state.loopB)}`);
    if (audio.paused || audio.currentTime < state.loopA || audio.currentTime >= state.loopB) seek(state.loopA);
  }
  state.loopOn = true;
  paintLoop();
}

// ---------------------------------------------------------------- Korrektur
const EDIT_QUALS = ["", "m", "7", "maj7", "m7", "sus4", "sus2", "dim", "aug", "6", "m6", "add9", "9", "maj9", "m9", "m7b5", "dim7", "7sus4", "13", "7b9", "7#9", "mmaj7", "69", "m11"];
function openEdit(segIdx) {
  const an = a();
  const seg = an.chords[segIdx];
  if (!seg) return;
  state.editIdx = segIdx;
  const cur = seg.quality === "N" ? "N.C." : chordSymbol(seg.root, seg.quality, seg.bass, an.key.tonic, an.key.mode);
  $("editTime").textContent = `${fmtTime(seg.start)} – ${fmtTime(seg.end)}`;
  $("editCur").textContent = cur;
  $("editInput").value = seg.quality === "N" ? "" : cur;
  $("editHint").textContent = "z. B. Cmaj7, F#m7b5, G7/B, Bb9, N.C.";
  $("editHint").classList.remove("err");
  const alts = $("editAlts");
  alts.innerHTML = "";
  if (seg.alternatives && seg.alternatives.length) {
    const l = document.createElement("span"); l.className = "muted small"; l.textContent = "Alternativen:"; alts.appendChild(l);
    for (const s of seg.alternatives.slice(0, 5)) { const b = document.createElement("button"); b.textContent = s; b.onclick = () => { $("editInput").value = s; }; alts.appendChild(b); }
  }
  const roots = $("editRoots");
  roots.innerHTML = "";
  for (let pc = 0; pc < 12; pc++) {
    const b = document.createElement("button");
    b.textContent = spellPc(pc, an.key.tonic, an.key.mode);
    b.onclick = () => {
      const p = parseSymbol($("editInput").value);
      const q = p && p.quality !== "N" ? p.quality : "";
      $("editInput").value = b.textContent + q;
    };
    roots.appendChild(b);
  }
  const quals = $("editQual");
  quals.innerHTML = "";
  for (const q of EDIT_QUALS) {
    const b = document.createElement("button");
    b.textContent = q === "" ? "Dur" : q;
    b.onclick = () => {
      const p = parseSymbol($("editInput").value);
      const r = p && p.root !== null ? p.root : seg.root ?? 0;
      $("editInput").value = spellPc(r, an.key.tonic, an.key.mode) + q;
    };
    quals.appendChild(b);
  }
  $("edit").classList.remove("hidden");
  history.pushState({ screen: "edit" }, "");
}
function parsedEdit() {
  const p = parseSymbol($("editInput").value);
  if (!p) { $("editHint").textContent = "Dieses Akkordsymbol kenne ich nicht."; $("editHint").classList.add("err"); }
  return p;
}
$("editListen").onclick = () => {
  const p = parsedEdit();
  if (p && p.root !== null) { const v = chooseVoicing(p.root, p.quality, p.bass); playNotes(v.lh.concat(v.rh)); }
};
$("editCancel").onclick = () => closeOverlay("edit");
$("editApply").onclick = async () => {
  const p = parsedEdit();
  if (!p) return;
  const an = a();
  const s = an.chords[state.editIdx];
  const old = s.quality === "N" ? "N.C." : chordSymbol(s.root, s.quality, s.bass, an.key.tonic, an.key.mode);
  const alts = [old].concat((s.alternatives || []).filter((x) => x !== old));
  const nu = { ...s, root: p.root, quality: p.quality, bass: p.bass, confidence: 1.0, alternatives: alts };
  nu.symbol = p.quality === "N" ? "N.C." : chordSymbol(p.root, p.quality, p.bass, an.key.tonic, an.key.mode);
  an.chords[state.editIdx] = nu;
  an.notes = (an.notes || []).concat([`Von Hand: ${fmtTime(s.start)} ${old} → ${nu.symbol}`]);
  closeOverlay("edit");
  await store.putSong(state.song);
  regrid();
  updateNow(audio.currentTime, true);
  status(`${old} → ${nu.symbol} (gespeichert)`);
};

// ---------------------------------------------------------------- Menü, Export
$("btnMenu").onclick = () => { $("menu").classList.remove("hidden"); history.pushState({ screen: "menu" }, ""); };
$("menu").addEventListener("click", async (e) => {
  if (e.target === $("menu")) return closeOverlay("menu");
  const act = e.target.dataset && e.target.dataset.act;
  if (!act) return;
  if (act === "close") return closeOverlay("menu");
  await closeOverlayAsync("menu");
  if (act === "export") exportSheet();
  if (act === "view") viewSheet();
  if (act === "json") exportJson();
  if (act === "reanalyze") {
    if (!confirm("Gespeicherte Analyse und Korrekturen verwerfen und neu erkennen?")) return;
    const blob = await store.getAudio(state.song.id);
    await openSong(state.song, blob, true);
  }
});
$("selMeter").onchange = async () => { state.song.meter = $("selMeter").value ? +$("selMeter").value : null; await store.putSong(state.song); regrid(); updateNow(audio.currentTime, true); };
$("selTf").onchange = async () => { state.song.tf = $("selTf").value ? +$("selTf").value : null; await store.putSong(state.song); regrid(); updateNow(audio.currentTime, true); };

function sheetFiles() {
  const an = a();
  const t = title(state.song.name);
  const base = kebab(`${t} ${keyNameDe(an.key.tonic, an.key.mode)}`);
  const html = buildLeadsheetHtml(state.grid, t, an.key.tonic, an.key.mode,
    { subtitle: "Akkorderkennung (ml)", source: state.song.name });
  const midi = buildMidi(state.grid, t, an.key.tonic, an.key.mode);
  return { base, html, midi };
}

function viewSheet() {
  if (!state.grid) return;
  const { html } = sheetFiles();
  $("viewerFrame").srcdoc = html.replace("</style>", ".toolbar{display:none!important}</style>");
  $("viewer").classList.remove("hidden");
  history.pushState({ screen: "viewer" }, "");
}
$("viewerClose").onclick = () => closeOverlay("viewer");

function b64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

async function shareFiles(files, text) {
  // files: [{name, data: Uint8Array, mime}]
  if (isNative && Cap.Plugins.Filesystem && Cap.Plugins.Share) {
    const { Filesystem, Share } = Cap.Plugins;
    const uris = [];
    for (const f of files) {
      const r = await Filesystem.writeFile({ path: f.name, data: b64(f.data), directory: "CACHE" });
      uris.push(r.uri);
    }
    await Share.share({ title: text, text, files: uris, dialogTitle: text });
    return;
  }
  const fileObjs = files.map((f) => new File([f.data], f.name, { type: f.mime }));
  if (navigator.canShare && navigator.canShare({ files: fileObjs })) { await navigator.share({ files: fileObjs, title: text }); return; }
  for (const f of fileObjs) { const u = URL.createObjectURL(f); const l = document.createElement("a"); l.href = u; l.download = f.name; l.click(); setTimeout(() => URL.revokeObjectURL(u), 5000); }
}

async function exportSheet() {
  if (!state.grid) return;
  const { base, html, midi } = sheetFiles();
  try {
    await shareFiles([{ name: `${base}.html`, data: new TextEncoder().encode(html), mime: "text/html" },
      { name: `${base}.mid`, data: midi, mime: "audio/midi" }], "Leadsheet und MIDI");
    status(`Geteilt: ${base}.html und ${base}.mid`);
  } catch (e) { if (!/cancel/i.test(e.message || "")) status("Teilen fehlgeschlagen: " + e.message); }
}
async function exportJson() {
  const name = title(state.song.name) + ".akkorde.json";
  const an = { ...a(), file: state.song.name };
  try { await shareFiles([{ name, data: new TextEncoder().encode(JSON.stringify(an, null, 1)), mime: "application/json" }], "Analyse"); }
  catch (e) { if (!/cancel/i.test(e.message || "")) status("Teilen fehlgeschlagen: " + e.message); }
}

// ---------------------------------------------------------------- Navigation (Zurück-Taste)
function closeOverlay(id) {
  if ($(id).classList.contains("hidden")) return;
  // Über die Verlaufs-Navigation schließen, damit die Zurück-Taste stimmig bleibt
  if (history.state && history.state.screen === id) history.back();
  else $(id).classList.add("hidden");
}
function closeOverlayAsync(id) {
  // erst nach dem Zurück-Schritt weitermachen, sonst schließt er gleich das nächste Fenster
  return new Promise((res) => {
    if (!(history.state && history.state.screen === id)) { $(id).classList.add("hidden"); return res(); }
    window.addEventListener("popstate", () => setTimeout(res, 0), { once: true });
    history.back();
  });
}
window.addEventListener("popstate", () => {
  for (const id of ["viewer", "edit", "menu"]) if (!$(id).classList.contains("hidden")) { $(id).classList.add("hidden"); return; }
  if (!$("practice").classList.contains("hidden")) { stopPlayback(); show("library"); renderLibrary(); }
});
$("btnBack").onclick = () => history.back();
if (isNative && Cap.Plugins.App) {
  Cap.Plugins.App.addListener("backButton", () => {
    if (history.state && history.state.screen) history.back();
    else Cap.Plugins.App.exitApp();
  });
}

// Tastatur (z. B. Tablet mit Tastatur, Test im Browser)
document.addEventListener("keydown", (e) => {
  if (e.target.tagName === "INPUT" && e.target.type === "text") { if (e.key === "Enter") $("editApply").click(); return; }
  if ($("practice").classList.contains("hidden")) return;
  if (e.code === "Space") { e.preventDefault(); $("btnPlay").click(); }
  if (e.key === "ArrowLeft") seek(audio.currentTime - 5);
  if (e.key === "ArrowRight") seek(audio.currentTime + 5);
});

drawKeyboard();
renderLibrary();
window.__app = { state, seek, openEdit };
