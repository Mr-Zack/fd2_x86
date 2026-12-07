#!/usr/bin/env python3
"""T5: identify the 7 first-battle units precisely.

Reference: run2/native/step-138-native.png (cut-in, no HUD yet).
Background: FDFIELD map 00 rendered to RGB at the located viewport
(0,312) (t5_locate_battle.py: agreement 0.955).

Method (guard_probe.py pattern): diff the frame against the map render
at the viewport, threshold RGB distance > 30, connected components ->
sprite clusters. Template-match each cluster against all FDICON icons
(match_crop) for iconBase + exact top-left. Convert top-left to map
tile via the port sprite anchor (src/map.cpp):
  icon top-left = (4 + x*24 - ox, 4 + (y-1)*24 - oy + 18)
  => x = (sx - 4 + ox)/24, y = (sy + 2 + oy)/24, with (ox,oy)=(0,312).
"""
import sys
sys.path.insert(0, 'verification/opening-script')
sys.path.insert(0, 'verification/f4-map')
sys.path.insert(0, 'verification/f2-render')
import numpy as np
from PIL import Image
from scipy import ndimage
from guard_probe import load_icons_all, match_crop, pal0
from t4_locate_maps import map_index
from render_all import PAL

VX, VY = 0, 312

def main():
    mi = map_index(0)
    bg_idx = mi[VY:VY + 200, VX:VX + 320]
    bg = PAL[bg_idx].astype(np.int16)
    fr = np.asarray(Image.open(
        'verification/opening-script/run2/native/step-138-native.png'
    ).convert('RGB')).astype(np.int16)
    # The map viewport is 312x192 at screen (4,4); the frame's map
    # window is frame[4:196, 4:316]. Compare that window to the map
    # window; the 4px border is excluded.
    fwin = fr[4:196, 4:316]
    bgwin = bg[4:196, 4:316]
    dist = np.sqrt(((fwin - bgwin) ** 2).sum(axis=2))
    mask = dist > 30
    lab, n = ndimage.label(mask)
    print(f'clusters: {n}')
    clusters = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(xs) < 20:
            continue
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        # back to full-frame coords
        clusters.append((x0 + 4, y0 + 4, x1 + 4, y1 + 4, len(xs)))
        print(f'  cluster: x {x0+4}-{x1+4} y {y0+4}-{y1+4} px={len(xs)}')
    icons = load_icons_all()
    fr_u8 = fr.astype(np.uint8)
    for (x0, y0, x1, y1, npx) in sorted(clusters, key=lambda c: (c[1], c[0])):
        # match the 24x24 crop anchored at the cluster's top-left
        # (match_crop searches a small window around it)
        s, idx, ix, iy, wr = match_crop(fr_u8, max(0, x0 - 2),
                                        max(0, y0 - 2), icons)
        tx = (ix - 4 + VX) / 24.0
        ty = (iy + 2 + VY) / 24.0
        print(f'  unit bbox x{x0}-{x1} y{y0}-{y1}: icon {idx} '
              f'score {s}/{wr} top-left ({ix},{iy}) -> '
              f'tile ({tx:.2f},{ty:.2f})')

if __name__ == '__main__':
    main()
