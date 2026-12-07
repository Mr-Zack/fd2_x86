#!/usr/bin/env python3
"""Measure the T2 START opening walk from dumped walk frames.

Reads FD2X86_WALK_DUMP_DIR/step-NNN.ppm and template-matches the hero
(FDICON icons 6/7/8) at the fixed screen x (124) to report the best
icon, its top y, and the pixel difference.

T2 walk model (verification/opening-script/SCRIPT.md, hall_camera.py):
hero map x 192, camera x 68, so screen x = 124. Hero map y walks
1010 -> 498 at 4 px/tick (128 ticks); camera y = min(812, heroMapY-22);
screen y = heroMapY - cameraY. So the expected screen y for walk
frame f (tick f, 0..128) is:
  f=0..25:  198 - 4*f        (camera fixed at 812, hero climbs screen)
  f=26..44: 198 - 4*f        (same formula; reaches 22 at f=44)
  f=45..128: 22              (camera tracks the hero)
i.e. y = max(22, 198 - 4*f). Expected icon is 6 + (f % 3).
Frames after f=128 are the idle wait (hero at (124,22), icon from
the shared animator [7,6,7,8], i.e. one of 6/7/8); their count is
timing-dependent, so they are only checked for position + icon set.

Also checks the upper hall guards in the last walk frame and the idle
frames: FDICON base 817 ([817,816,817,818]) at screen (52,22) and
(220,22) once the camera reaches 476.

Run from the repo root: python3 verification/start-flow/measure_walk.py [dir]
Exits 0 only if every walk frame matches the expected icon and y
exactly (0 differing pixels on the icon's written mask) and the guards
match in the top/idle frames.
"""
import glob
import os
import struct
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'verification', 'f4-map'))
sys.path.insert(0, os.path.join(ROOT, 'verification', 'f2-render'))
from shap import decode_tokens
from f2_decode import dat_entries


def dac(v):
    return (v << 2) | (v >> 4)


def map_palette():
    b, e = dat_entries(os.path.join(ROOT, 'data', 'FDOTHER.DAT'))
    o, l = e[0]
    assert l == 768, l
    d = b[o:o + 768]
    return [(dac(d[i * 3]), dac(d[i * 3 + 1]), dac(d[i * 3 + 2]))
            for i in range(256)]


def fdicon_entry(idx):
    d = open(os.path.join(ROOT, 'data', 'FDICON.B24'), 'rb').read()
    w, h, cnt = struct.unpack_from('<HHH', d, 0)
    assert (w, h) == (24, 24), (w, h)
    offs = list(struct.unpack_from('<%dI' % (cnt + 1), d, 6))
    assert offs[0] == 6 + 4 * (cnt + 1)
    end = offs[idx + 1] if idx + 1 <= cnt else len(d)
    return decode_tokens(d[offs[idx]:end], w, h)


def read_ppm(path):
    im = np.asarray(Image.open(path).convert('RGB')).astype(int)
    assert im.shape == (200, 320, 3), (path, im.shape)
    return im


def best_icon_at(frame, icons, x, y_lo, y_hi):
    """Best (diff, icon, y) for icons at screen x, y in [y_lo, y_hi]."""
    best = None
    for idx, (rgb, m) in icons.items():
        for y in range(y_lo, y_hi + 1):
            region = frame[y:y + 24, x:x + 24]
            if region.shape != (24, 24, 3):
                continue
            diff = int(np.abs(region - rgb)[m].sum())
            if best is None or diff < best[0]:
                best = (diff, idx, y)
    return best


def diff_at(frame, rgb, mask, x, y):
    """Diff of one icon at (x, y), restricted to the rows visible in
    the 200-row frame (the hero enters from the bottom edge, so early
    walk frames show only his top rows). Returns (diff, visible
    written pixels)."""
    vis_h = min(24, 200 - y)
    if vis_h <= 0:
        return None, 0
    region = frame[y:y + vis_h, x:x + 24]
    m = mask[:vis_h]
    return int(np.abs(region - rgb[:vis_h])[m].sum()), int(m.sum())


