"""Referenzwerte aus der Python-Kette (librosa + lv-chordia) für die JS-Tests."""
import json, sys, warnings
import numpy as np
warnings.simplefilter("ignore")
import librosa, torch
from lv_chordia.chord_recognition import chord_recognition, MODEL_NAMES
from lv_chordia.chordnet_ismir_naive import ChordNet
from lv_chordia.mir.nn.train import NetworkInterface

path, out = sys.argv[1], sys.argv[2]
y, sr = librosa.load(path, sr=22050, mono=True)
tuning = librosa.estimate_tuning(y=y, sr=sr, bins_per_octave=36)
C = np.abs(librosa.hybrid_cqt(y, bins_per_octave=36, fmin=librosa.note_to_hz('F#0'), n_bins=288,
                              tuning=None, hop_length=512)).T.astype(np.float32)
probs = []
for n in MODEL_NAMES:
    net = NetworkInterface(ChordNet(None), n, load_checkpoint=False)
    probs.append(net.inference(C))
probs = [np.mean([p[i] for p in probs], axis=0) for i in range(6)]
lab = chord_recognition(path, "full")
np.savez_compressed(out, y=y, tuning=tuning, cqt=C, *probs)
json.dump(lab, open(out.replace(".npz", ".lab.json"), "w"))
print(path, "tuning", tuning, C.shape, len(lab))
