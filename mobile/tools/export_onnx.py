"""lv-chordia-Ensemble (5 Netze) als ein ONNX-Modell exportieren.

Eingabe:  cqt  float32 [T, 288]  (|hybrid_cqt|, 36 Bins/Oktave ab F#0, sr 22050, hop 512)
Ausgabe:  triad [T, 86], bass [T, 13], s7 [T, 4], s9 [T, 4], s11 [T, 3], s13 [T, 3]
          (über die fünf Netze gemittelte Softmax-Wahrscheinlichkeiten, wie in lv_chordia)
Aufruf:   python export_onnx.py ../www/model/chordnet.onnx
"""
import os
import sys
import warnings

import torch
import torch.nn.functional as F

warnings.simplefilter("ignore")
from lv_chordia.chordnet_ismir_naive import SHIFT_HIGH, SHIFT_STEP, SPEC_DIM, ChordNet  # noqa: E402
from lv_chordia.chord_recognition import MODEL_NAMES  # noqa: E402
from lv_chordia.mir.nn.train import NetworkInterface  # noqa: E402


class Ensemble(torch.nn.Module):
    def __init__(self, nets):
        super().__init__()
        self.nets = torch.nn.ModuleList(nets)

    def forward(self, cqt):
        x = cqt[:, SHIFT_HIGH * SHIFT_STEP:SHIFT_HIGH * SHIFT_STEP + SPEC_DIM].unsqueeze(0)
        acc = None
        for net in self.nets:
            outs = [F.softmax(o, dim=1) for o in net(x)]
            acc = outs if acc is None else [a + o for a, o in zip(acc, outs)]
        return tuple(a / len(self.nets) for a in acc)


def load_nets():
    nets = []
    for name in MODEL_NAMES:
        ni = NetworkInterface(ChordNet(None), name, load_checkpoint=False)
        assert ni.finalized, name
        ni.net.eval()
        nets.append(ni.net)
    return nets


if __name__ == "__main__":
    out = sys.argv[1]
    model = Ensemble(load_nets()).eval()
    dummy = torch.rand(400, 288)
    torch.onnx.export(model, (dummy,), out, input_names=["cqt"],
                      output_names=["triad", "bass", "s7", "s9", "s11", "s13"],
                      dynamic_axes={"cqt": {0: "T"}, **{k: {0: "T"} for k in
                                    ["triad", "bass", "s7", "s9", "s11", "s13"]}},
                      opset_version=17, dynamo=False)
    print("ok", out, os.path.getsize(out) // 1024, "KB")
