#!/usr/bin/env python3
"""T5: template-match the 7 first-battle units at their T1 positions
(plus a few nearby probes for the hero, whose T1 point is the blue
cursor box above the sprite, not the sprite itself).

Uses guard_probe.match_crop (FDICON, +/-8 px search, exact-RGB score
on written pixels). Reference: step-138 (no HUD). Cross-checks the two
confirmed bandits (icon 1153 at (52,118) and (124,142), 461/461).
"""
import sys
sys.path.insert(0, 'verification/opening-script')
sys.path.insert(0, 'verification/f4-map')
sys.path.insert(0, 'verification/f2-render')
import numpy as np
from PIL import Image
from guard_probe import load_icons_all, match_crop

VX, VY = 0, 312
PROBES = [
    ('hero', (177, 12)),
    ('hero-sprite', (172, 18)),
    ('friend', (207, 72)),
    ('bandit1-redhair', (267, 72)),
    ('bandit1-redhair2', (247, 45)),
    ('whiteblue', (297, 96)),
    ('bandit2', (57, 120)),
    ('bandit3', (81, 120)),
    ('bandit4', (147, 144)),
    ('bandit4-exact', (124, 142)),
]

def main():
    icons = load_icons_all()
    fr = np.asarray(Image.open(
        'verification/opening-script/run2/native/step-138-native.png'
    ).convert('RGB'))
    for name, (cx, cy) in PROBES:
        s, idx, ix, iy, wr = match_crop(fr, cx, cy, icons)
        tx = (ix - 4 + VX) / 24.0
        ty = (iy + 2 + VY) / 24.0
        print(f'{name:18s} probe ({cx},{cy}): icon {idx} '
              f'score {s}/{wr} top-left ({ix},{iy}) -> '
              f'tile ({tx:.2f},{ty:.2f})')

if __name__ == '__main__':
    main()
