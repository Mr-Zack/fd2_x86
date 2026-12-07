#!/usr/bin/env python3
"""T4: find the map viewport for individual ORIGINAL dialogue frames
(not the T3 composites, which may mix camera positions when the camera
moves between subs).

For each given original frame (from timeline.json), convert to palette
indices, mask to the visible region (outside the dialogue box), and
slide over the candidate map to find the best viewport + agreement.
Reports per-frame best viewport so camera movement between subs shows up.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
import json
import numpy as np
from PIL import Image
from t4_locate_maps import map_index
from composite_bg import rgb_to_index  # FDOTHER pal0 -> index

# (label, timeline step, run, candidate map)
CASES = [
    ("wild s2 b0", 33, "run1", 13),
    ("wild s3 b0", 40, "run1", 13),
    ("wild s5 b0", 44, "run1", 13),
    ("forestA s0 b0", 89, "run1", 31),
    ("forestA s1 b0", 95, "run1", 31),
    ("forestA s2 b0", 99, "run1", 31),
    ("forestB s4 b0", 103, "run1", 31),
    ("forestB s9 b0", 109, "run1", 31),
    ("e1s0 b0", 114, "run2", 0),
    ("e1s1 b0", 121, "run2", 0),
    ("e1s1 b1", 122, "run2", 0),
    ("e1s2 b0", 124, "run2", 0),
    ("e1s2 b11", 137, "run2", 0),
]

def frame_index(step, run):
    base = ("verification/opening-script/run2/native" if run == "run2"
            else "verification/opening-script/native")
    p = f"{base}/step-{step:03d}-native.png"
    rgb = np.asarray(Image.open(p).convert("RGB"))
    return rgb_to_index(rgb)

def best_viewport(mi, comp, box):
    """comp: 200x320 palette-index frame. box: 'top' or 'bottom'.
    Compares only the visible rows (top box -> rows 88-199;
    bottom box -> rows 0-99). Slides at 4px, then refines at 1px."""
    if box == "top":
        rows = slice(88, 200)
    else:
        rows = slice(0, 100)
    ref = comp[rows]
    rh, rw = ref.shape
    # stage A: 4px grid, subsampled
    cs = ref[::4, ::4]
    ch, cw = cs.shape
    best = []
    H, W = mi.shape
    # map subsampled
    ms = mi[::4, ::4]
    for y in range(0, H // 4 - ch + 1):
        for x in range(0, W // 4 - cw + 1):
            # the map window rows must align with ref rows: ref starts at
            # full-res row rows.start, so map y0 (full-res) = rows.start + 4*y
            win = ms[y:y + ch, x:x + cw]
            agree = float((win == cs).mean())
            best.append((agree, x * 4, rows.start + y * 4))
    best.sort(reverse=True)
    # stage B: 1px refine around top-3
    rb = (0.0, None, None)
    for a, x0, y0 in best[:3]:
        for y in range(max(0, y0 - 8), min(H - 200, y0 + 8) + 1):
            for x in range(max(0, x0 - 8), min(W - 320, x0 + 8) + 1):
                win = mi[y + rows.start:y + rows.start + rh, x:x + 320]
                if win.shape != ref.shape:
                    continue
                agree = float((win == ref).mean())
                if agree > rb[0]:
                    rb = (agree, x, y)
    return rb  # (agree, x, y) full-res viewport

def main():
    tl = json.load(open("verification/opening-script/timeline.json"))
    # box per step from timeline
    step_box = {}
    for p in tl:
        step_box[(p["step"], p["run"])] = p["box"]
    maps = {}
    for label, step, run, g in CASES:
        if g not in maps:
            maps[g] = map_index(g)
        comp = frame_index(step, run)
        box = step_box.get((step, run), "top")
        agree, x, y = best_viewport(maps[g], comp, box)
        print(f"{label:16s} step-{step:03d} {run} box={box:6s} "
              f"map{g:02d} @ ({x},{y}) agree={agree:.4f}", flush=True)

if __name__ == "__main__":
    main()
