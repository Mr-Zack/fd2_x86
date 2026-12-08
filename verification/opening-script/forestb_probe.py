#!/usr/bin/env python3
"""Probe forestB (e32 s4-s9) figure icons per page.

For each run2 forestB page (step-079..112), template-match the 4 figures
at their nominal screen positions against all 1680 FDICON icons.
Reports the best icon + score + position per figure per page, so the
icon cycle (animation/facing) can be read off directly.

Usage: python3 forestb_probe.py [step_start step_end]
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all, match_crop
import numpy as np
from PIL import Image
from pathlib import Path

RUN2 = Path("run2/native")
# Nominal figure screen positions (native 320x200), from the audit:
# port sprites at map (120,168,192,216)x1050, viewport (92,980)
# -> screen (28,76,100,124)x70.
FIGS = [(28, 70), (76, 70), (100, 70), (124, 70)]
NAMES = ["fig1 red-girl", "fig2 whitehelm", "fig3 hero", "fig4"]

def main():
    icons = load_icons_all()
    lo = int(sys.argv[1]) if len(sys.argv) > 1 else 79
    hi = int(sys.argv[2]) if len(sys.argv) > 2 else 112
    print(f"{'step':>5} {'scene':>8} | " +
          " | ".join(f"{n:>22}" for n in NAMES))
    for step in range(lo, hi + 1):
        p = RUN2 / f"step-{step:03d}-native.png"
        if not p.exists():
            print(f"{step:5d} (missing)"); continue
        fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
        row = []
        for (cx, cy) in FIGS:
            s, idx, x, y, wr = match_crop(fr, cx, cy, icons)
            row.append(f"icon {idx:4d} {s:3d}/{wr:<3d} @({x},{y})")
        print(f"{step:5d} {'':>8} | " + " | ".join(row))

if __name__ == "__main__":
    main()
