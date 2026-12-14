"""App-Icon: Mini-Klaviatur mit blauer und goldener Taste auf dunklem Grund."""
import sys
from PIL import Image, ImageDraw

RES = sys.argv[1] if len(sys.argv) > 1 else ""
BG, LH, RH = (21, 22, 26), (59, 130, 246), (245, 165, 36)


def draw(size, full_bg, inset):
    im = Image.new("RGBA", (size, size), BG + (255,) if full_bg else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size * (1 - 2 * inset)
    x0, y0 = size * inset, size * inset + s * 0.18
    ww, wh = s / 7, s * 0.64
    for i in range(7):
        col = LH if i == 0 else RH if i in (2, 4) else (244, 244, 242)
        d.rounded_rectangle([x0 + i * ww + ww * 0.04, y0, x0 + (i + 1) * ww - ww * 0.04, y0 + wh], radius=ww * 0.12, fill=col)
    for i in (1, 2, 4, 5, 6):
        bx = x0 + i * ww - ww * 0.32
        d.rounded_rectangle([bx, y0, bx + ww * 0.64, y0 + wh * 0.6], radius=ww * 0.08, fill=(27, 27, 31))
    return im


if __name__ == "__main__":
  for name, f in {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}.items():
      draw(int(108 * f), False, 0.25).save(f"{RES}/mipmap-{name}/ic_launcher_foreground.png")
      leg = draw(int(48 * f), True, 0.12)
      leg.save(f"{RES}/mipmap-{name}/ic_launcher.png")
      mask = Image.new("L", leg.size, 0)
      ImageDraw.Draw(mask).ellipse([0, 0, leg.size[0] - 1, leg.size[1] - 1], fill=255)
      rnd = Image.new("RGBA", leg.size, (0, 0, 0, 0))
      rnd.paste(draw(int(48 * f), True, 0.2), (0, 0), mask)
      rnd.save(f"{RES}/mipmap-{name}/ic_launcher_round.png")
  print("Icons ok")
