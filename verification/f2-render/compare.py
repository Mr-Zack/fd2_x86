#!/usr/bin/env python3
"""F2 pixel comparison: port frame vs original native frame, RGB, tolerance 0.

Usage:
  compare.py --ref title-screenshot-native-320x200.png \
             --frame port-title-start-320x200.ppm \
             [--diff-out diff.png]
Frames may be PNG or binary PPM (P6). Both must be 320x200 RGB.
Exit 0 iff 64000/64000 pixels match exactly; else exit 1.
The diff image is black when there are zero differences; otherwise
differing pixels are painted red (port) / green (reference) split by
channel sign, on a black background.
"""
import argparse
import sys

import numpy as np
from PIL import Image


def load_frame(path):
    if path.lower().endswith(('.ppm', '.pgm')):
        with open(path, 'rb') as f:
            magic = f.readline().strip()
            assert magic == b'P6', 'not a P6 PPM: %s' % path
            # skip comments
            line = f.readline()
            while line.startswith(b'#'):
                line = f.readline()
            w, h = map(int, line.split())
            maxval = int(f.readline().strip())
            assert maxval == 255
            data = np.frombuffer(f.read(), dtype=np.uint8)
            assert data.size == w * h * 3, '%s: %d bytes, expected %d' % (
                path, data.size, w * h * 3)
            return data.reshape(h, w, 3)
    img = Image.open(path).convert('RGB')
    return np.asarray(img)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ref', required=True)
    ap.add_argument('--frame', required=True)
    ap.add_argument('--diff-out', default=None)
    args = ap.parse_args()

    ref = load_frame(args.ref)
    frm = load_frame(args.frame)
    print('ref   %s: %s' % (args.ref, ref.shape))
    print('frame %s: %s' % (args.frame, frm.shape))
    if ref.shape != frm.shape:
        print('SHAPE MISMATCH: %s vs %s' % (ref.shape, frm.shape))
        return 1
    total = int(ref.shape[0] * ref.shape[1])
    diff_mask = np.any(ref != frm, axis=2)
    ndiff = int(diff_mask.sum())
    nmatch = total - ndiff
    print('pixels: %d/%d match (%.4f%%), %d differ' % (
        nmatch, total, 100.0 * nmatch / total, ndiff))
    if ndiff:
        ys, xs = np.nonzero(diff_mask)
        for i in range(min(10, ndiff)):
            y, x = int(ys[i]), int(xs[i])
            print('first diff #%d: (x=%d, y=%d) port=%s ref=%s' % (
                i, x, y, tuple(frm[y, x]), tuple(ref[y, x])))
    if args.diff_out:
        diff = np.zeros_like(ref)
        # red where port is brighter in any channel, green otherwise
        brighter = np.any(frm.astype(int) > ref.astype(int), axis=2)
        diff[diff_mask & brighter] = (255, 0, 0)
        diff[diff_mask & ~brighter] = (0, 255, 0)
        Image.fromarray(diff).save(args.diff_out)
        print('diff image: %s' % args.diff_out)
    return 0 if ndiff == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
