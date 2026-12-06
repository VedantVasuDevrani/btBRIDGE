#!/usr/bin/env python3
"""Regenerate the app icons in btbridge/web/ (needs Pillow + numpy): black vinyl with brass headphones."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "btbridge" / "web"
BG = [(0.0, (12, 11, 10)), (0.6, (27, 21, 17)), (1.0, (46, 34, 20))]
BRASS = [(0.0, (240, 214, 150)), (0.45, (200, 160, 74)), (1.0, (122, 92, 36))]


def ramp(s: int, stops, diagonal: bool) -> Image.Image:
    yy, xx = np.mgrid[0:s, 0:s]
    t = (xx + yy) / (2.0 * (s - 1)) if diagonal else yy / (s - 1.0)
    out = np.zeros((s, s, 3), dtype=np.float32)
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        m = (t >= t0) & (t <= t1)
        k = ((t - t0) / (t1 - t0))[m][:, None]
        out[m] = np.array(c0) * (1 - k) + np.array(c1) * k
    return Image.fromarray(out.astype("uint8"), "RGB")


def icon(size: int) -> Image.Image:
    s = size * 4
    im = ramp(s, BG, True)
    mask = Image.new("L", (s, s), 0)
    d = ImageDraw.Draw(mask)
    w = int(s * 0.085)
    d.arc((s * .22, s * .20, s * .78, s * .80), 180, 360, fill=255, width=w)           # headband
    for x0 in (.15, .69):                                                              # ear cups
        d.rounded_rectangle((s * x0, s * .50, s * (x0 + .16), s * .78), radius=int(s * .055), fill=255)
    im.paste(ramp(s, BRASS, False), (0, 0), mask)                                      # brass-plated glyph
    ring = ImageDraw.Draw(im)                                                          # fine brass keyline
    ring.rounded_rectangle((s * .035, s * .035, s * .965, s * .965), radius=int(s * .16), outline=(138, 106, 47), width=max(2, s // 150))
    return im.resize((size, size), Image.LANCZOS)


for n in (180, 192, 512):
    icon(n).save(OUT / f"icon-{n}.png")
print("icons written to", OUT)
