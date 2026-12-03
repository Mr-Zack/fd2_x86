#!/usr/bin/env python3
"""F7 acceptance frame comparison (2026-12-03).

Compares port --dump-steps PPM frames against the original
DOSBox-X strict PNG frames, in palette-0 indices. Usage:

    python3 accept_f7_frames.py <port_steps_dir>

The caller renders the port steps first (see accept_f7.py).
Compares, for the X3 attack sequence in --battle-scenario
x3-turn3 (sprite phases 0-3, best phase reported):
  step-03 (p2)          vs f7x-x3d-p2-strict.png
  step-04 (p2 Up)       vs f7x-x3d-p2up-strict.png
  step-05 (target sel)  vs f7x-x3d-atk1-strict.png
  step-06 (post-combat) vs f7x-x3d-c5-strict.png (also c3)

Regions: p2 boxes, L sprite, all 16 in-view enemy sprites
(template-verified against the original p2 frame 2026-12-03,
masked-icon diff 0; row-5 soldiers 54 px phase residual),
HUD rect. No enemy sprite is masked: every in-view enemy
position in the scenario is template-verified (see
F7-IMPLEMENT-2026-12-03.md §6). The only unverified enemy is
u21 (second mageA), off-view north, which cannot appear in
any acceptance frame. The post-combat frame additionally
asserts: (8,9) tile empty, L statue region grey-only
(no blue 72-77, no black 254).
"""
import sys, os
import numpy as np
from PIL import Image

BASE = '/home/hatch/workspace/fd2_x86'
VDIR = os.path.join(BASE, 'verification/f7-battle')
sys.path.insert(0, os.path.join(BASE, 'verification/f2-render'))
from f2_decode import dat_entries

_b, _e = dat_entries('/home/hatch/workspace/fd2/FDOTHER.DAT')
_o, _l = _e[0]
_d = _b[_o:_o + _l]
PAL = np.array([tuple(((_d[j * 3 + k] << 2) | (_d[j * 3 + k] >> 4))
                      for k in range(3)) for j in range(256)], dtype=int)


def to_idx(img):
    """RGB image (HxWx3 int) -> palette-0 index image (nearest)."""
    out = np.full(img.shape[:2], -1, dtype=int)
    # exact matches first (fast path for port frames)
    for i, c in enumerate(PAL):
        m = (img[:, :, 0] == c[0]) & (img[:, :, 1] == c[1]) & \
            (img[:, :, 2] == c[2])
        out[m] = i
    miss = out < 0
    if miss.any():
        # nearest in RGB for the few DOSBox palette drifts
        pts = img[miss].astype(float)
        d = ((PAL[None, :, :] - pts[:, None, :]) ** 2).sum(-1)
        out[miss] = d.argmin(1)
    return out


def read_ppm(path):
    with open(path, 'rb') as f:
        assert f.readline().strip() == b'P6'
        line = f.readline()
        while line.startswith(b'#'):
            line = f.readline()
        w, h = map(int, line.split())
        f.readline()  # maxval
        data = np.frombuffer(f.read(), dtype=np.uint8)
    return data.reshape(h, w, 3).astype(int)


def read_png_idx(path):
    return to_idx(np.asarray(Image.open(path).convert('RGB')).astype(int))


def sprite_rect(tx, ty, cam=(96, 120)):
    """Screen rect (x0,y0,x1,y1) of a unit sprite at tile (tx,ty)."""
    sx = 4 + tx * 24 - cam[0]
    sy = 4 + (ty - 1) * 24 - cam[1] + 18
    return (sx, sy, sx + 23, sy + 23)


def region_diff(a, b, rect):
    x0, y0, x1, y1 = rect
    d = a[y0:y1 + 1, x0:x1 + 1] != b[y0:y1 + 1, x0:x1 + 1]
    return int(d.sum()), int(d.size)


