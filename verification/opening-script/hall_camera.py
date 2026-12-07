#!/usr/bin/env python3
"""P1/P3 verification for T1 audit rework: hall camera per dialogue page + saved
exact-match computation for the map-32 hall claim.

Method (matches the audit's reproduction method):
- Dialogue page: the dialogue box covers one half of the 320x200 frame; the other
  half is pure map. Slide that visible half over allmaps/map32.png and report the
  best exact-match offset. Pixels are encoded as one uint32 code (R<<16|G<<8|B)
  so exact-match is a single-channel comparison; the y-slide is vectorised with
  sliding_window_view (all 1px offsets, no stride approximation).
  - bottom-box page -> visible TOP half (rows 0..99); measured offset IS the viewport.
  - top-box page    -> visible BOTTOM half (rows 100..199); viewport = measured - 100.
- Walk frame (no box): full-frame match with the hero sprite masked out
  (24x36 box at the template-matched hero position); guards are NOT masked
  (they cost a few % and are the same in every frame, so the peak stays sharp).
  Coarse pass (24px y-stride) then fine pass (+-24px, 4px steps) around the best.
- P3: the same full-frame computation at the fixed offset (68,812) is the saved
  record for the "hall ~90%" claim; the mask (hero box) is printed with it.

Frames are run2 natives (run2 is the only complete run); walk frames are run1
natives (run1/run2 are deterministic replays of the same sequence).
Usage: python3 hall_camera.py  -> prints a table + writes hall_camera.json
"""
import json
import sys

import numpy as np
from PIL import Image
from numpy.lib.stride_tricks import sliding_window_view

BASE = '/home/hatch/workspace/fd2_x86/verification/opening-script'
MAP32 = np.array(Image.open(
    '/home/hatch/workspace/fd2_x86/verification/f4-map/allmaps/map32.png'
).convert('RGB'))


def code(a):
    a = a.astype(np.uint32)
    return (a[:, :, 0] << 16) | (a[:, :, 1] << 8) | a[:, :, 2]


MAP32C = code(MAP32)


def load(p):
    return np.array(Image.open(p).convert('RGB'))


def half_match(frame, box):
    """Vectorised y-slide of the visible half over map32.
    Returns (vx, vy, exact, measured_y)."""
    if box == 'bottom':
        crop = code(frame[0:100, :, :])
        yoff = 0
    else:
        crop = code(frame[100:200, :, :])
        yoff = 100
    best = None
    for ox in range(60, 77, 4):
        col = MAP32C[:, ox:ox + 320]              # (1224, 320)
        wins = sliding_window_view(col, 100, axis=0).transpose(0, 2, 1)  # (1125,100,320)
        scores = (wins == crop[None, :, :]).mean(axis=(1, 2))
        oy = int(scores.argmax())
        if best is None or float(scores[oy]) > best[2]:
            best = (ox, oy, float(scores[oy]))
    vx, my, ex = best
    return vx, my - yoff, ex, my


def full_match(frame, mask):
    """Coarse (24px) + fine (4px) slide of the whole frame over map32."""
    fc = code(frame)
    best = None
    for ox in (60, 64, 68, 72, 76):
        for oy in range(0, 1025, 24):
            win = MAP32C[oy:oy + 200, ox:ox + 320]
            if win.shape != (200, 320):
                continue
            eq = (win == fc) & mask
            ex = float(eq.sum() / mask.sum())
            if best is None or ex > best[2]:
                best = (ox, oy, ex)
    bx, by, _ = best
    for ox in range(max(0, bx - 24), bx + 25, 4):
        for oy in range(max(0, by - 24), by + 25, 4):
            win = MAP32C[oy:oy + 200, ox:ox + 320]
            if win.shape != (200, 320):
                continue
            eq = (win == fc) & mask
            ex = float(eq.sum() / mask.sum())
            if ex > best[2]:
                best = (ox, oy, ex)
    return best


def hero_pos(frame):
    """Template-match hero icons 6/7/8 (24x24, from d2_walk)."""
    sys.path.insert(0, BASE)
    from d2_walk import load_icons, best_match
    icons = load_icons(list(range(0, 12)))
    m, idx, x, y, wr = best_match(frame, icons)
    return idx, x, y, m, wr


def hero_mask(frame):
    idx, x, y, m, wr = hero_pos(frame)
    mask = np.ones((200, 320), dtype=bool)
    mask[y:y + 36, x:x + 24] = False
    return mask, (idx, x, y, m, wr)


