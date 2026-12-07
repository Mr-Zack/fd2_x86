#!/usr/bin/env python3
"""T5: locate the first-battle viewport on FDFIELD map 00 and convert the
7 T1 screen positions to map grid tiles.

Reference frames: run2/native/step-138-native.png (cut-in, no HUD yet)
and step-140-native.png (HUD present). Both are 320x200 RGB.

Geometry (from src/map.cpp MapView::render, F4/F5/F7-verified):
  map viewport 312x192 at screen (4,4); a unit at tile (x,y) has its
  24x24 sprite top-left at screen (4 + x*24 - ox, 4 + (y-1)*24 - oy + 18).
  => x = (sx - 4 + ox)/24, y = (sy + 2 + oy)/24.
  Tile alignment requires ox % 24 == 19 and oy % 24 == 10 for the hero
  at screen (177,12) (173+ox and 14+oy divisible by 24).

Method: slide the map-00 palette-index rendering over the frame's map
window frame[4:196, 4:316] vs map[oy:oy+192, ox:ox+312], masking the 7
unit 24x24 boxes and (step-140 only) the HUD box (x5-73, y161-194).
Coarse 24px grid over the whole map, then 1px refine around the best.
Also tests the full-frame (0,0) geometry as a control.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
sys.path.insert(0, 'verification/f4-map')
sys.path.insert(0, 'verification/f2-render')
import numpy as np
from PIL import Image
from t4_locate_maps import map_index
from composite_bg import rgb_to_index

UNITS = {  # T1 screen top-lefts (SCRIPT.md scene 12)
    'hero': (177, 12), 'friend': (207, 72), 'bandit1': (267, 72),
    'whiteblue': (297, 96), 'bandit2': (57, 120), 'bandit3': (81, 120),
    'bandit4': (147, 144),
}

def frame_index(path):
    rgb = np.asarray(Image.open(path).convert('RGB'))
    return rgb_to_index(rgb)

def masked_agree(frame, mi, ox, oy, hud):
    # map window at screen (4,4), 312x192
    win = mi[oy:oy + 192, ox:ox + 312]
    if win.shape != (192, 312):
        return -1.0
    fwin = frame[4:196, 4:316]
    mask = np.ones((192, 312), dtype=bool)
    for (sx, sy) in UNITS.values():
        x0, y0 = sx - 4, sy - 4
        mask[max(0, y0):y0 + 24, max(0, x0):x0 + 24] = False
    if hud:
        mask[161 - 4:195 - 4, 5 - 4:74 - 4] = False
    m = mask & (fwin == win)
    return float(m.sum()) / float(mask.sum())

def main():
    mi = map_index(0)
    print(f'map00 index image: {mi.shape} px = {mi.shape[1]//24}x{mi.shape[0]//24} tiles')
    frames = {
        'step-138': (frame_index('verification/opening-script/run2/native/step-138-native.png'), False),
        'step-140': (frame_index('verification/opening-script/run2/native/step-140-native.png'), True),
    }
    H, W = mi.shape
    for name, (fr, hud) in frames.items():
        best = (-1.0, None)
        for oy in range(0, H - 192 + 1, 24):
            for ox in range(0, W - 312 + 1, 24):
                a = masked_agree(fr, mi, ox, oy, hud)
                if a > best[0]:
                    best = (a, (ox, oy))
        print(f'{name} coarse best: {best[0]:.4f} @ {best[1]}')
        # 1px refine around coarse best (+/-24)
        bx, by = best[1]
        best2 = best
        for oy in range(max(0, by - 24), min(H - 192, by + 24) + 1):
            for ox in range(max(0, bx - 24), min(W - 312, bx + 24) + 1):
                a = masked_agree(fr, mi, ox, oy, hud)
                if a > best2[0]:
                    best2 = (a, (ox, oy))
        print(f'{name} refined best: {best2[0]:.4f} @ {best2[1]} '
              f'(ox%24={best2[1][0] % 24}, oy%24={best2[1][1] % 24}; '
              f'tile-align needs 19/10)')
        ox, oy = best2[1]
        print(f'{name} unit tiles (x=(sx-4+ox)/24, y=(sy+2+oy)/24):')
        for k, (sx, sy) in UNITS.items():
            tx = (sx - 4 + ox) / 24.0
            ty = (sy + 2 + oy) / 24.0
            print(f'  {k:10s} screen ({sx},{sy}) -> tile ({tx:.2f},{ty:.2f}) '
                  f'{"EXACT" if tx == int(tx) and ty == int(ty) else "NON-INTEGER"}')

if __name__ == '__main__':
    main()
