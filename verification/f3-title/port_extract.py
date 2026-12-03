#!/usr/bin/env python3
"""Extract the 320x200 native frame from a 1024x768 screenshot of the
PORT window (640x400 at +192+184, no DOSBox menu bar: game rows 184-583,
cols 192-831, exact 2x scale). Usage: port_extract.py <shot.png> <out.png>
"""
import sys

import numpy as np
from PIL import Image

src = Image.open(sys.argv[1]).convert('RGB')
a = np.asarray(src)
assert a.shape[0] == 768 and a.shape[1] == 1024, a.shape
game = a[184:584, 192:832]  # 400x640
assert game.shape == (400, 640, 3), game.shape
rows_same = np.all(game[0::2] == game[1::2])
cols_same = np.all(game[:, 0::2] == game[:, 1::2])
if not (rows_same and cols_same):
    print('WARN: not exact 2x scaling (rows_same=%s cols_same=%s)' %
          (rows_same, cols_same), file=sys.stderr)
native = game[0::2, 0::2]
Image.fromarray(native).save(sys.argv[2])
print('native %s: %s' % (sys.argv[2], native.shape))
