"""Akkord-Vokabular des lv-chordia-Decoders (full_chord_list) als JSON für xhmm.js."""
import importlib.resources, json, sys
from lv_chordia.extractors.xhmm_ismir import XHMMDecoder

with importlib.resources.path("lv_chordia.data", "full_chord_list.txt") as p:
    hmm = XHMMDecoder(template_file=str(p))
# Einträge: [triad, bass, s7, s9, s11, s13, name]
rows = [list(map(int, a)) + [n] for a, n in hmm.known_chord_array]
json.dump({"diff_trans_penalty": hmm.diff_trans_penalty, "chords": rows},
          open(sys.argv[1], "w"), separators=(",", ":"))
print(len(rows))
