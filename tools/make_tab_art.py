#!/usr/bin/env python3
"""Build the LIBRARY tab artwork from the toolkit's native tab frames.

Same technique as the toolkit's scripts/generate_sample_tabs.py: keep the
player's own frame, fill and border, erase the right-hand label and letter
"LIBRARY" with the pad glyph atlas (the player's typeface as artwork), in the
ink colour the original label used. No external font is involved.

Usage: python tools/make_tab_art.py <toolkit checkout> [out dir]
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

from PIL import Image, ImageChops

W, H = 180, 50
WORD = "LIBRARY"


def read(path: Path) -> Image.Image:
    return Image.frombytes("RGB", (W, H), path.read_bytes(), "raw", "BGR;16")


def write(path: Path, image: Image.Image) -> None:
    data = b"".join(struct.pack("<H", ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3))
                    for r, g, b in (image.get_flattened_data() if hasattr(image, "get_flattened_data") else image.getdata()))
    path.write_bytes(data)


def diff(a, b):
    return sum(abs(a[i] - b[i]) for i in range(3))


def word_mask(toolkit: Path, height: int) -> Image.Image:
    sys.path.insert(0, str(toolkit))
    from app.preview.atlas import INACTIVE, Atlas  # noqa: E402
    atlas = Atlas.load(toolkit / "mod/modules/core/assets/glyph-atlas-dark.rgb565")
    ground = atlas.ground(INACTIVE)
    img = Image.new("RGB", (atlas.width(WORD) + 16, atlas.cell_height), ground)
    atlas.draw(img, WORD, 8, 0, INACTIVE)
    mask = ImageChops.difference(img, Image.new("RGB", img.size, ground)).convert("L")
    mask = mask.crop(mask.getbbox())
    width = round(mask.width * height / mask.height)
    mask = mask.resize((width, height), Image.Resampling.LANCZOS)
    peak = max(mask.getextrema()[1], 1)
    return mask.point(lambda p: min(255, p * 255 // peak))


def relabel(img: Image.Image, box: tuple[int, int, int, int], mask: Image.Image) -> Image.Image:
    """Erase the label inside `box` and centre `mask` there in the old ink."""
    out = img.copy()
    x1, y1, x2, y2 = box
    pixels = [out.getpixel((x, y)) for y in range(y1, y2) for x in range(x1, x2)]
    ground = max(set(pixels), key=pixels.count)
    ink = max(pixels, key=lambda p: diff(p, ground))
    out.paste(ground, (x1, y1, x2, y2))
    cx = (x1 + x2) // 2 - mask.width // 2
    cy = (y1 + y2) // 2 - mask.height // 2
    out.paste(ink, (cx, cy, cx + mask.width, cy + mask.height), mask)
    return out


THEME_C = r"""
#define _DEFAULT_SOURCE
#define RX3_PLATFORM_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#include "theme-white/rx3_theme_decl.h"
#include "theme-white/rx3_theme_pixels.h"
int main(int argc, char **argv) {
    static uint16_t px[9000];
    for (int a = 1; a + 1 < argc; a += 2) {
        FILE *d = fopen(argv[a], "rb");
        if (!d || fread(px, 2, 9000, d) != 9000) return 1;
        fclose(d);
        for (int i = 0; i < 9000; i++) px[i] = theme_pixel_light_for_image(0u, px[i], 0);
        FILE *l = fopen(argv[a + 1], "wb");
        if (!l || fwrite(px, 2, 9000, l) != 9000) return 1;
        fclose(l);
    }
    return 0;
}
"""


def lighten(toolkit: Path, pairs: list[tuple[Path, Path]]) -> None:
    """Light artwork = the dark artwork as the toolkit's LIGHT theme converts it
    (the toolkit tests require exactly this). Compiled from its own header."""
    import shutil
    import subprocess
    import tempfile
    cc = shutil.which("clang") or shutil.which("cc")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "theme.c"
        src.write_text(THEME_C)
        exe = Path(d) / "theme"
        subprocess.run([cc, "-std=c11", "-O2", "-Wno-unused-function", "-Wno-unused-variable",
                        "-I", str(toolkit / "mod/modules"), str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe), *[str(x) for pair in pairs for x in pair]], check=True)


def main(toolkit: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    mask = word_mask(toolkit, 15)            # SAMPLES tabs use a 15 px cap band too
    narrow = mask.resize((min(mask.width, 74), 15), Image.Resampling.LANCZOS)
    mods = toolkit / "mod/modules"
    for suffix in ("",):
        jobs = {
            "library-selected": (mods / "stems/assets" / f"stems-selected{suffix}.rgb565", (93, 8, 177, 43), narrow),
            "key-selected-library": (mods / "keyshift/assets" / f"key-selected{suffix}.rgb565", (93, 8, 177, 43), narrow),
            "none-selected-library": (mods / "keyshift/assets" / f"none-selected{suffix}.rgb565", (93, 8, 177, 43), narrow),
            "single-library-none": (mods / "stems/assets" / f"single-stems-none{suffix}.rgb565", (8, 8, 172, 43), mask),
            "single-library-selected": (mods / "stems/assets" / f"single-stems-selected{suffix}.rgb565", (8, 8, 172, 43), mask),
        }
        for name, (src, box, m) in jobs.items():
            write(out / f"{name}{suffix}.rgb565", relabel(read(src), box, m))
    lighten(toolkit, [(out / f"{n}.rgb565", out / f"{n}-light.rgb565") for n in
                      ("library-selected", "key-selected-library", "none-selected-library",
                       "single-library-none", "single-library-selected")])


if __name__ == "__main__":
    tk = Path(sys.argv[1])
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[1] / "toolkit/library-manager/assets"
    main(tk, dest)
