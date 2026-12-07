#!/usr/bin/env python3
"""T4 (follow-up): dense search for the low-agreement composites
(wild, forestA, e1s1, e1s2) over ALL 33 maps.

Stage A: 4px grid, subsampled pixels (1/16), all maps. Reports top-5.
Stage B: 1px refinement around the top-3 stage-A hits, full-res.
This is a finer repeat of t4_locate_maps.py stage 1 (which used a 24px
grid) to rule out a missed viewport.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
import numpy as np
from t4_locate_maps import map_index
import json

TARGETS = ["wild", "forestA", "e1s1", "e1s2"]

def main():
    comps = {n: np.load(f"verification/opening-script/backgrounds/{n}.npy")
             for n in TARGETS}
    print("rendering 33 maps ...", flush=True)
    maps = {g: map_index(g) for g in range(33)}
    results = {}
    for name, comp in comps.items():
        cs = comp[::4, ::4]
        ch, cw = cs.shape
        best = []
        for g, mi in maps.items():
            ms = mi[::4, ::4]
            hs, ws = ms.shape
            for y in range(0, hs - ch + 1, 1):  # 1 subsampled px = 4 full px
                for x in range(0, ws - cw + 1, 1):
                    win = ms[y:y + ch, x:x + cw]
                    agree = float((win == cs).mean())
                    best.append((agree, g, x * 4, y * 4))
        best.sort(reverse=True)
        print(f"{name} stage-A top5: " + "; ".join(
            f"map{g:02d}@({x},{y})={a:.3f}" for a, g, x, y in best[:5]),
            flush=True)
        # Stage B: 1px refine around top-3
        cands = {}
        for a, g, x, y in best[:3]:
            cands.setdefault(g, []).append((x, y))
        rb = (0.0, None, None, None)
        for g, pts in cands.items():
            mi = maps[g]
            H, W = mi.shape
            for (x0, y0) in pts:
                for y in range(max(0, y0 - 8), min(H - 200, y0 + 8) + 1):
                    for x in range(max(0, x0 - 8), min(W - 320, x0 + 8) + 1):
                        win = mi[y:y + 200, x:x + 320]
                        agree = float((win == comp).mean())
                        if agree > rb[0]:
                            rb = (agree, g, x, y)
        results[name] = {"agree": rb[0], "map": rb[1], "x": rb[2], "y": rb[3]}
        print(f"{name} stage-B best: map{rb[1]:02d} @ ({rb[2]},{rb[3]}) "
              f"agree={rb[0]:.4f}", flush=True)
    print("\n=== SUMMARY ===")
    for name in TARGETS:
        r = results[name]
        print(f"{name:8s} map{r['map']:02d} viewport=({r['x']},{r['y']}) "
              f"agreement={r['agree']:.4f}")
    json.dump(results,
              open("verification/opening-script/t4-map-locate2.json", "w"),
              indent=2)

if __name__ == "__main__":
    main()
