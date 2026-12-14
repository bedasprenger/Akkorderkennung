"""Akkorderkennung – Übungsprogramm für Windows (customtkinter + pygame-ce).

Audiodatei laden, Akkorde erkennen lassen, beim Abspielen den aktuellen Akkord
mit Klaviatur sehen, Abschnitte im Loop und langsamer üben, Akkorde korrigieren
und Leadsheet + Klavier-MIDI exportieren.
"""
from __future__ import annotations

import bisect
import hashlib
import json
import os
import queue
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import __version__
from . import vocabulary as voc
from .bars import BarGrid, build_bars
from .decoder import ChordSegment
from .export import from_dict, to_dict
from .key import key_name_de
from .leadsheet import roman
from .player import ChordSynth, Player
from .voicing import voice_bars

APP_NAME = "Akkorderkennung"

COL_BG = "#15161a"
COL_PANEL = "#1d1f24"
COL_CARD = "#262931"
COL_CARD_HOVER = "#30343e"
COL_ACTIVE = "#f5a524"
COL_TEXT = "#e7e9ee"
COL_MUTED = "#8b90a0"
COL_LH = "#3b82f6"
COL_RH = "#f5a524"
COL_LOOP = "#2d6a4f"
COL_SEC = "#a78bfa"

SPEEDS = [0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 1.0]
AUDIO_TYPES = [("Audio", "*.mp3 *.wav *.flac *.ogg *.m4a"), ("Alle Dateien", "*.*")]


# ---------------------------------------------------------------------------
# Einstellungen und Analyse-Cache
# ---------------------------------------------------------------------------
def data_dir() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home()))
    d = base / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_config() -> dict:
    cfg = {"last_dir": str(Path.home()), "backend": "auto", "speed": 1.0, "volume": 1.0}
    try:
        cfg.update(json.loads((data_dir() / "config.json").read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError):
        pass
    return cfg


def save_config(cfg: dict) -> None:
    try:
        (data_dir() / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError:
        pass


def cache_path(audio_path: str) -> Path:
    p = Path(audio_path)
    try:
        st = p.stat()
        sig = f"{p.resolve()}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        sig = str(p)
    h = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:16]
    d = data_dir() / "analysen"
    d.mkdir(exist_ok=True)
    return d / f"{p.stem[:40]}-{h}.json"


def note_name(m: int, flats: bool) -> str:
    return (voc.NOTE_NAMES_FLAT if flats else voc.NOTE_NAMES_SHARP)[m % 12] + str(m // 12 - 1)


def fmt_time(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m)}:{s:04.1f}"


# ---------------------------------------------------------------------------
# Klaviatur
# ---------------------------------------------------------------------------
class PianoKeyboard(tk.Canvas):
    """Klaviatur mit farbiger Markierung (Blau = LH, Gold = RH), wie in Piano Songwriter Studio."""

    def __init__(self, master, on_key=None, **kw):
        super().__init__(master, height=150, bg=COL_BG, highlightthickness=0, **kw)
        self.on_key = on_key
        self.lh, self.rh = set(), set()
        self.flats = False
        self.lo, self.hi = 36, 83
        self.keys = []
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._click)

    def set_notes(self, lh=(), rh=(), flats=False):
        self.lh, self.rh, self.flats = set(lh), set(rh), flats
        self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = max(300, self.winfo_width()), max(100, self.winfo_height())
        whites = [n for n in range(self.lo, self.hi + 1) if n % 12 in (0, 2, 4, 5, 7, 9, 11)]
        pad, top = 8, 18
        ww = (w - 2 * pad) / len(whites)
        wh = h - top - 6
        bw, bh = ww * 0.62, wh * 0.62
        self.keys, xpos = [], {}

        def fill_for(n, default):
            return COL_RH if n in self.rh else COL_LH if n in self.lh else default

        for i, n in enumerate(whites):
            x0 = pad + i * ww
            xpos[n] = x0
            fill = fill_for(n, "#f4f4f2")
            self.create_rectangle(x0, top, x0 + ww - 1, top + wh, fill=fill, outline="#444")
            if n % 12 == 0:
                self.create_text(x0 + ww / 2, top + wh - 10, text=f"C{n // 12 - 1}", fill="#666",
                                 font=("Segoe UI", 8))
            if fill != "#f4f4f2":
                self.create_text(x0 + ww / 2, top + wh - 26, text=note_name(n, self.flats), fill="#111",
                                 font=("Segoe UI", 8, "bold"))
            self.keys.append((x0, top, x0 + ww - 1, top + wh, n, False))
        for n in range(self.lo, self.hi + 1):
            if n % 12 in (1, 3, 6, 8, 10) and n - 1 in xpos:
                x0 = xpos[n - 1] + ww - bw / 2
                fill = fill_for(n, "#1b1b1f")
                self.create_rectangle(x0, top, x0 + bw, top + bh, fill=fill, outline="#000")
                if fill != "#1b1b1f":
                    self.create_text(x0 + bw / 2, top + bh - 10, text=note_name(n, self.flats), fill="#111",
                                     font=("Segoe UI", 7, "bold"))
                self.keys.append((x0, top, x0 + bw, top + bh, n, True))
        self.create_text(pad, 8, anchor="w", fill=COL_LH, text="■ Linke Hand", font=("Segoe UI", 9))
        self.create_text(pad + 95, 8, anchor="w", fill=COL_RH, text="■ Rechte Hand", font=("Segoe UI", 9))

    def _click(self, event):
        for x0, y0, x1, y1, n, black in sorted(self.keys, key=lambda k: not k[5]):
            if x0 <= event.x <= x1 and y0 <= event.y <= y1:
                if self.on_key:
                    self.on_key(n)
                return


