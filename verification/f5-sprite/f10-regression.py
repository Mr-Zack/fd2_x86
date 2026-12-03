#!/usr/bin/env python3
"""F10 regression for F5 (re-run, 2026-12-03).

Initial state (10,15) four idle phases vs original Run C burst frames
(xwd -> PNG via ImageMagick, game area rows 201:601 cols 192:832,
stride-2 to 320x200); six member-grid thumbnails (24x24 rect at
x11..34, y166..189, left HUD) vs original HUD screenshots.

File mapping corrected by content match (names are by cursor tile's
unit, thumb shows the unit ONE ROW ABOVE the cursor):
  (10,16) A 029 <- runC-member-hud.png (thumb = hero at (10,15))
  (10,17) A 051 <- runC-enemy-hud.png  (thumb = member C at (10,16))
  (11,17) B 052 <- runD1c-enemyR-hud.png (thumb = member R at (11,16))
  (9,17)  A 086 <- runD1c-enemyL-hud.png (thumb = member L at (9,16))
  (9,17)  B 086 <- runML-memL-a-hud.png
  (9,17)  C 086 <- runML-memL-b-hud.png
  (9,17)  A 086 <- runML-memL-c-hud.png (extra confirmation)
runD1-*.png (non-c) are an earlier probe round at a different
camera/state and match no port frame; they were never F5 acceptance
evidence (D1c superseded them) and are excluded here.
Exit 0 iff every comparison is 0 differences.
"""
import subprocess, sys, os
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BIN = os.path.join(ROOT, 'build-final', 'fd2x86')
F5 = os.path.join(ROOT, 'verification', 'f5-sprite')
OUT = '/tmp/f10/f5-final'; os.makedirs(OUT, exist_ok=True)
def load_ppm(p):
    with open(p, 'rb') as f:
        assert f.readline().strip() == b'P6'
        w, h = map(int, f.readline().split()); assert int(f.readline().strip()) == 255
        return np.frombuffer(f.read(), dtype=np.uint8).reshape(h, w, 3).astype(int)
def native_png(p):
    im = np.asarray(Image.open(p).convert('RGB')).astype(int)
    return im[201:601, 192:832][::2, ::2]
def xwd_native(p):
    out = os.path.join(OUT, 'xwd-' + os.path.basename(p) + '.png')
    subprocess.run(['convert', p, out], check=True)
    return native_png(out)
def port_frame(args, name):
    out = os.path.join(OUT, name)
    r = subprocess.run([BIN] + args + ['--dump-frame', out, '--no-window'],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return load_ppm(out)
def cmp(a, b, label):
    d = int(np.any(a != b, axis=2).sum()); tot = a.shape[0] * a.shape[1]
    print(f'{label}: {tot-d}/{tot} match, {d} differ -> {"PASS" if d == 0 else "FAIL"}')
    return d == 0
ok = True
for P, shot in [(0, '003'), (1, '000'), (2, '003'), (3, '006')]:
    pf = port_frame(['--map', '3', '--sprites', '--sprite-phase', str(P)], f'phase{P}.ppm')
    ok &= cmp(pf, xwd_native(os.path.join(F5, f'runC-burst-{shot}.xwd')),
              f'F5 phase {P} vs runC-burst-{shot}')
THUMB = (slice(166, 190), slice(11, 35))
cases = [((10, 16), 0, 'runC-member-hud.png', 'hero (10,16) A 029'),
         ((10, 17), 0, 'runC-enemy-hud.png', 'memberC (10,17) A 051'),
         ((11, 17), 1, 'runD1c-enemyR-hud.png', 'memberR (11,17) B 052'),
         ((9, 17), 0, 'runD1c-enemyL-hud.png', 'memberL (9,17) A 086'),
         ((9, 17), 1, 'runML-memL-a-hud.png', 'memberL (9,17) B 086'),
         ((9, 17), 3, 'runML-memL-b-hud.png', 'memberL (9,17) C 086'),
         ((9, 17), 0, 'runML-memL-c-hud.png', 'memberL (9,17) A 086 (extra)')]
for (cx, cy), P, orig, label in cases:
    pf = port_frame(['--map', '3', '--sprites', '--cursor', str(cx), str(cy),
                     '--sprite-phase', str(P)], f'thumb-{cx}-{cy}-p{P}.ppm')
    ok &= cmp(pf[THUMB], native_png(os.path.join(F5, orig))[THUMB],
              f'F5 thumb {label} [{orig}]')
print('F5 RESULT:', 'ALL PASS' if ok else 'FAILURES PRESENT')
sys.exit(0 if ok else 1)
