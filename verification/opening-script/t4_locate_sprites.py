#!/usr/bin/env python3
"""T4: locate the dialogue-scene sprites (NPCs / party) for the
CONFIRMED viewports, by diffing the T3 composite backgrounds against
the real map render at the located viewport, then template-matching
each cluster against all FDICON icons (same method as guard_probe.py).

Confirmed viewports (from t4_locate_maps.py / t4-frame-viewports.json):
  forestB / forestC : map31 @ (92,980)
  e1s0              : map00 @ (92,284)
Outputs the sprite icon index + screen top-left + map position
(map = screen + viewport) for each cluster.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
import numpy as np
from PIL import Image
from scipy import ndimage
from guard_probe import load_icons_all, match_crop
from t4_locate_maps import map_index
from render_all import PAL

CASES = [
    ("forestB", 31, 92, 980),
    ("forestC", 31, 92, 980),
    ("e1s0", 0, 92, 284),
]

def main():
    icons = load_icons_all()
    print("FDICON icons:", len(icons))
    maps = {}
    for name, g, vx, vy in CASES:
        if g not in maps:
            maps[g] = map_index(g)
        comp = np.load(f"verification/opening-script/backgrounds/{name}.npy")
        fr = PAL[comp].astype(np.int16)
        mi = maps[g]
        bg = PAL[mi[vy:vy + 200, vx:vx + 320]].astype(np.int16)
        dist = np.sqrt(((fr - bg) ** 2).sum(axis=2))
        mask = dist > 30
        lab, n = ndimage.label(mask)
        print(f"\n{name} map{g:02d}@({vx},{vy}): {n} clusters")
        for i in range(1, n + 1):
            ys, xs = np.where(lab == i)
            if len(xs) < 20:
                continue
            x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
            # Only report clusters that look sprite-sized (roughly
            # 24x24, possibly partially overlapped).
            if (x1 - x0) > 40 or (y1 - y0) > 40:
                print(f"  cluster x{x0}-{x1} y{y0}-{y1} px={len(xs)} "
                      f"(too big, skipped)")
                continue
            s, idx, x, y, wr = match_crop(fr, max(0, x0 - 2),
                                          max(0, y0 - 2), icons)
            print(f"  cluster x{x0}-{x1} y{y0}-{y1} px={len(xs)}: "
                  f"icon {idx} at screen ({x},{y}) -> "
                  f"map ({x + vx},{y + vy}) score {s}/{wr}")

if __name__ == "__main__":
    main()
