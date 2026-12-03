#!/usr/bin/env python3
"""F5 Run A burst analysis: crop DOSBox window to 320x200 native frames,
compare consecutive frames, locate sprite pixels (diff vs F4 pure map render)."""
import os, sys, hashlib
import numpy as np
from PIL import Image
BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
sys.path.insert(0, os.path.join(ROOT, 'verification', 'f2-render'))
from f2_decode import dat_entries
_b, _e = dat_entries('/home/hatch/workspace/fd2/FDOTHER.DAT')
_o, _l = _e[0]; _d = _b[_o:_o+_l]
PAL = [tuple(((_d[j*3+k] << 2) | (_d[j*3+k] >> 4)) for k in range(3)) for j in range(256)]

def native(p):
    im = np.asarray(Image.open(p).convert('RGB')).astype(int)
    # DOSBox window at (192,184), game area rows 201..600, cols 192..831; 2x2 -> 1px
    game = im[201:601, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    return game[::2, ::2]

def main():
    times = {}
    for line in open(os.path.join(BASE, 'runA-burst-times.txt')):
        parts = line.split()
        times[parts[1]] = float(parts[2])
    files = sorted(f for f in os.listdir(BASE) if f.startswith('runA-burst-') and f.endswith('.png'))
    print("burst frames:", len(files))
    prev = None; prev_md5 = None
    for f in files:
        fr = native(os.path.join(BASE, f))
        md5 = hashlib.md5(fr.tobytes()).hexdigest()[:12]
        if prev is not None:
            diff = np.any(fr != prev, axis=2)
            n = int(diff.sum())
            ys, xs = np.where(diff)
            box = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())) if n else None
            print(f"{f} md5={md5} diff_vs_prev={n} box={box} t={times.get(f,'?')}")
        else:
            print(f"{f} md5={md5} (first) t={times.get(f,'?')}")
        prev = fr
    # save first native frame
    Image.fromarray(native(os.path.join(BASE, files[0])).astype(np.uint8)).save(os.path.join(BASE, 'runA-burst-00-native.png'))
    print("saved runA-burst-00-native.png")
main()
