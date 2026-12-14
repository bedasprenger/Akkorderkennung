# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Spezifikation für das Windows-Programm (Ordner-Build, startet schneller als --onefile,
# weil PyTorch und das Modell nicht bei jedem Start entpackt werden müssen).
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = []
hiddenimports = []
datas += collect_data_files("customtkinter")
datas += collect_data_files("librosa")          # u. a. .pyi-Stubs für lazy_loader
hiddenimports += collect_submodules("akkorderkennung")

# ML-Backend (optional): Paket-Daten und die 5 Modellgewichte (share/lv-chordia/cache_data)
# Module werden aus dem Paketordner gelistet statt importiert: lv-chordia importiert h5py,
# das unter Python 3.15 fehlen darf (zur Laufzeit ersetzt ml_backend._ensure_h5py es).
import importlib.util
_spec = importlib.util.find_spec("lv_chordia")
if _spec is not None and _spec.submodule_search_locations:
    _root = list(_spec.submodule_search_locations)[0]
    datas += collect_data_files("lv_chordia")
    for _dir, _subdirs, _files in os.walk(_root):
        _subdirs[:] = [d for d in _subdirs if d != "__pycache__"]
        _mod = "lv_chordia" + _dir[len(_root):].replace(os.sep, ".")
        hiddenimports.append(_mod)          # auch Namespace-Pakete wie lv_chordia.data
        hiddenimports += [f"{_mod}.{f[:-3]}" for f in _files if f.endswith(".py") and f != "__init__.py"]
    weights = os.path.join(sys.prefix, "share", "lv-chordia", "cache_data")
    if os.path.isdir(weights):
        datas.append((weights, os.path.join("share", "lv-chordia", "cache_data")))
    else:
        print("WARNUNG: Modellgewichte von lv-chordia nicht gefunden:", weights)
else:
    print("Hinweis: lv-chordia nicht installiert - Programm nutzt nur die Signalanalyse.")

a = Analysis(
    ["Akkorderkennung.pyw"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["matplotlib", "IPython", "pytest", "google.genai"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Akkorderkennung",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Akkorderkennung")
