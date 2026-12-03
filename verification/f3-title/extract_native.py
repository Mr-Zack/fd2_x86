#!/usr/bin/env python3
"""Extract the 320x200 native game frame from a 1024x768 DOSBox-X screenshot.

DOSBox window is 640x417+192+184: rows 184-199 menu bar, row 200 divider,
rows 201-600 game area (640x400 = 2x scale of 320x200). Same geometry as
F2 (see analysis/F2-RENDER-ANALYSIS.md section 6 item 6).
Usage: extract_native.py <screenshot.png> <out.png>
"""
import sys

import numpy as np
from PIL import Image

src = Image.open(sys.argv[1]).convert('RGB')
a = np.asarray(src)
assert a.shape[0] == 768 and a.shape[1] == 1024, a.shape
game = a[201:601, 192:832]  # 400x640
assert game.shape == (400, 640, 3), game.shape
# verify exact 2x scaling (row/col pairs identical) — warn, don't fail
rows_same = np.all(game[0::2] == game[1::2])
cols_same = np.all(game[:, 0::2] == game[:, 1::2])
if not (rows_same and cols_same):
    print('WARN: not exact 2x scaling (rows_same=%s cols_same=%s)' %
          (rows_same, cols_same), file=sys.stderr)
native = game[0::2, 0::2]
Image.fromarray(native).save(sys.argv[2])
print('native %s: %s' % (sys.argv[2], native.shape))
