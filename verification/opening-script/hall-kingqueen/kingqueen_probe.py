#!/usr/bin/env python3
"""Find the king/queen map sprites in the original s1b2 frame.
Diff vs the static map32 render at viewport (68,92); clusters in the
visible top region (above the bottom dialogue box); template-match
each cluster against all FDICON icons."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

sys.path.insert(0, "/home/hatch/workspace/fd2_x86/verification/opening-script")
from guard_probe import load_icons_all, match_crop

REPO = Path("/home/hatch/workspace/fd2_x86")
FRAME = REPO / "verification/opening-script/hall-kingqueen/native/s1b2-native.png"
MAP32 = REPO / "verification/f4-map/allmaps/map32.png"
VIEWPORT = (68, 92)


def main():
    icons = load_icons_all()
    print("FDICON icons:", len(icons))
    fr = np.asarray(Image.open(FRAME).convert("RGB")).astype(np.int16)
    m32 = np.asarray(Image.open(MAP32).convert("RGB"))
    print("map32 size:", m32.shape)
    vx, vy = VIEWPORT
    bg = m32[vy:vy + 200, vx:vx + 320].astype(np.int16)
    dist = np.sqrt(((fr - bg) ** 2).sum(axis=2))
    # Visible map region: top ~108 px (bottom dialogue box covers the rest).
    # The hero is on the red carpet around (124, 78); mask him out.
    mask = np.zeros((200, 320), dtype=bool)
    mask[0:108, :] = dist[0:108, :] > 30
    mask[78:110, 118:152] = False  # hero
    lab, n = ndimage.label(mask)
    print(f"clusters: {n}")
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(xs) < 20:
            continue
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        print(f"  cluster: x {x0}-{x1} y {y0}-{y1} px={len(xs)}")
        s, idx, x, y, wr = match_crop(fr, max(0, x0 - 2), max(0, y0 - 2), icons)
        print(f"    best icon {idx} at ({x},{y}) score {s}/{wr} written")


if __name__ == "__main__":
    main()
