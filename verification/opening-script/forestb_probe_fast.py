#!/usr/bin/env python3
"""Fast probe for forestB (e32 s4-s9) figure icons per page.

Vectorized: all 1680 FDICON icons stacked into one array; for each
figure patch, match all icons at once (numpy broadcasting). Searches
+-4 px around each nominal figure position.

For each run2 forestB page (step-079..112), reports the best icon +
score + position per figure, so the icon cycle can be read off.

Usage: python3 forestb_probe_fast.py [step_start step_end]
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path

RUN2 = Path("run2/native")
FIGS = [(28, 70), (76, 70), (100, 70), (124, 70)]
NAMES = ["fig1 red-girl", "fig2 whitehelm", "fig3 hero", "fig4"]

def main():
    icons = load_icons_all()
    # Stack: (1680, 24, 24, 3) rgb, (1680, 24, 24) mask
    rgb = np.stack([ic[0] for ic in icons])          # int16
    msk = np.stack([ic[1] for ic in icons])          # bool
    wr = msk.sum(axis=(1, 2))                         # written px per icon
    lo = int(sys.argv[1]) if len(sys.argv) > 1 else 79
    hi = int(sys.argv[2]) if len(sys.argv) > 2 else 112
    print(f"{'step':>5} | " + " | ".join(f"{n:>24}" for n in NAMES),
          flush=True)
    for step in range(lo, hi + 1):
        p = RUN2 / f"step-{step:03d}-native.png"
        if not p.exists():
            print(f"{step:5d} (missing)", flush=True); continue
        fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
        row = []
        for (cx, cy) in FIGS:
            best = (0, -1, 0, 0, 0)
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if x < 0 or y < 0 or x + 24 > 320 or y + 24 > 200:
                        continue
                    patch = fr[y:y + 24, x:x + 24]           # (24,24,3)
                    # score[i] = written px where patch == icon rgb
                    eq = (patch[None, :, :, :] == rgb) & msk[:, :, :, None]
                    s = eq.sum(axis=(1, 2, 3)) // 3
                    i = int(s.argmax())
                    if s[i] > best[0]:
                        best = (int(s[i]), i, x, y, int(wr[i]))
            s, idx, x, y, w = best
            row.append(f"icon {idx:4d} {s:3d}/{w:<3d} @({x},{y})")
        print(f"{step:5d} | " + " | ".join(row), flush=True)

if __name__ == "__main__":
    main()
