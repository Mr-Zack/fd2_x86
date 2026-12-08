#!/usr/bin/env python3
"""Task 5 bright-phase tracker: figure blobs + exact icon match.

The bright-phase background (rest-point map) is static, so diffing a
frame against night-06 (nearly figure-free) isolates the figures.
Each diff blob is matched against ALL FDICON icons with the exact
pixel-count method (task 4), and the best (icon, score/written, x, y)
per blob is reported.

Usage: python3 t5_track_bright.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path
from scipy import ndimage

TS = Path("t5-nightwalk")


def match_at(fr, rgb, msk, wr, cx, cy, span=2):
    best = (0, -1, 0, 0, 0)
    for dy in range(-span, span + 1):
        for dx in range(-span, span + 1):
            x, y = cx + dx, cy + dy
            if x < 0 or y < 0 or x + 24 > 320 or y + 24 > 200:
                continue
            patch = fr[y:y + 24, x:x + 24]
            eq = (patch[None, :, :, :] == rgb) & msk[:, :, :, None]
            s = eq.sum(axis=(1, 2, 3)) // 3
            i = int(s.argmax())
            if s[i] > best[0]:
                best = (int(s[i]), i, x, y, int(wr[i]))
    return best


def main():
    icons = load_icons_all()
    rgb = np.stack([ic[0] for ic in icons])
    msk = np.stack([ic[1] for ic in icons])
    wr = msk.sum(axis=(1, 2))
    ref = np.asarray(Image.open(TS / "night-06.png").convert("RGB")).astype(int)
    for n in range(7, 14):
        p = TS / f"night-{n:02d}.png"
        fr = np.asarray(Image.open(p).convert("RGB"))
        fri = fr.astype(int)
        d = (np.abs(fri - ref).sum(axis=2) > 30)
        lab, k = ndimage.label(d)
        print(f"== night-{n:02d} ({k} blobs) ==")
        for b in range(1, k + 1):
            ys, xs = np.where(lab == b)
            area = len(xs)
            if area < 40:
                continue
            x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
            # figure top-left is near the blob's top-left; try the
            # blob bbox as the icon box (icons are 24x24).
            cx, cy = int(x0), int(y0)
            s, icon, x, y, w = match_at(fri.astype(np.int16), rgb, msk, wr, cx, cy, span=3)
            print(f"  blob area={area} bbox x[{x0},{x1}] y[{y0},{y1}] "
                  f"-> icon {icon} {s}/{w} @{x},{y}", flush=True)


if __name__ == "__main__":
    main()
