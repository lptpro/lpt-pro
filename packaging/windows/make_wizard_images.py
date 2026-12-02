# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the installer's pictures from the app icon (run again after changing the icon).

    python packaging/windows/make_wizard_images.py [path/to/a/bold.ttf path/to/a/regular.ttf]

Makes, in packaging/windows/wizard/:
  panel-<w>.png   the tall panel on the Welcome and Finish pages (one per screen scaling)
  small-<n>.png   the small picture at the top right of the other pages (transparent)
"""
from __future__ import annotations

import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(HERE, "..", "..", "lptpro", "icon.png")
OUT = os.path.join(HERE, "wizard")

# sizes of the picture areas at 100%, 125%, 150%, 175%, 200%, 250% screen scaling
PANELS = [(202, 386), (269, 515), (336, 643), (403, 772), (430, 824), (551, 1055)]
SMALL = [58, 77, 97, 116, 124]

TOP, BOTTOM = (0x2A, 0x35, 0x50), (0x15, 0x17, 0x1B)


def _font(path: str | None, size: int):
    try:
        return ImageFont.truetype(path, size) if path else ImageFont.load_default(size)
    except OSError:
        return ImageFont.load_default(size)


def panel(w: int, h: int, icon: Image.Image, bold: str | None, regular: str | None) -> Image.Image:
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(TOP, BOTTOM)))
    side = round(w * 0.80)
    ic = icon.resize((side, side), Image.LANCZOS)
    im.paste(ic, ((w - side) // 2, round(h * 0.17)), ic)
    title = _font(bold, round(w * 0.135))
    sub = _font(regular, round(w * 0.068))
    y = round(h * 0.17) + side + round(h * 0.05)
    for text, font, colour, gap in (("LPT Pro", title, (255, 255, 255), 0.035),
                                    ("Local Photo Transfer", sub, (0xAA, 0xB2, 0xBC), 0)):
        x0, y0, x1, y1 = d.textbbox((0, 0), text, font=font)
        d.text(((w - (x1 - x0)) // 2 - x0, y - y0), text, font=font, fill=colour)
        y += (y1 - y0) + round(h * gap)
    return im


def main():
    bold = sys.argv[1] if len(sys.argv) > 1 else None
    regular = sys.argv[2] if len(sys.argv) > 2 else bold
    icon = Image.open(ICON).convert("RGBA")
    os.makedirs(OUT, exist_ok=True)
    for w, h in PANELS:
        panel(w, h, icon, bold, regular).save(os.path.join(OUT, f"panel-{w}.png"))
    for n in SMALL:
        icon.resize((n, n), Image.LANCZOS).save(os.path.join(OUT, f"small-{n}.png"))
    print("written to", OUT)


if __name__ == "__main__":
    main()