def main():
    dump_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, 'verification', 'start-flow', 'walk-steps')
    files = sorted(glob.glob(os.path.join(dump_dir, 'step-*.ppm')))
    print('dump frames:', len(files))
    if len(files) < 129:
        print('FAIL: expected at least 129 walk frames (ticks 0..128), '
              'got %d' % len(files))
        return 1
    pal = np.array(map_palette(), dtype=int)  # 256x3
    icons = {}
    for idx in (6, 7, 8, 816, 817, 818):
        px, wr = fdicon_entry(idx)
        arr = np.frombuffer(px, dtype=np.uint8).reshape(24, 24)
        rgb = pal[arr]
        m = np.frombuffer(wr, dtype=np.uint8).reshape(24, 24).astype(bool)
        icons[idx] = (rgb, m)
    hero_icons = {k: icons[k] for k in (6, 7, 8)}
    guard_icons = {k: icons[k] for k in (816, 817, 818)}
    hero_x = 124
    fails = 0
    print('frame icon y    exp_y exp_icon diff  vis_wr (best match)')
    for f in range(129):
        frame = read_ppm(files[f])
        exp_y = max(22, 198 - 4 * f)
        exp_icon = 6 + (f % 3)
        if exp_y + 24 <= 200:
            # Hero fully in-frame: the best match over all icons/ys
            # must be exactly the expected icon at the expected y.
            diff, idx, y = best_icon_at(frame, hero_icons, hero_x, 0, 176)
            ok = (diff == 0 and y == exp_y and idx == exp_icon)
            vis = int(hero_icons[exp_icon][1].sum())
        else:
            # Hero entering from the bottom edge (only his top rows
            # visible): check the expected icon at the expected y on
            # the visible written pixels.
            rgb, m = hero_icons[exp_icon]
            diff, vis = diff_at(frame, rgb, m, hero_x, exp_y)
            idx, y = exp_icon, exp_y
            ok = (diff == 0 and vis >= 5)
        if not ok:
            fails += 1
        if f < 6 or f in (25, 26, 44, 45, 127, 128) or not ok:
            print('%03d   %d    %-4d  %-5d %-8d %-5d %-6d %s' % (
                f, idx, y, exp_y, exp_icon, diff, vis,
                'OK' if ok else 'MISMATCH'))
    print('walk: tick 0 y=%d -> tick 128 y=%d (hero at top, screen 22)'
          % (max(22, 198), max(22, 198 - 4 * 128)))
    # Idle frames (129+): hero frozen at (124,22), animator icon.
    idle = 0
    for fi in range(129, len(files)):
        frame = read_ppm(files[fi])
        diff, idx, y = best_icon_at(frame, hero_icons, hero_x, 20, 24)
        ok = (diff == 0 and y == 22 and idx in (6, 7, 8))
        if not ok:
            fails += 1
            print('idle %03d MISMATCH: icon %d y %d diff %d'
                  % (fi, idx, y, diff))
        idle += 1
    print('idle frames: %d (hero at (124,22), icon in {6,7,8})' % idle)
    # Upper guards in the last walk frame + idle frames (camera 476):
    # FDICON 816/817/818 at screen (52,22) and (220,22).
    guard_frames = [128] + list(range(129, len(files)))
    for fi in guard_frames:
        frame = read_ppm(files[fi])
        for gx in (52, 220):
            diff, idx, y = best_icon_at(frame, guard_icons, gx, 20, 24)
            ok = (diff == 0 and y == 22 and idx in (816, 817, 818))
            if not ok:
                fails += 1
                print('guard frame %03d x=%d MISMATCH: icon %d y %d '
                      'diff %d' % (fi, gx, idx, y, diff))
    print('guards checked in %d top/idle frames '
          '(icon 816/817/818 at (52,22)/(220,22))' % len(guard_frames))
    if fails:
        print('FAIL: %d mismatches' % fails)
        return 1
    print('PASS: walk 129 frames + %d idle frames match the T2 model '
          '(0 diff)' % idle)
    return 0


if __name__ == '__main__':
    sys.exit(main())
