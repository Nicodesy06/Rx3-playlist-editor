#!/usr/bin/env python3
"""Draw the app icon (pad-blue LIBRARY button on the console's black) and write
packaging/icon.png, icon.ico (Windows) and icon.icns (macOS). Pillow only."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "packaging"


def font(size):
    for name in ("DejaVuSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf", "Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw(size=1024):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = size // 5
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=(14, 14, 16, 255))
    m = size // 9
    # tab strip: KEY | LIBRARY, LIBRARY selected (native tab grey)
    top, h = int(size * .2), int(size * .2)
    d.rectangle([m, top, size - m, top + h], outline=(128, 124, 123, 255), width=size // 64)
    d.rectangle([size // 2, top, size - m, top + h], fill=(128, 124, 123, 255))
    # pad row: one lit (pad blue) + three dark pads
    py, ph = int(size * .55), int(size * .22)
    w = (size - 2 * m) // 3
    d.rectangle([m, py, m + w * 2 - size // 40, py + ph], fill=(0, 125, 230, 255))
    d.rectangle([m + w * 2 + size // 40, py, size - m, py + ph], fill=(40, 40, 44, 255))
    f = font(int(ph * .5))
    d.text((m + w - size // 80, py + ph // 2), "LIB", font=f, fill="white", anchor="mm")
    return im


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    im = draw()
    im.save(OUT / "icon.png")
    im.save(OUT / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    im.save(OUT / "icon.icns")
    print("icons written to", OUT)
