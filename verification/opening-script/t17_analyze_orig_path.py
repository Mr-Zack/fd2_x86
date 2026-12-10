#!/usr/bin/env python3
"""Analyse t17-orig-path burst frames by tracking the hero sprite.

The blob phase cycle swamps whole-tile diffs, so track the hero by
its skin tones ([231,166,130] / [251,195,158], tolerance 12), which
are absent from the grass terrain. Report the skin centroid per
frame; the first mid-walk frame already shows the first step.
Destination is (8,15) (this run):
  South (port Dijkstra):  centroid y rises ~6px, x unchanged.
  East (DFS-first-wins):  centroid x rises ~6px, y unchanged.
Pre-walk the hero's skin centroid is ~(183, 35) (tile (7,14)) in the
tight region. The tight region x150..235, y20..70 covers the hero
start (7,14) and both first-step tiles (7,15) south / (8,14) east,
and excludes the friend (8,16) at y76.
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-orig-path"

SKIN = np.array([[231, 166, 130], [251, 195, 158]])
# tight hero region: px x 150..235, y 20..70
RX0, RX1, RY0, RY1 = 150, 235, 20, 70


def skin_centroid(fr):
    reg = fr[RY0:RY1, RX0:RX1]
    m = np.zeros(reg.shape[:2], dtype=bool)
    for c in SKIN:
        m |= np.all(np.abs(reg - c) <= 12, axis=2)
    ys, xs = np.where(m)
    if len(xs) == 0:
        return None, 0
    return (float(xs.mean()) + RX0, float(ys.mean()) + RY0), len(xs)


def main():
    recs = json.loads((OUT / "path-frames.json").read_text())
    print("frame  t(s)   skin_x  skin_y  n")
    base = None
    for r in recs:
        f = np.asarray(Image.open(
            OUT / f"path-burst-{r['i']:03d}.png").convert("RGB")).astype(int)
        c, n = skin_centroid(f)
        if c is None:
            print(f"{r['i']:5d} {r['t']:6.3f}   no skin pixels")
            continue
        if base is None:
            base = c
        print(f"{r['i']:5d} {r['t']:6.3f}  {c[0]:6.1f} {c[1]:6.1f}  {n}"
              f"   dx={c[0]-base[0]:+6.1f} dy={c[1]-base[1]:+6.1f}")
    if base is not None:
        print("pre-walk skin centroid: (%.1f, %.1f)" % base)


if __name__ == "__main__":
    main()