def main():
    out = {'dialogue_pages': [], 'walk_frames': [], 'p3_fixed': []}
    # --- P1: s0 b0..b5, run2 steps 1..7 (b3 has 2 pages: steps 4,5) ---
    pages = [(1, 's0b0', 'bottom'), (2, 's0b1', 'top'), (3, 's0b2', 'bottom'),
             (4, 's0b3p1', 'top'), (5, 's0b3p2', 'top'), (6, 's0b4', 'top'),
             (7, 's0b5', 'bottom')]
    print('== P1: hall dialogue pages (run2) ==')
    for step, label, box in pages:
        fr = load(f'{BASE}/run2/native/step-{step:03d}-native.png')
        vx, vy, ex, my = half_match(fr, box)
        idx, hx, hy, m, wr = hero_pos(fr)
        hero_map = [hx + vx, hy + vy] if m > 400 else None
        print('run2 step-%03d %s box=%s viewport=(%d,%d) exact=%.3f '
              'hero screen=(%d,%d) icon=%d %d/%d hero map=%s'
              % (step, label, box, vx, vy, ex, hx, hy, idx, m, wr, hero_map))
        out['dialogue_pages'].append({'step': step, 'label': label, 'box': box,
                                      'viewport': [vx, vy], 'exact': round(ex, 4),
                                      'hero_screen': [hx, hy], 'hero_icon': idx,
                                      'hero_match': [m, wr], 'hero_map': hero_map})
    # control: staircase dialogue step-009 (top box, expect viewport (68,92))
    fr = load(f'{BASE}/run2/native/step-009-native.png')
    vx, vy, ex, my = half_match(fr, 'top')
    print('control run2 step-009 s1b0 box=top viewport=(%d,%d) exact=%.3f (expect 68,92)'
          % (vx, vy, ex))
    out['dialogue_pages'].append({'step': 9, 'label': 's1b0', 'box': 'top',
                                  'viewport': [vx, vy], 'exact': round(ex, 4)})
    # --- P1: entry pan, run1 walk frames ---
    print('== P1: entry walk (run1) ==')
    for w in ['walk-01', 'walk-05', 'walk-10', 'walk-13']:
        fr = load(f'{BASE}/native/{w}-native.png')
        mask, (idx, hx, hy, m, wr) = hero_mask(fr)
        vx, vy, ex = full_match(fr, mask)
        print('run1 %s viewport=(%d,%d) exact=%.3f hero screen=(%d,%d) icon=%d '
              'hero map=(%d,%d)' % (w, vx, vy, ex, hx, hy, idx, hx + vx, hy + vy))
        out['walk_frames'].append({'frame': w, 'viewport': [vx, vy],
                                   'exact': round(ex, 4), 'hero_screen': [hx, hy],
                                   'hero_icon': idx,
                                   'hero_map': [hx + vx, hy + vy]})
    # --- P3: fixed-offset exact-match at (68,812), hero masked ---
    print('== P3: fixed offset (68,812), hero masked ==')
    for p in [f'{BASE}/native/walk-01-native.png',
              f'{BASE}/d2/d2-000-native.png', f'{BASE}/d2/d2-005-native.png',
              f'{BASE}/d2/d2-011-native.png', f'{BASE}/d2/d2-012-native.png']:
        fr = load(p)
        mask, (idx, hx, hy, m, wr) = hero_mask(fr)
        win = MAP32C[812:1012, 68:388]
        eq = (win == code(fr)) & mask
        ex = float(eq.sum() / mask.sum())
        print('%s exact=%.3f (hero %d at (%d,%d), masked %d px of %d)'
              % (p.split('/')[-1], ex, idx, hx, hy, int((~mask).sum()),
                 int(mask.sum())))
        out['p3_fixed'].append({'frame': p.split('/')[-1], 'offset': [68, 812],
                                'exact': round(ex, 4), 'hero': [idx, hx, hy]})
    # staircase controls at fixed offsets. step-008 has no box (full frame);
    # step-009 is a top-box page, so only its visible bottom half counts.
    p, off = f'{BASE}/run2/native/step-008-native.png', (68, 356)
    fr = load(p)
    mask, (idx, hx, hy, m, wr) = hero_mask(fr)
    win = MAP32C[off[1]:off[1] + 200, off[0]:off[0] + 320]
    eq = (win == code(fr)) & mask
    ex = float(eq.sum() / mask.sum())
    print('%s at %s exact=%.3f' % (p.split('/')[-1], off, ex))
    out['p3_fixed'].append({'frame': p.split('/')[-1], 'offset': list(off),
                            'exact': round(ex, 4)})
    p, off = f'{BASE}/run2/native/step-009-native.png', (68, 92)
    fr = load(p)
    win = MAP32C[off[1] + 100:off[1] + 200, off[0]:off[0] + 320]
    eq = (win == code(fr[100:200, :, :]))
    ex = float(eq.mean())
    print('%s visible bottom half at %s exact=%.3f'
          % (p.split('/')[-1], off, ex))
    out['p3_fixed'].append({'frame': p.split('/')[-1], 'offset': list(off),
                            'exact': round(ex, 4), 'visible_half': 'bottom'})
    json.dump(out, open(f'{BASE}/hall_camera.json', 'w'), indent=1)
    print('wrote hall_camera.json')


if __name__ == '__main__':
    main()
