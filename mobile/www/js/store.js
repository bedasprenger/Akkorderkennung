// Bibliothek: Songs (Audio + Analyse + Einstellungen) in IndexedDB auf dem Gerät.
const DB = "akkorderkennung", VER = 1;

function open() {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, VER);
    r.onupgradeneeded = () => {
      const db = r.result;
      if (!db.objectStoreNames.contains("songs")) db.createObjectStore("songs", { keyPath: "id" });
      if (!db.objectStoreNames.contains("audio")) db.createObjectStore("audio");
    };
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

async function tx(store, mode, fn) {
  const db = await open();
  return new Promise((res, rej) => {
    const t = db.transaction(store, mode);
    const s = t.objectStore(store);
    let out;
    Promise.resolve(fn(s)).then((v) => { out = v; });
    t.oncomplete = () => res(out);
    t.onerror = () => rej(t.error);
  });
}
const req = (r) => new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });

export const songId = (file) => `${file.name}|${file.size}`;

export async function listSongs() {
  const all = await tx("songs", "readonly", (s) => req(s.getAll()));
  return (all || []).sort((a, b) => (b.lastOpened || 0) - (a.lastOpened || 0));
}
export const getSong = (id) => tx("songs", "readonly", (s) => req(s.get(id)));
export const putSong = (song) => tx("songs", "readwrite", (s) => req(s.put(song)));
export const getAudio = (id) => tx("audio", "readonly", (s) => req(s.get(id)));
export const putAudio = (id, blob) => tx("audio", "readwrite", (s) => req(s.put(blob, id)));
export async function deleteSong(id) {
  await tx("songs", "readwrite", (s) => req(s.delete(id)));
  await tx("audio", "readwrite", (s) => req(s.delete(id)));
}

export function loadPrefs() {
  try { return { speed: 1, ...JSON.parse(localStorage.getItem("prefs") || "{}") }; } catch { return { speed: 1 }; }
}
export function savePrefs(p) { localStorage.setItem("prefs", JSON.stringify(p)); }
