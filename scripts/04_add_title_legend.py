"""
STEP 4 - Add the title, subtitle, credits line and colour legend.

forge3d's own map-plate tools (MapPlate) need a paid Pro licence, so this
step uses Pillow (free) to letter the map, styled like the reference.

Run:  python 04_add_title_legend.py            (uses the full render)
      python 04_add_title_legend.py --preview  (uses the preview render)
Output: output/Lokoja_Confluence_REM_3D.png
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from config import (RENDER_RAW, RENDER_PREVIEW, FINAL_MAP, TITLE, SUBTITLE,
                    CREDITS, LEGEND_TITLE, REM_MAX_M, OUTPUT)

preview = "--preview" in sys.argv
src = RENDER_PREVIEW if preview else RENDER_RAW
out = OUTPUT / "Lokoja_Confluence_REM_3D_preview.png" if preview else FINAL_MAP

img = Image.open(src).convert("RGB")
W, H = img.size
s = W / 1920  # scale everything to the image width


def font(names, size):
    """Try Windows fonts first, then common Linux/Mac ones."""
    for n in names:
        for folder in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu",
                       "/Library/Fonts", ""):
            p = Path(folder) / n
            try:
                return ImageFont.truetype(str(p), int(size))
            except OSError:
                continue
    return ImageFont.load_default()


# Bahnschrift ships with Windows 10/11 and has a condensed, DIN-like look
title_f = font(["bahnschrift.ttf", "DejaVuSansCondensed-Bold.ttf"], 52 * s)
sub_f = font(["segoeuib.ttf", "DejaVuSans-Bold.ttf"], 22 * s)
small_f = font(["segoeui.ttf", "DejaVuSans.ttf"], 15 * s)
leg_f = font(["segoeui.ttf", "DejaVuSans.ttf"], 15 * s)

# soft dark band behind the text at the top so it stays readable
arr = np.asarray(img).astype(np.float32)
band = np.clip(1 - np.linspace(0, 1, int(260 * s)) ** 1.5, 0, 1)[:, None, None] * 0.45
arr[: len(band)] *= 1 - band
img = Image.fromarray(arr.astype(np.uint8))
d = ImageDraw.Draw(img)

x0, y0 = int(40 * s), int(30 * s)
d.text((x0, y0), TITLE, font=title_f, fill=(236, 236, 232))
d.text((x0, y0 + 68 * s), SUBTITLE, font=sub_f, fill=(222, 222, 216))
d.text((x0, y0 + 104 * s), CREDITS, font=small_f, fill=(150, 156, 162))

# ---------------------------------------------------------------- legend
# Same colours as the RAMP in 03_render_3d.py (sRGB here, for the screen)
ramp = [(0.0, "#0a2340"), (1.0, "#123f66"), (3.0, "#2f6f9c"),
        (7.0, "#7ea6bd"), (12.0, "#c2cfcf"), (REM_MAX_M, "#f2efe6")]
lw, lh = int(300 * s), int(10 * s)
lx, ly = W - lw - int(45 * s), int(58 * s)
stops = np.array([v for v, _ in ramp]) / REM_MAX_M
cols = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for _, c in ramp])
xs = np.linspace(0, 1, lw)
bar = np.stack([np.interp(xs, stops, cols[:, ch]) for ch in range(3)], -1)
bar = np.repeat(bar[None], lh, 0).astype(np.uint8)
img.paste(Image.fromarray(bar), (lx, ly))

d.text((lx, ly - 24 * s), LEGEND_TITLE, font=leg_f, fill=(210, 212, 214))
labels = [(0, "River"), (10, "10 m"), (REM_MAX_M, f"{REM_MAX_M} m +")]
for val, text in labels:
    tx = lx + int(val / REM_MAX_M * lw)
    tw = d.textlength(text, font=leg_f)
    tx = min(max(tx - tw / 2, lx), lx + lw - tw)
    if val == 0:
        tx = lx
    d.text((tx, ly + lh + 6 * s), text, font=leg_f, fill=(200, 204, 208))

img.save(out)
print("Final map saved:", out)
