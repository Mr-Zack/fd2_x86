#!/usr/bin/env python3
"""T5: refine the friend + white-blue unit matches.

The friend probe gave icon 55 at 208/459 (weak) and the white-blue
probe gave icon 78 at 65/474 (bad). Try a grid of probe points around
each T1 position and report the best-scoring icon + top-left per unit.
Reference: step-138 (no HUD).
"""
import sys
sys.path.insert(0, 'verification/opening-script')
sys.path.insert(0, 'verification/f4-map')
sys.path.insert(0, 'verification/f2-render')
import numpy as np
from PIL import Image
from guard_probe import load_icons_all, match_crop

VX, VY = 0, 312

def best_in_grid(fr, icons, cx0, cy0, step=4, span=16):
    best = (0, -1, 0, 0, 0)
    for dy in range(-span, span + 1, step):
        for dx in range(-span, span + 1, step):
            s, idx, ix, iy, wr = match_crop(fr, cx0 + dx, cy0 + dy, icons)
            if s > best[0]:
                best = (s, idx, ix, iy, wr)
    return best

def main():
    icons = load_icons_all()
    fr = np.asarray(Image.open(
        'verification/opening-script/run2/native/step-138-native.png'
    ).convert('RGB'))
    for name, (cx, cy) in [('friend', (207, 72)),
                           ('whiteblue', (297, 96))]:
        s, idx, ix, iy, wr = best_in_grid(fr, icons, cx, cy)
        tx = (ix - 4 + VX) / 24.0
        ty = (iy + 2 + VY) / 24.0
        print(f'{name:10s} best: icon {idx} score {s}/{wr} '
              f'top-left ({ix},{iy}) -> tile ({tx:.2f},{ty:.2f})')
        # also report the runner-up by re-running excluding that icon
        # (cheap: just note the top score's fraction)
        print(f'           score fraction {s/max(wr,1):.3f}')

if __name__ == '__main__':
    main()
