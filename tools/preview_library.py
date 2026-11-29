#!/usr/bin/env python3
"""Render the LIBRARY tab and pad row as the deck would draw them.

Uses the toolkit's own preview renderer (app.preview: native glyph atlas and
row geometry) and this module's tab artwork. A picture, not a simulator.
Usage: python tools/preview_library.py <toolkit checkout> <out.png>
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

tk = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
sys.path.insert(0, str(tk))
from app.preview.atlas import INACTIVE, SELECTED  # noqa: E402
from app.preview.row import BUTTON, TOGGLE, Widget, render  # noqa: E402

ASSETS = Path(__file__).resolve().parents[1] / "toolkit/library-manager/assets"


def tab(name, theme):
    suffix = "-light" if theme == "light" else ""
    return Image.frombytes("RGB", (180, 50), (ASSETS / f"{name}{suffix}.rgb565").read_bytes(), "raw", "BGR;16")


ROOM = [11, 11, 11, 9, 7, 6, 5]       # same table as the module's caption_room()


def shorten(name, room):
    letters = sum(1 for c in name if c != " ")
    squeeze = len(name) > room and letters <= room
    out = "".join(c for c in name if not (squeeze and c == " "))[:room]
    return out.rstrip()


def row(names, lit, mode, theme):
    names = [shorten(n, ROOM[min(len(names), 6)]) for n in names]
    ws = [Widget(TOGGLE, captions=[n], states=[SELECTED if i in lit else INACTIVE]) for i, n in enumerate(names)]
    ws.append(Widget(BUTTON, captions=["UNDO"], states=[INACTIVE]))
    return render(ws, theme=theme, scope="deck")


scenes = [
    ("3 playlists (default): loaded track is in INBOX", ["INBOX", "WARM UP", "PEAK TIME"], {0}, ""),
    ("after tapping WARM UP with LIBRARY TAP = MOVE", ["INBOX", "WARM UP", "PEAK TIME"], {1}, ""),
    ("5 playlists (Utility: LIBRARY BUTTONS)", ["KEEP", "MAYBE", "PASS", "OPENING", "CLOSING"], {0, 3}, ""),
]
panels = []
for theme in ("dark", "light"):
    for title, names, lit, mode in scenes:
        band = row(names, lit, mode, theme)
        canvas = Image.new("RGB", (band.width, band.height + 70), band.getpixel((2, 2)))
        canvas.paste(tab("library-selected", theme), (10, 8))
        canvas.paste(tab("library-selected", theme), (650, 8))
        canvas.paste(band, (0, 66))
        d = ImageDraw.Draw(canvas)
        d.text((210, 24), f"{title}  ({theme})", fill=(200, 60, 20))
        panels.append(canvas)
sheet = Image.new("RGB", (panels[0].width, sum(p.height + 6 for p in panels)), (60, 60, 60))
y = 0
for p in panels:
    sheet.paste(p, (0, y))
    y += p.height + 6
sheet.save(out)
print(out, sheet.size)
