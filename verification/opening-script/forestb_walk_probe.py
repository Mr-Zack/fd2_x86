#!/usr/bin/env python3
"""Full forestB walk probe: per page, find figure clusters by diffing
against the static map-31 render at viewport (92,980), then identify
each cluster's FDICON icon (vectorized match, +-4 px).

Reports each figure's (screen x, y, icon, score) per page, so the
walk path + facing cycle can be read off.

Usage: python3 forestb_walk_probe.py [step_start step_end]
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path
from scipy import ndimage

REPO = Path("/home/hatch/workspace/fd2_x86")
RUN2 = REPO / "verification/opening-script/run2/native"
MAP31 = REPO / "verification/f4-map/allmaps/map31.png"
VX, VY = 92, 980

def main():
    icons = load_icons_all()
    rgb = np.stack([ic[0] for ic in icons])
    msk = np.stack([ic[1] for ic in icons])
    wr = msk.sum(axis=(1, 2))
    m32 = np.asarray(Image.open(MAP31).convert("RGB"))
    bg = m32[VY:VY + 200, VX:VX + 320].astype(np.int16)
    lo = int(sys.argv[1]) if len(sys.argv) > 1 else 79
    hi = int(sys.argv[2]) if len(sys.argv) > 2 else 112
    for step in range(lo, hi + 1):
        p = RUN2 / f"step-{step:03d}-native.png"
        if not p.exists():
            print(f"{step:5d} (missing)", flush=True); continue
        fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
        dist = np.sqrt(((fr - bg) ** 2).sum(axis=2))
        # Visible strip: exclude the dialogue box. Top box covers
        # y<~60, bottom box covers y>~140; figures live y 40-130.
        # Use y 0-140 and mask out the box by its flat blue colour.
        mask = dist > 30
        # Remove the dialogue-box region: the box is a solid blue
        # rectangle; detect rows that are mostly box-blue.
        # Simpler: keep only y 0..140, and drop clusters that touch
        # the box edges (y<2 or y>138) or are wider than 40 px.
        mask[140:, :] = False
        lab, n = ndimage.label(mask)
        clusters = []
        for i in range(1, n + 1):
            ys, xs = np.where(lab == i)
            if len(xs) < 20:
                continue
            x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
            if x1 - x0 > 40 or y1 - y0 > 40:
                continue  # tree line / box edge, not a figure
            clusters.append((x0, y0, x1, y1))
        clusters.sort()
        out = []
        for (x0, y0, x1, y1) in clusters:
            # Match a 24x24 patch anchored at the cluster top-left,
            # searching +-4 px.
            best = (0, -1, 0, 0, 0)
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = x0 + dx, y0 + dy
                    if x < 0 or y < 0 or x + 24 > 320 or y + 24 > 200:
                        continue
                    patch = fr[y:y + 24, x:x + 24]
                    eq = (patch[None, :, :, :] == rgb) & msk[:, :, :, None]
                    s = eq.sum(axis=(1, 2, 3)) // 3
                    j = int(s.argmax())
                    if s[j] > best[0]:
                        best = (int(s[j]), j, x, y, int(wr[j]))
            s, idx, x, y, w = best
            out.append(f"({x},{y}) icon {idx} {s}/{w}")
        print(f"step-{step:03d}: " + " ; ".join(out), flush=True)

if __name__ == "__main__":
    main()
