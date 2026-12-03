#!/usr/bin/env python3
"""Measure the START opening walk from dumped walk frames.

Reads FD2X86_WALK_DUMP_DIR/step-NN.ppm (20 frames: initial + 19 steps),
decodes FDICON icons 6/7/8 from data/FDICON.B24, and template-matches
each frame at the hero's fixed screen x (148) to report the best icon,
its top y, and the pixel difference. Expected: step s shows icon
6 + (s % 3) at y = 142 - 4*s (76 px over 19 steps, 4 px/step).

Run from the repo root: python3 verification/start-flow/measure_walk.py [dir]
Exits 0 only if every frame matches the expected icon and y exactly
(0 differing pixels on the icon's written mask).
"""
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


def main():
    dump_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ROOT, 'verification', 'start-flow', 'walk-steps')
    pal = np.array(map_palette(), dtype=int)  # 256x3
    icons = {}
    for idx in (6, 7, 8):
        px, wr = fdicon_entry(idx)
        arr = np.frombuffer(px, dtype=np.uint8).reshape(24, 24)
        rgb = pal[arr]
        m = np.frombuffer(wr, dtype=np.uint8).reshape(24, 24).astype(bool)
        icons[idx] = (rgb, m)
    hero_x = 148
    fails = 0
    ys = []
    print('step  icon  y     exp_y  exp_icon  diff  (best match)')
    for s in range(20):
        frame = read_ppm(os.path.join(dump_dir, 'step-%02d.ppm' % s))
        best = None
        for idx, (rgb, m) in icons.items():
            for y in range(30, 161):
                region = frame[y:y + 24, hero_x:hero_x + 24]
                diff = np.abs(region - rgb)[m].sum()
                if best is None or diff < best[0]:
                    best = (diff, idx, y)
        diff, idx, y = best
        ys.append(y)
        exp_y = 142 - 4 * s
        exp_icon = 6 + (s % 3)
        ok = (diff == 0 and y == exp_y and idx == exp_icon)
        if not ok:
            fails += 1
        print('%02d    %d     %-4d  %-5d  %-8d  %-5d %s' % (
            s, idx, y, exp_y, exp_icon, diff, 'OK' if ok else 'MISMATCH'))
    print('displacement: step-00 y=%d -> step-19 y=%d = %d px '
          '(expected 76)' % (ys[0], ys[19], ys[0] - ys[19]))
    if fails:
        print('FAIL: %d/20 frames mismatch' % fails)
        return 1
    print('PASS: all 20 frames match expected icon and y (0 diff)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