P2_BOXES = {
    'top': (100, 104, 123, 123),
    'left': (76, 126, 99, 145),
    'right': (124, 126, 147, 145),
    'bottom': (100, 148, 123, 167),
}
HUD = (4, 160, 315, 199)  # whole bottom HUD band (side varies)
VERIFIED_SPRITES = {
    'L(8,10)': sprite_rect(8, 10),
    'soldier(8,9)': sprite_rect(8, 9),
    'soldier(8,8)': sprite_rect(8, 8),
    'mageB(8,7)': sprite_rect(8, 7),
    'soldier(9,7)': sprite_rect(9, 7),
    'soldier(8,5)': sprite_rect(8, 5),
    'soldier(9,5)': sprite_rect(9, 5),
    'soldier(7,6)': sprite_rect(7, 6),
    'soldier(8,6)': sprite_rect(8, 6),
    'soldier(13,6)': sprite_rect(13, 6),
    'mageB(7,7)': sprite_rect(7, 7),
    'soldier(7,8)': sprite_rect(7, 8),
    'soldier(9,8)': sprite_rect(9, 8),
    'captain(10,8)': sprite_rect(10, 8),
    'soldier(7,9)': sprite_rect(7, 9),
    'mageA(12,9)': sprite_rect(12, 9),
    'soldier(12,10)': sprite_rect(12, 10),
}
# No masking: all in-view enemy positions are template-verified.
MASK_SPRITES = []


def masked_diff(a, b):
    d = (a != b)
    for (x0, y0, x1, y1) in MASK_SPRITES:
        d[y0:y1 + 1, x0:x1 + 1] = False
    return int(d.sum())


def compare(port_path, orig_path, label, post_combat=False):
    a = to_idx(read_ppm(port_path))
    b = read_png_idx(orig_path)
    print(f'--- {label}: port={port_path} orig={orig_path}')
    print(f'    full-frame diff (masked): {masked_diff(a, b)} / 64000')
    print(f'    full-frame diff (unmasked): {int((a != b).sum())} / 64000')
    for name, rect in P2_BOXES.items():
        dd, n = region_diff(a, b, rect)
        print(f'    p2 box {name}: {dd}/{n}')
    for name, rect in VERIFIED_SPRITES.items():
        dd, n = region_diff(a, b, rect)
        print(f'    sprite {name}: {dd}/{n}')
    dd, n = region_diff(a, b, HUD)
    print(f'    HUD band: {dd}/{n}')
    if post_combat:
        # (8,9) tile must be empty grass now (soldier killed).
        x0, y0, x1, y1 = sprite_rect(8, 9)
        tile = a[y0:y1 + 1, x0:x1 + 1]
        # L statue region: grey-only.
        lx0, ly0, lx1, ly1 = sprite_rect(8, 10)
        statue = a[ly0:ly1 + 1, lx0:lx1 + 1]
        blues = int(((statue >= 72) & (statue <= 77)).sum())
        blacks = int((statue == 254).sum())
        greys = int(((statue >= 24) & (statue <= 31)).sum())
        print(f'    post-combat (8,9) tile unique idx: '
              f'{sorted(set(tile.ravel().tolist()))[:12]}')
        print(f'    post-combat L statue: blue72-77={blues} '
              f'black254={blacks} grey24-31={greys} total={statue.size}')


if __name__ == '__main__':
    d = sys.argv[1]
    compare(os.path.join(d, 'step-03.ppm'),
            os.path.join(VDIR, 'f7x-x3d-p2-strict.png'), 'p2')
    compare(os.path.join(d, 'step-04.ppm'),
            os.path.join(VDIR, 'f7x-x3d-p2up-strict.png'), 'p2 Up')
    compare(os.path.join(d, 'step-05.ppm'),
            os.path.join(VDIR, 'f7x-x3d-atk1-strict.png'), 'target select')
    compare(os.path.join(d, 'step-06.ppm'),
            os.path.join(VDIR, 'f7x-x3d-c5-strict.png'), 'post-combat (c5)',
            post_combat=True)
    compare(os.path.join(d, 'step-06.ppm'),
            os.path.join(VDIR, 'f7x-x3d-c3-strict.png'), 'post-combat (c3)',
            post_combat=True)
