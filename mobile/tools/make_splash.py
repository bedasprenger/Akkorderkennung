"""Startbild: dunkler Grund mit der Klaviatur aus dem Icon (alle splash.png ersetzen)."""
import glob, sys
from PIL import Image
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from make_icons import draw, BG  # noqa: E402

for p in glob.glob(sys.argv[1] + "/drawable*/splash.png"):
    w, h = Image.open(p).size
    im = Image.new("RGBA", (w, h), BG + (255,))
    k = int(min(w, h) * 0.45)
    ic = draw(k, False, 0.0)
    im.paste(ic, ((w - k) // 2, (h - k) // 2), ic)
    im.convert("RGB").save(p)
print("Splash ok")
