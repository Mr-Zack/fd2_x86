#!/usr/bin/env python3
"""F4 acceptance comparison: port map frame (PPM) vs original native frame (PNG).
Sprites (F5) are excluded via fixed mask rectangles (measured from the
original-vs-pure-map-render diff of the reference frame); everything
else (map background, cursor box, HUD incl. thumbnail + A/D text,
black border) must match exactly (tolerance 0).
Usage: compare_map.py --ref <native.png> --frame <port.ppm> [--mask MASK] [--diff-out PNG]
Exit 0 iff all unmasked pixels match exactly.
"""
import argparse, sys
import numpy as np
from PIL import Image

# Sprite mask rectangles, screen coords (x0,y0,x1,y1) inclusive, measured
# from runB-cont-t8s vs pure map render: hero sprite + 3 lower party
# members (idle animation changes only these pixels between runs).
DEFAULT_MASK = [(140, 116, 176, 164), (132, 152, 200, 199)]

def load_frame(path):
    if path.lower().endswith('.ppm'):
        with open(path, 'rb') as f:
            magic = f.readline().strip()
            assert magic == b'P6', path
            line = f.readline()
            while line.startswith(b'#'):
                line = f.readline()
            w, h = map(int, line.split())
            assert int(f.readline().strip()) == 255
            data = np.frombuffer(f.read(), dtype=np.uint8)
            return data.reshape(h, w, 3)
    return np.asarray(Image.open(path).convert('RGB'))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ref', required=True)
    ap.add_argument('--frame', required=True)
    ap.add_argument('--mask', default=None,
                    help='extra mask rects x0,y0,x1,y1;... (screen coords)')
    ap.add_argument('--diff-out', default=None)
    args = ap.parse_args()
    ref = load_frame(args.ref).astype(int)
    frm = load_frame(args.frame).astype(int)
    assert ref.shape == frm.shape == (200, 320, 3), (ref.shape, frm.shape)
    mask = np.zeros((200, 320), dtype=bool)
    rects = list(DEFAULT_MASK)
    if args.mask:
        for r in args.mask.split(';'):
            rects.append(tuple(map(int, r.split(','))))
    for (x0, y0, x1, y1) in rects:
        mask[y0:y1+1, x0:x1+1] = True
    diff = np.any(ref != frm, axis=2) & ~mask
    total = int((~mask).sum())
    ndiff = int(diff.sum())
    print('ref   %s: %s' % (args.ref, ref.shape))
    print('frame %s: %s' % (args.frame, frm.shape))
    print('masked sprite px: %d; compared px: %d' % (int(mask.sum()), total))
    print('pixels: %d/%d match (%.4f%%), %d differ' % (
        total - ndiff, total, 100.0 * (total - ndiff) / total, ndiff))
    if ndiff:
        ys, xs = np.nonzero(diff)
        for i in range(min(10, ndiff)):
            y, x = int(ys[i]), int(xs[i])
            print('first diff #%d: (x=%d, y=%d) port=%s ref=%s' % (
                i, x, y, tuple(frm[y, x]), tuple(ref[y, x])))
    if args.diff_out:
        vis = np.zeros_like(ref, dtype=np.uint8)
        vis[diff] = (255, 0, 0)
        vis[mask] = (40, 40, 40)
        Image.fromarray(vis).save(args.diff_out)
        print('diff image: %s' % args.diff_out)
    return 0 if ndiff == 0 else 1

if __name__ == '__main__':
    sys.exit(main())
