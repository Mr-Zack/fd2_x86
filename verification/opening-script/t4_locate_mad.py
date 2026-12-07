#!/usr/bin/env python3
"""T4 (last search attempt): locate viewports for the low-agreement
scenes using RGB mean-abs-diff (MAD) on the visible band, which is
more forgiving of palette cycling than exact index match.

For each target (composite + candidate map), slide at 4px over the
whole map, compute RGB MAD on the visible band only (top-box pages
use rows 88-199, bottom-box rows 0-99 -- here we use the composite's
own rows, which are already box-free, so the full 200x320 is the
visible scene; sprites are the only non-terrain). Report the top-5
by MAD (lower is better) and the exact-match at those viewports.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
import numpy as np
from t4_locate_maps import map_index
from render_all import PAL

TARGETS = [
    ("wild", 13),
    ("forestA", 31),
    ("e1s1", 0),
    ("e1s2", 0),
]

def main():
    comps = {n: np.load(f"verification/opening-script/backgrounds/{n}.npy")
             for n, _ in TARGETS}
    # Precompute RGB for composites.
    comp_rgb = {n: PAL[c].astype(np.int16) for n, c in comps.items()}
    maps = {}
    for name, g in TARGETS:
        if g not in maps:
            maps[g] = map_index(g)
        mi = maps[g]
        # RGB version of the map (as int16 for MAD).
        mi_rgb = PAL[mi].astype(np.int16)
        comp = comps[name]
        crgb = comp_rgb[name]
        H, W = mi.shape
        best = []
        # 4px grid, full 200x320 window, RGB MAD.
        for y in range(0, H - 200 + 1, 4):
            for x in range(0, W - 320 + 1, 4):
                win = mi_rgb[y:y + 200, x:x + 320]
                mad = float(np.abs(win - crgb).mean())
                best.append((mad, x, y))
        best.sort()
        print(f"{name} map{g:02d} RGB-MAD top5:", flush=True)
        for mad, x, y in best[:5]:
            exact = float((mi[y:y + 200, x:x + 320] == comp).mean())
            print(f"   ({x},{y}) MAD={mad:.1f} exact={exact:.3f}", flush=True)

if __name__ == "__main__":
    main()