# ---------------------------------------------------------------------------
# Akkordübersicht (Canvas, schnell auch bei vielen Takten)
# ---------------------------------------------------------------------------
class ChordChart(tk.Canvas):
    CELL_H = 58
    HEAD_H = 22

    def __init__(self, master, app, **kw):
        super().__init__(master, bg=COL_PANEL, highlightthickness=0, **kw)
        self.app = app
        self.items: list[dict] = []        # {"kind","start","end","x0","y0","x1","y1","chords":[...]}
        self.active = -1
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Button-1>", self._click)
        self.bind("<Shift-Button-1>", self._shift_click)
        self.bind("<Button-3>", self._right_click)
        self.bind("<MouseWheel>", lambda e: self.yview_scroll(int(-e.delta / 120), "units"))
        self.bind("<Button-4>", lambda e: self.yview_scroll(-2, "units"))
        self.bind("<Button-5>", lambda e: self.yview_scroll(2, "units"))

    def redraw(self):
        self.delete("all")
        self.items = []
        g: BarGrid | None = self.app.grid
        a = self.app.analysis
        if g is None or a is None:
            self.create_text(20, 20, anchor="nw", fill=COL_MUTED, font=("Segoe UI", 12),
                             text="Öffne eine Audiodatei (MP3/WAV), um die Akkorde zu erkennen.")
            return
        w = max(400, self.winfo_width())
        per_row = max(4, min(8, int((w - 16) // 130) // 4 * 4 or 4))
        cw = (w - 16) / per_row
        y = 6
        loop = self.app.loop_range()

        def head(text):
            nonlocal y
            self.create_text(8, y + 4, anchor="nw", text=text, fill=COL_SEC, font=("Segoe UI", 9, "bold"))
            y += self.HEAD_H

        if g.intro:
            head("INTRO (FREI)" if g.free_intro else "AUFTAKT")
            for i, fc in enumerate(g.intro):
                if i and i % per_row == 0:
                    y += self.CELL_H + 4
                x = 8 + (i % per_row) * cw
                self._cell(x, y, cw, "", fc.start, fc.end, [fc.chord], dashed=True, loop=loop)
            y += self.CELL_H + 8
        last_sec = None
        col = 0
        for bar in g.bars:
            sec = self.app.section_name(bar.start)
            if sec != last_sec and (sec or last_sec):
                if col:
                    y += self.CELL_H + 4
                    col = 0
                head(sec.upper() if sec else "")
                last_sec = sec
            if col == per_row:
                y += self.CELL_H + 4
                col = 0
            x = 8 + col * cw
            self._cell(x, y, cw, str(bar.number), bar.start, bar.end, bar.chords, beat_times=bar.beat_times,
                       loop=loop)
            col += 1
        y += self.CELL_H + 10
        self.configure(scrollregion=(0, 0, w, y))
        self.highlight(self.active, force=True)

    def _cell(self, x, y, cw, label, start, end, chords, dashed=False, beat_times=None, loop=None):
        in_loop = loop is not None and loop[0] <= start + 0.01 and end <= loop[1] + 0.05
        idx = len(self.items)
        tag = f"cell{idx}"
        self.create_rectangle(x + 1, y, x + cw - 3, y + self.CELL_H, fill=COL_LOOP if in_loop else COL_CARD,
                              outline="#3a3e48", dash=(3, 2) if dashed else None, tags=(tag, f"bg{idx}"))
        self.create_text(x + 6, y + 4, anchor="nw", text=label, fill=COL_MUTED, font=("Segoe UI", 8), tags=tag)
        self.create_text(x + cw - 8, y + 4, anchor="ne", text=fmt_time(start), fill=COL_MUTED,
                         font=("Segoe UI", 7), tags=tag)
        a = self.app.analysis
        total = sum(c.beats for c in chords) or 1
        cx = x + 6
        parts = []
        for c in chords:
            width = (cw - 12) * c.beats / total
            sym = "N.C." if c.is_n else voc.chord_symbol(c.root, c.quality, c.bass, a.tonic, a.mode)
            self.create_text(cx, y + 20, anchor="nw", text=sym, fill="#aaa" if c.is_n else COL_TEXT,
                             font=("Segoe UI", 13 if len(chords) == 1 else 11, "bold"), tags=tag)
            if not c.is_n:
                self.create_text(cx, y + 42, anchor="nw", text=roman(c.root, c.quality, c.bass, a.tonic, a.mode),
                                 fill="#9d8fe0", font=("Segoe UI", 8, "italic"), tags=tag)
            t0 = beat_times[c.beat] if beat_times else start
            parts.append((cx, cx + width, t0, c))
            cx += width
        self.items.append({"start": start, "end": end, "box": (x, y, x + cw, y + self.CELL_H),
                           "parts": parts})

    def item_at(self, t: float) -> int:
        starts = [it["start"] for it in self.items]
        i = bisect.bisect_right(starts, t) - 1
        if 0 <= i < len(self.items) and t < self.items[i]["end"] + 0.01:
            return i
        return -1

    def highlight(self, idx: int, force: bool = False):
        if idx == self.active and not force:
            return
        if 0 <= self.active < len(self.items):
            self.itemconfigure(f"bg{self.active}", outline="#3a3e48", width=1)
        self.active = idx
        if 0 <= idx < len(self.items):
            self.itemconfigure(f"bg{idx}", outline=COL_ACTIVE, width=3)
            x0, y0, x1, y1 = self.items[idx]["box"]
            region = self.cget("scrollregion").split()
            if region:
                total = float(region[3]) or 1
                top, bottom = self.yview()
                if y0 / total < top or y1 / total > bottom:
                    self.yview_moveto(max(0.0, (y0 - 80) / total))

    def _hit(self, event):
        x, y = self.canvasx(event.x), self.canvasy(event.y)
        for i, it in enumerate(self.items):
            x0, y0, x1, y1 = it["box"]
            if x0 <= x <= x1 and y0 <= y <= y1:
                for px0, px1, t0, c in it["parts"]:
                    if px0 <= x <= px1:
                        return i, t0, c
                return i, it["start"], it["parts"][0][3]
        return None

    def _click(self, event):
        hit = self._hit(event)
        if hit:
            self.app.on_chart_click(self.items[hit[0]], hit[1])

    def _shift_click(self, event):
        hit = self._hit(event)
        if hit:
            self.app.on_chart_shift_click(self.items[hit[0]])

    def _right_click(self, event):
        hit = self._hit(event)
        if hit:
            self.app.edit_chord(hit[2])


# ---------------------------------------------------------------------------
# Dialog: Akkord korrigieren
# ---------------------------------------------------------------------------
class EditDialog(ctk.CTkToplevel):
    def __init__(self, app, seg_index: int):
        super().__init__(app)
        self.app = app
        self.idx = seg_index
        a = app.analysis
        seg = a.segments[seg_index]
        self.title("Akkord korrigieren")
        self.geometry("460x330")
        self.configure(fg_color=COL_BG)
        self.transient(app)
        self.grab_set()
        cur = seg.symbol(a.tonic, a.mode)
        ctk.CTkLabel(self, text=f"{fmt_time(seg.start)} – {fmt_time(seg.end)}", text_color=COL_MUTED).pack(
            pady=(14, 0))
        ctk.CTkLabel(self, text=cur, font=("Segoe UI", 28, "bold")).pack(pady=(2, 8))
        self.var = tk.StringVar(value="" if seg.is_n else cur)
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(pady=4)
        self.entry = ctk.CTkEntry(row, textvariable=self.var, width=200, font=("Segoe UI", 16))
        self.entry.pack(side="left", padx=4)
        ctk.CTkButton(row, text="▶ Anhören", width=90, command=self._listen).pack(side="left", padx=4)
        self.hint = ctk.CTkLabel(self, text="z. B. Cmaj7, F#m7b5, G7/B, Bb9, N.C.", text_color=COL_MUTED)
        self.hint.pack()
        if seg.alternatives:
            ctk.CTkLabel(self, text="Alternativen:", text_color=COL_MUTED).pack(pady=(8, 0))
            alt = ctk.CTkFrame(self, fg_color="transparent")
            alt.pack()
            for s in seg.alternatives[:5]:
                ctk.CTkButton(alt, text=s, width=70, fg_color=COL_CARD, hover_color=COL_CARD_HOVER,
                              command=lambda s=s: self.var.set(s)).pack(side="left", padx=3)
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(side="bottom", pady=14)
        ctk.CTkButton(btns, text="Übernehmen", command=self._apply).pack(side="left", padx=6)
        ctk.CTkButton(btns, text="Abbrechen", fg_color=COL_CARD, command=self.destroy).pack(side="left", padx=6)
        self.entry.bind("<Return>", lambda e: self._apply())
        self.entry.focus_set()

    def _parsed(self):
        p = voc.parse_symbol(self.var.get())
        if p is None:
            self.hint.configure(text="Dieses Akkordsymbol kenne ich nicht.", text_color="#f87171")
        return p

    def _listen(self):
        p = self._parsed()
        if p and p[0] is not None:
            from .voicing import choose_voicing
            lh, rh = choose_voicing(p[0], p[1], p[2])
            self.app.synth.play(lh + rh)

    def _apply(self):
        p = self._parsed()
        if p is None:
            return
        self.app.apply_correction(self.idx, p)
        self.destroy()


# ---------------------------------------------------------------------------
# Hauptfenster
# ---------------------------------------------------------------------------
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")
        self.title(f"{APP_NAME} {__version__}")
        self.geometry("1280x860")
        self.minsize(1000, 700)
        self.configure(fg_color=COL_BG)

        self.cfg = load_config()
        self.q: queue.Queue = queue.Queue()
        self.player = Player()
        self.synth = ChordSynth(self.player)
        self.analysis = None
        self.grid: BarGrid | None = None
        self.audio_path: str | None = None
        self.busy = False
        self.loop_a: float | None = None
        self.loop_b: float | None = None
        self.meter_override: int | None = None
        self.tempo_factor: float | None = None
        self._last_chord = None
        self._timeline: list[tuple[float, float, object, int]] = []   # (start, end, BarChord, bar_no)
        self._dragging = False

        self._build()
        self.bind("<space>", lambda e: self.toggle_play() if not isinstance(e.widget, tk.Entry) else None)
        self.bind("<Left>", lambda e: self.skip(-5))
        self.bind("<Right>", lambda e: self.skip(5))
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.after(40, self._tick)
        if self.player.error:
            self.status(self.player.error)
        if len(sys.argv) > 1 and Path(sys.argv[1]).exists():
            self.after(300, lambda: self.open_audio(sys.argv[1]))

    # ---------------------------------------------------------------- Aufbau
    def _build(self):
        top = ctk.CTkFrame(self, fg_color=COL_PANEL, corner_radius=0)
        top.pack(fill="x")
        ctk.CTkButton(top, text="📂 Audio öffnen", width=130, command=self.open_audio).pack(side="left", padx=(10, 4), pady=8)
        ctk.CTkButton(top, text="💾 Analyse speichern", width=150, fg_color=COL_CARD,
                      command=self.save_analysis).pack(side="left", padx=4)
        ctk.CTkButton(top, text="📄 Leadsheet + MIDI", width=150, fg_color=COL_CARD,
                      command=self.export).pack(side="left", padx=4)
        ctk.CTkLabel(top, text="Erkennung:", text_color=COL_MUTED).pack(side="left", padx=(16, 4))
        self.var_backend = tk.StringVar(value={"auto": "Automatisch", "ml": "Modell (genau)",
                                               "dsp": "Signalanalyse (schnell)"}.get(self.cfg["backend"], "Automatisch"))
        ctk.CTkOptionMenu(top, variable=self.var_backend, width=170,
                          values=["Automatisch", "Modell (genau)", "Signalanalyse (schnell)"],
                          command=lambda v: self._save_backend()).pack(side="left")
        ctk.CTkButton(top, text="↻ Neu erkennen", width=120, fg_color=COL_CARD,
                      command=lambda: self.open_audio(self.audio_path, force=True)).pack(side="left", padx=4)
        self.lbl_info = ctk.CTkLabel(top, text="", text_color=COL_TEXT, font=("Segoe UI", 13, "bold"))
        self.lbl_info.pack(side="right", padx=12)

        # Anzeige aktueller Akkord
        now = ctk.CTkFrame(self, fg_color=COL_BG)
        now.pack(fill="x", padx=12, pady=(10, 0))
        left = ctk.CTkFrame(now, fg_color="transparent")
        left.pack(side="left", fill="y")
        self.lbl_pos = ctk.CTkLabel(left, text="Takt –", text_color=COL_MUTED, font=("Segoe UI", 13))
        self.lbl_pos.pack(anchor="w")
        self.lbl_chord = ctk.CTkLabel(left, text="–", font=("Segoe UI", 64, "bold"), text_color=COL_TEXT)
        self.lbl_chord.pack(anchor="w")
        self.lbl_roman = ctk.CTkLabel(left, text="", text_color="#9d8fe0", font=("Segoe UI", 16, "italic"))
        self.lbl_roman.pack(anchor="w")
        right = ctk.CTkFrame(now, fg_color="transparent")
        right.pack(side="left", padx=40, fill="y")
        ctk.CTkLabel(right, text="als Nächstes", text_color=COL_MUTED).pack(anchor="w", pady=(18, 0))
        self.lbl_next = ctk.CTkLabel(right, text="", font=("Segoe UI", 30, "bold"), text_color=COL_MUTED)
        self.lbl_next.pack(anchor="w")
        self.lbl_keys = ctk.CTkLabel(right, text="", text_color=COL_MUTED, font=("Segoe UI", 12))
        self.lbl_keys.pack(anchor="w", pady=(6, 0))

        self.kb = PianoKeyboard(self, on_key=lambda n: self.synth.play([n]))
        self.kb.pack(fill="x", padx=12, pady=(6, 4))

        # Transport
        tr = ctk.CTkFrame(self, fg_color=COL_PANEL)
        tr.pack(fill="x", padx=12, pady=4)
        self.btn_play = ctk.CTkButton(tr, text="▶", width=48, font=("Segoe UI", 18), command=self.toggle_play)
        self.btn_play.pack(side="left", padx=(8, 4), pady=8)
        ctk.CTkButton(tr, text="■", width=40, fg_color=COL_CARD, command=self.stop).pack(side="left", padx=2)
        ctk.CTkButton(tr, text="−5 s", width=50, fg_color=COL_CARD, command=lambda: self.skip(-5)).pack(side="left", padx=2)
        ctk.CTkButton(tr, text="+5 s", width=50, fg_color=COL_CARD, command=lambda: self.skip(5)).pack(side="left", padx=2)
        self.lbl_time = ctk.CTkLabel(tr, text="0:00.0 / 0:00.0", width=120)
        self.lbl_time.pack(side="left", padx=8)
        self.slider = ctk.CTkSlider(tr, from_=0, to=1, command=self._on_slide)
        self.slider.set(0)
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        self.slider.bind("<ButtonPress-1>", lambda e: setattr(self, "_dragging", True))
        self.slider.bind("<ButtonRelease-1>", self._on_slide_release)

        pr = ctk.CTkFrame(self, fg_color=COL_PANEL)
        pr.pack(fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(pr, text="Tempo:", text_color=COL_MUTED).pack(side="left", padx=(10, 4), pady=6)
        self.var_speed = tk.StringVar(value=f"{int(self.cfg.get('speed', 1.0) * 100)} %")
        ctk.CTkSegmentedButton(pr, values=[f"{int(s * 100)} %" for s in SPEEDS], variable=self.var_speed,
                               command=self._on_speed).pack(side="left")
        ctk.CTkLabel(pr, text="Loop:", text_color=COL_MUTED).pack(side="left", padx=(18, 4))
        ctk.CTkButton(pr, text="A", width=34, fg_color=COL_CARD, command=self.set_a).pack(side="left", padx=2)
        ctk.CTkButton(pr, text="B", width=34, fg_color=COL_CARD, command=self.set_b).pack(side="left", padx=2)
        self.var_loop = tk.BooleanVar(value=False)
        ctk.CTkSwitch(pr, text="an", variable=self.var_loop, command=self._apply_loop, width=60).pack(side="left", padx=6)
        self.lbl_loop = ctk.CTkLabel(pr, text="Shift-Klick auf Takte wählt einen Bereich", text_color=COL_MUTED)
        self.lbl_loop.pack(side="left", padx=6)
        ctk.CTkLabel(pr, text="Takt:", text_color=COL_MUTED).pack(side="left", padx=(18, 4))
        self.var_meter = tk.StringVar(value="Auto")
        ctk.CTkOptionMenu(pr, variable=self.var_meter, values=["Auto", "4/4", "3/4"], width=80,
                          command=lambda v: self._regrid()).pack(side="left")
        self.var_tf = tk.StringVar(value="Auto")
        ctk.CTkLabel(pr, text="Puls:", text_color=COL_MUTED).pack(side="left", padx=(10, 4))
        ctk.CTkOptionMenu(pr, variable=self.var_tf, values=["Auto", "×½", "×1", "×2"], width=80,
                          command=lambda v: self._regrid()).pack(side="left")

        self.chart = ChordChart(self, self)
        self.chart.pack(fill="both", expand=True, padx=12, pady=(4, 0))

        bottom = ctk.CTkFrame(self, fg_color=COL_PANEL, corner_radius=0)
        bottom.pack(fill="x", side="bottom")
        self.progress = ctk.CTkProgressBar(bottom, width=160, mode="indeterminate")
        self.lbl_status = ctk.CTkLabel(bottom, text="Bereit. Leertaste = Start/Pause, ←/→ = 5 s, "
                                                    "Klick auf Takt = dorthin springen, Rechtsklick = Akkord korrigieren",
                                       text_color=COL_MUTED, anchor="w")
        self.lbl_status.pack(side="left", padx=10, pady=4, fill="x", expand=True)

    # ---------------------------------------------------------------- Hilfen
    def status(self, text: str):
        self.lbl_status.configure(text=text)

    def set_busy(self, busy: bool, text: str = ""):
        self.busy = busy
        if busy:
            self.progress.pack(side="right", padx=10)
            self.progress.start()
        else:
            self.progress.stop()
            self.progress.pack_forget()
        if text:
            self.status(text)

    def _backend(self) -> str:
        return {"Modell (genau)": "ml", "Signalanalyse (schnell)": "dsp"}.get(self.var_backend.get(), "auto")

    def _save_backend(self):
        self.cfg["backend"] = self._backend()
        save_config(self.cfg)

    def section_name(self, t: float) -> str:
        for s in (self.analysis.sections if self.analysis else []):
            if s["start"] <= t < s["end"]:
                return s["name"]
        return ""

    def loop_range(self):
        if self.var_loop.get() and self.loop_a is not None and self.loop_b is not None:
            return (min(self.loop_a, self.loop_b), max(self.loop_a, self.loop_b))
        return None

    # ---------------------------------------------------------------- Laden / Analyse
    def open_audio(self, path: str | None = None, force: bool = False):
        if self.busy:
            return
        if not path:
            path = filedialog.askopenfilename(title="Audiodatei öffnen", initialdir=self.cfg.get("last_dir"),
                                              filetypes=AUDIO_TYPES)
            if not path:
                return
        self.cfg["last_dir"] = str(Path(path).parent)
        save_config(self.cfg)
        self.player.stop()
        self.audio_path = path
        self.loop_a = self.loop_b = None
        self.var_loop.set(False)
        self.title(f"{APP_NAME} – {Path(path).name}")
        cp = cache_path(path)
        backend = self._backend()
        self.set_busy(True, "Lade Audio …")

        def work():
            try:
                self.player.load(path)
                self.q.put(("audio_loaded", None))
                if cp.exists() and not force:
                    data = json.loads(cp.read_text(encoding="utf-8"))
                    data["file"] = path
                    self.q.put(("analysis", (from_dict(data), "Gespeicherte Analyse geladen.")))
                    return
                b = backend
                if b == "auto":
                    from .ml_backend import available
                    b = "ml" if available() else "dsp"
                self.q.put(("status", "Erkenne Akkorde mit dem Modell (etwa 30 s) …" if b == "ml"
                            else "Erkenne Akkorde (Signalanalyse) …"))
                from .pipeline import analyze
                a = analyze(path, backend=b)
                cp.write_text(json.dumps(to_dict(a), ensure_ascii=False, indent=1), encoding="utf-8")
                self.q.put(("analysis", (a, f"{len(a.segments)} Akkordabschnitte erkannt.")))
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                self.q.put(("error", f"Fehler: {exc}"))
        threading.Thread(target=work, daemon=True).start()

    def save_analysis(self):
        if not self.analysis:
            return
        path = filedialog.asksaveasfilename(title="Analyse speichern", defaultextension=".json",
                                            initialfile=Path(self.audio_path).stem + ".akkorde.json",
                                            filetypes=[("Analyse", "*.json")])
        if path:
            Path(path).write_text(json.dumps(to_dict(self.analysis), ensure_ascii=False, indent=1),
                                  encoding="utf-8")
            self.status(f"Gespeichert: {path}")

    def _autosave(self):
        if self.analysis and self.audio_path:
            try:
                cache_path(self.audio_path).write_text(
                    json.dumps(to_dict(self.analysis), ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError:
                pass

    def _regrid(self):
        if not self.analysis:
            return
        self.meter_override = {"4/4": 4, "3/4": 3}.get(self.var_meter.get())
        self.tempo_factor = {"×½": 0.5, "×1": 1.0, "×2": 2.0}.get(self.var_tf.get())
        try:
            self.grid = build_bars(self.analysis.segments, self.analysis.beats, self.analysis.duration,
                                   meter=self.meter_override, tempo_factor=self.tempo_factor)
            voice_bars(self.grid)
        except ValueError as exc:
            self.grid = None
            self.status(str(exc))
        self._build_timeline()
        a = self.analysis
        if self.grid:
            self.lbl_info.configure(text=f"{key_name_de(a.tonic, a.mode)}  ·  ♩ = {self.grid.bpm:.0f}  ·  "
                                         f"{self.grid.meter}/4  ·  {len(self.grid.bars)} Takte")
        self.chart.redraw()
        self._last_chord = None

    def _build_timeline(self):
        self._timeline = []
        g = self.grid
        if not g:
            return
        for fc in g.intro:
            self._timeline.append((fc.start, fc.end, fc.chord, 0))
        for bar in g.bars:
            bounds = bar.beat_times + [bar.end]
            for c in bar.chords:
                self._timeline.append((bounds[c.beat], bounds[min(len(bounds) - 1, c.beat + c.beats)], c, bar.number))
        self._timeline.sort(key=lambda x: x[0])
        self._tl_starts = [x[0] for x in self._timeline]

    # ---------------------------------------------------------------- Korrektur
    def edit_chord(self, chord):
        if chord is None or chord.seg_index < 0:
            return
        EditDialog(self, chord.seg_index)

    def apply_correction(self, idx: int, parsed):
        a = self.analysis
        s = a.segments[idx]
        old = s.symbol(a.tonic, a.mode)
        root, q, bass = parsed
        alts = [old] + [x for x in s.alternatives if x != old]
        a.segments[idx] = ChordSegment(s.start, s.end, root, q, bass, 1.0, alts)
        a.notes.append(f"Von Hand: {fmt_time(s.start)} {old} → {a.segments[idx].symbol(a.tonic, a.mode)}")
        self._autosave()
        self._regrid()
        self.status(f"{old} → {a.segments[idx].symbol(a.tonic, a.mode)} (gespeichert)")

    # ---------------------------------------------------------------- Transport
    def toggle_play(self):
        if self.player.data is None:
            return
        if self.player.playing:
            self.player.pause()
        else:
            self.player.play()

    def stop(self):
        self.player.stop()

    def skip(self, dt: float):
        self.player.seek(self.player.position() + dt)

    def _on_slide(self, value):
        if self.player.duration:
            self.lbl_time.configure(text=f"{fmt_time(value * self.player.duration)} / {fmt_time(self.player.duration)}")

    def _on_slide_release(self, event):
        self._dragging = False
        if self.player.duration:
            self.player.seek(self.slider.get() * self.player.duration)

    def _on_speed(self, value: str):
        speed = round(int(value.split()[0]) / 100, 2)
        self.cfg["speed"] = speed
        save_config(self.cfg)
        if self.player.set_speed(speed):
            self.status(f"Tempo {value}")
            return
        self.set_busy(True, f"Berechne Tempo {value} (Tonhöhe bleibt gleich) …")
        self.player.prepare_speed(speed, on_done=lambda s: self.q.put(("speed_ready", s)))

    def set_a(self):
        self.loop_a = self._snap(self.player.position())
        self._loop_label()

    def set_b(self):
        self.loop_b = self._snap(self.player.position(), end=True)
        if self.loop_a is not None:
            self.var_loop.set(True)
        self._apply_loop()

    def _snap(self, t: float, end: bool = False) -> float:
        """Auf den nächsten Taktanfang runden (B: Taktende)."""
        if not self.grid or not self.grid.bars:
            return t
        edges = [b.start for b in self.grid.bars] + [self.grid.bars[-1].end]
        return min(edges, key=lambda e: abs(e - t))

    def on_chart_click(self, item, t0: float):
        self.player.seek(t0)
        if not self.player.playing:
            self._update_now(t0, force=True)

    def on_chart_shift_click(self, item):
        """1. Shift-Klick: dieser Takt als Loop. 2. Shift-Klick: Bereich bis hierher. Dann von vorn."""
        anchor = getattr(self, "_shift_anchor", None)
        if anchor is None:
            self.loop_a, self.loop_b = item["start"], item["end"]
            self._shift_anchor = item
        else:
            self.loop_a = min(anchor["start"], item["start"])
            self.loop_b = max(anchor["end"], item["end"])
            self._shift_anchor = None
        self.var_loop.set(True)
        self._apply_loop()

    def _loop_label(self):
        a, b = self.loop_a, self.loop_b
        txt = f"A {fmt_time(a)}" if a is not None else "A –"
        txt += f"  ·  B {fmt_time(b)}" if b is not None else "  ·  B –"
        self.lbl_loop.configure(text=txt)

    def _apply_loop(self):
        self._loop_label()
        rng = self.loop_range()
        self.player.set_loop(*(rng if rng else (None, None)))
        self.chart.redraw()

    # ---------------------------------------------------------------- Anzeige
    def _chord_at(self, t: float):
        if not self._timeline:
            return None, None
        i = bisect.bisect_right(self._tl_starts, t) - 1
        cur = self._timeline[i] if i >= 0 and t < self._timeline[i][1] + 0.05 else None
        nxt = None
        for j in range(max(i + 1, 0), len(self._timeline)):
            c = self._timeline[j][2]
            if not c.is_n and (cur is None or (c.root, c.quality, c.bass) != (cur[2].root, cur[2].quality, cur[2].bass)):
                nxt = self._timeline[j]
                break
        return cur, nxt

    def _update_now(self, t: float, force: bool = False):
        a = self.analysis
        if not a:
            return
        cur, nxt = self._chord_at(t)
        bar_txt = "Intro" if cur and cur[3] == 0 else (f"Takt {cur[3]}" if cur else "")
        if cur and cur[3] and self.grid:
            bar = self.grid.bars[cur[3] - 1]
            beat = bisect.bisect_right(bar.beat_times, t)
            bar_txt += f"  ·  Schlag {max(1, beat)}"
        sec = self.section_name(t)
        self.lbl_pos.configure(text=(sec + "  ·  " if sec else "") + bar_txt)
        key = id(cur[2]) if cur else None
        if key == self._last_chord and not force:
            if nxt:
                self.lbl_next.configure(text=f"{nxt[2] and self._sym(nxt[2])}  in {max(0.0, nxt[0] - t):.1f} s")
            return
        self._last_chord = key
        if not cur or cur[2].is_n:
            self.lbl_chord.configure(text="N.C." if cur else "–")
            self.lbl_roman.configure(text="")
            self.lbl_keys.configure(text="")
            self.kb.set_notes()
        else:
            c = cur[2]
            self.lbl_chord.configure(text=self._sym(c))
            self.lbl_roman.configure(text=roman(c.root, c.quality, c.bass, a.tonic, a.mode))
            flats = voc.use_flats(a.tonic, a.mode) or "b" in self._sym(c)[1:2]
            self.lbl_keys.configure(text="LH " + " ".join(note_name(n, flats) for n in c.lh[:1]) +
                                         "   RH " + " ".join(note_name(n, flats) for n in c.rh))
            self.kb.set_notes(c.lh, c.rh, flats)
        self.lbl_next.configure(text=f"{self._sym(nxt[2])}  in {max(0.0, nxt[0] - t):.1f} s" if nxt else "")
        if self.chart.items:
            self.chart.highlight(self.chart.item_at(t))

    def _sym(self, c) -> str:
        a = self.analysis
        return "N.C." if c.is_n else voc.chord_symbol(c.root, c.quality, c.bass, a.tonic, a.mode)

    def _tick(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                self._handle(kind, payload)
        except queue.Empty:
            pass
        p = self.player
        if p.data is not None:
            p.tick()
            t = p.position()
            if not self._dragging and p.duration:
                self.slider.set(t / p.duration)
                self.lbl_time.configure(text=f"{fmt_time(t)} / {fmt_time(p.duration)}")
            self.btn_play.configure(text="❚❚" if p.playing else "▶")
            if p.playing:
                self._update_now(t)
        self.after(40, self._tick)

    def _handle(self, kind, payload):
        if kind == "status":
            self.status(payload)
        elif kind == "audio_loaded":
            self.status("Audio geladen. Erkenne Akkorde …")
            speed = float(self.cfg.get("speed", 1.0))
            if speed != 1.0:
                self.player.prepare_speed(speed, on_done=lambda s: self.q.put(("speed_ready", s)))
        elif kind == "analysis":
            a, msg = payload
            self.analysis = a
            self._regrid()
            self.set_busy(False, msg + "  Leertaste = Start/Pause, Rechtsklick auf einen Takt = Akkord korrigieren.")
            self._update_now(0.0, force=True)
        elif kind == "speed_ready":
            want = round(int(self.var_speed.get().split()[0]) / 100, 2)
            if payload == want:
                self.player.set_speed(payload)
            if not self.player._pending:
                self.set_busy(False, f"Tempo {self.var_speed.get()} bereit.")
        elif kind == "error":
            self.set_busy(False, payload)
            messagebox.showerror(APP_NAME, payload)

    # ---------------------------------------------------------------- Export
    def export(self):
        if not self.analysis:
            return
        out = filedialog.askdirectory(title="Ordner für Leadsheet und MIDI",
                                      initialdir=self.cfg.get("export_dir", self.cfg.get("last_dir")))
        if not out:
            return
        self.cfg["export_dir"] = out
        save_config(self.cfg)
        from .sheet import export_sheet
        try:
            files = export_sheet(self.analysis, out, title=Path(self.audio_path).stem.replace("_", " "),
                                 meter=self.meter_override, tempo_factor=self.tempo_factor)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror(APP_NAME, f"Export fehlgeschlagen: {exc}")
            return
        self.status("Gespeichert: " + "  ·  ".join(Path(f).name for f in files))
        webbrowser.open(Path(files[0]).resolve().as_uri())

    def _close(self):
        self.player.stop()
        save_config(self.cfg)
        self.destroy()


def main():
    # Im gebauten Fensterprogramm gibt es keine Konsole: Ausgaben von Bibliotheken ins Leere leiten
    if sys.stdout is None or sys.stderr is None:
        devnull = open(os.devnull, "w", encoding="utf-8")
        sys.stdout = sys.stdout or devnull
        sys.stderr = sys.stderr or devnull
    if len(sys.argv) > 2 and sys.argv[1] == "--selbsttest":
        # Prüft im gebauten Programm, ob Erkennung und Export funktionieren (ohne Fenster)
        from .pipeline import analyze
        from .sheet import export_sheet
        backend = sys.argv[3] if len(sys.argv) > 3 else "auto"
        if backend == "auto":
            from .ml_backend import available
            backend = "ml" if available() else "dsp"
        a = analyze(sys.argv[2], backend=backend)
        out = export_sheet(a, str(data_dir() / "selbsttest"), title="Selbsttest")
        Path(data_dir() / "selbsttest" / "ergebnis.txt").write_text(
            f"{backend}: {len(a.segments)} Akkorde, {key_name_de(a.tonic, a.mode)}\n" + "\n".join(out),
            encoding="utf-8")
        print(backend, len(a.segments), out)
        return
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
