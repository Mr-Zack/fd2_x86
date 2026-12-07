#!/usr/bin/env python3
"""T4 (revised): find the map viewport for individual ORIGINAL dialogue
frames, one per sub, using the frame's VISIBLE row band only.

Fixes the alignment bug in t4_locate_frames.py (it subsampled the map
from row 0 while the reference band starts at row 88/0, misaligning
rows). Here the search works on the visible band directly at full
resolution: for a top-box frame the band is rows 88-199, for a
bottom-box frame rows 0-99. The map window compared is
mi[y+band_start : y+band_start+band_h, x:x+320], i.e. the viewport
(x, y) is the top-left of the full 320x200 scene. Stage A slides at
4 px, stage B refines at 1 px around the top-3.

Frames are located via timeline.json (step + run -> file), so missing
step files are reported instead of crashing.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
import json
import numpy as np
from PIL import Image
from pathlib import Path
from t4_locate_maps import map_index
from composite_bg import rgb_to_index

# (label, FDTXT entry, sub, candidate map)
CASES = [
    ("wild s2", 33, 2, 13),
    ("wild s3", 33, 3, 13),
    ("wild s4", 33, 4, 13),
    ("wild s5", 33, 5, 13),
    ("forestA s0", 32, 0, 31),
    ("forestA s1", 32, 1, 31),
    ("forestA s2", 32, 2, 31),
    ("forestC s3", 32, 3, 31),
    ("forestB s4", 32, 4, 31),
    ("forestB s9", 32, 9, 31),
    ("e1s0", 1, 0, 0),
    ("e1s1", 1, 1, 0),
    ("e1s2", 1, 2, 0),
]

def first_page_frame(entry, sub):
    """Return (index_image, box) for the first timeline page of a sub."""
    tl = json.load(open("verification/opening-script/timeline.json"))
    pages = [p for p in tl if p["block"][0] == entry and p["block"][1] == sub]
    if not pages:
        return None, None
    p = pages[0]
    base = ("verification/opening-script/run2/native" if p["run"] == "run2"
            else "verification/opening-script/native")
    fp = Path(f"{base}/step-{p['step']:03d}-native.png")
    if not fp.exists():
        return None, None
    rgb = np.asarray(Image.open(fp).convert("RGB"))
    return rgb_to_index(rgb), p["box"]

def best_viewport(mi, comp, box):
    """Return (agree, x, y) for the viewport whose visible band best
    matches comp's visible band."""
    if box == "top":
        start, band = 88, comp[88:200]
    else:
        start, band = 0, comp[0:100]
    bh, bw = band.shape  # (112 or 100, 320)
    H, W = mi.shape
    # Stage A: 4px grid.
    best = []
    for y in range(0, H - 200 + 1, 4):
        for x in range(0, W - 320 + 1, 4):
            win = mi[y + start:y + start + bh, x:x + 320]
            if win.shape != band.shape:
                continue
            agree = float((win == band).mean())
            best.append((agree, x, y))
    best.sort(reverse=True)
    # Stage B: 1px refine around top-3.
    rb = (0.0, None, None)
    for a, x0, y0 in best[:3]:
        for y in range(max(0, y0 - 6), min(H - 200, y0 + 6) + 1):
            for x in range(max(0, x0 - 6), min(W - 320, x0 + 6) + 1):
                win = mi[y + start:y + start + bh, x:x + 320]
                if win.shape != band.shape:
                    continue
                agree = float((win == band).mean())
                if agree > rb[0]:
                    rb = (agree, x, y)
    return rb, best[:3]

def main():
    maps = {}
    out = {}
    for label, entry, sub, g in CASES:
        if g not in maps:
            maps[g] = map_index(g)
        comp, box = first_page_frame(entry, sub)
        if comp is None:
            print(f"{label:12s} NO FRAME", flush=True)
            continue
        (agree, x, y), top3 = best_viewport(maps[g], comp, box)
        out[label] = {"agree": agree, "map": g, "x": x, "y": y, "box": box}
        print(f"{label:12s} box={box:6s} map{g:02d} @ ({x},{y}) "
              f"agree={agree:.4f}  (stageA top3: " +
              "; ".join(f"({xx},{yy})={aa:.3f}" for aa, xx, yy in top3) +
              ")", flush=True)
    json.dump(out, open("verification/opening-script/t4-frame-viewports.json",
                        "w"), indent=2)
    print("wrote verification/opening-script/t4-frame-viewports.json")

if __name__ == "__main__":
    main()
