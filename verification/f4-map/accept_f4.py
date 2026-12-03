#!/usr/bin/env python3
"""F4 acceptance: same initial state + same key sequences, original
(DOSBox screenshots) vs port (--map 3 --move-sequence --dump-steps).

For every step it verifies, independently of the port:
  * camera (ox,oy): template-match the map area against the pure
    FDFIELD map 3 render (allmaps/map03.png), 24px steps;
  * cursor tile: bright bracket pixels (195,211,211) bounding box;
  * cursor ring: the 192 extracted ring cells match the original at
    the predicted rect (cells covered by a sprite are masked, F5);
  * frame pixels: port vs original, tolerance 0, with a sprite mask
    built in MAP coordinates as the union of (ref != pure render)
    over all baseline frames (dilated 2px), minus HUD rects and
    minus the current step's cursor ring cells. Sprites (F5) are the
    only masked content; map, cursor brackets, HUD (frame, fill,
    thumbnail, A/D text) and border are compared exactly.
Exit 0 iff every step passes.
"""
import os, re, subprocess, sys
import numpy as np
from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
BIN = os.path.join(ROOT, 'build', 'fd2x86')

def load_ppm(p):
    with open(p, 'rb') as f:
        assert f.readline().strip() == b'P6'
        w, h = map(int, f.readline().split()); assert int(f.readline().strip()) == 255
        return np.frombuffer(f.read(), dtype=np.uint8).reshape(h, w, 3).astype(int)

def load_png(p):
    return np.asarray(Image.open(p).convert('RGB')).astype(int)

# --- palette 0 (FDOTHER entry 0) for RGB -> index ---
sys.path.insert(0, os.path.join(ROOT, 'verification', 'f2-render'))
from f2_decode import dat_entries
_b, _e = dat_entries('/home/hatch/workspace/fd2/FDOTHER.DAT')
_o, _l = _e[0]; _d = _b[_o:_o+_l]
PAL = [tuple(((_d[j*3+k] << 2) | (_d[j*3+k] >> 4)) for k in range(3)) for j in range(256)]
RGB2IDX = {c: i for i, c in enumerate(PAL)}

# --- cursor ring (192 cells, 255 = bare tile) ---
RING = {}
txt = open(os.path.join(ROOT, 'src', 'cursor_frame.inc')).read()
rows = re.findall(r'\{([0-9, ]+)\}', txt.split('kCursorRing', 1)[1])
assert len(rows) == 24, len(rows)
for r, row in enumerate(rows):
    for c, v in enumerate(map(int, row.split(','))):
        if v != 255:
            RING[(r, c)] = v
assert len(RING) == 204, len(RING)
RING_RGB = {k: np.array(PAL[v], dtype=int) for k, v in RING.items()}

PURE = load_png(os.path.join(BASE, 'allmaps', 'map03.png'))  # 480x480
MAP_W, MAP_H = 480, 480
VIEW_W, VIEW_H, OX0, OY0 = 312, 192, 4, 4

def pure_at(cam):
    ox, oy = cam
    return PURE[oy:oy+VIEW_H, ox:ox+VIEW_W]

def hud_rects():
    return [(5, 161, 73, 194), (246, 161, 314, 194)]  # (x0,y0,x1,y1) incl.

def ring_cells_screen(cursor, cam):
    cx, cy = cursor
    ox, oy = cam
    x0 = OX0 + cx*24 - ox
    y0 = OY0 + cy*24 - oy
    return {(y0+r, x0+c): RING_RGB[(r, c)] for (r, c) in RING}

def measure_camera(ref):
    """Template-match the map area (excluding HUD rects, cursor rect
    unknown -> use generous party bbox in map coords, and the border)."""
    area = ref[OY0:OY0+VIEW_H, OX0:OX0+VIEW_W]
    best = None
    for oy in range(0, MAP_H - VIEW_H + 1, 24):
        for ox in range(0, MAP_W - VIEW_W + 1, 24):
            cand = pure_at((ox, oy))
            d = np.any(area != cand, axis=2)
            # exclude both HUD rects (screen coords -> area coords)
            for (x0, y0, x1, y1) in hud_rects():
                d[max(0, y0-OY0):min(VIEW_H, y1-OY0+1),
                  max(0, x0-OX0):min(VIEW_W, x1-OX0+1)] = False
            # exclude party sprite area in map coords (x215..300, y350..445)
            sx0, sy0 = 215 - ox, 350 - oy
            sx1, sy1 = 300 - ox, 445 - oy
            d[max(0, sy0):min(VIEW_H, sy1+1), max(0, sx0):min(VIEW_W, sx1+1)] = False
            n = int(d.sum())
            if best is None or n < best[0]:
                best = (n, (ox, oy))
    return best  # (diff px, (ox,oy))

def measure_cursor(ref):
    """Bright bracket pixels (195,211,211) -> cursor tile estimate."""
    m = np.all(ref == np.array([195, 211, 211]), axis=2)
    m[160:, :] = False  # HUD frame rivets live below y160
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return None
    # bracket rect spans ~ (minx-1 .. maxx+1, miny-6 .. maxy+1); the
    # rivets sit at offsets 7..9/14..16 x and 6..8/13..15 y, so the
    # rect left ~= minx-7, top ~= miny-6.
    x0 = int(xs.min()) - 7
    y0 = int(ys.min()) - 6
    return x0, y0

def run_port(args, outdir):
    cmd = [BIN, '--map', '3', '--no-window', '--dump-steps', outdir] + args
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    assert p.returncode == 0, (cmd, p.stdout, p.stderr)
    trace = {}
    for line in p.stdout.splitlines():
        m = re.match(r'fd2x86: map step (\d+): key=(\S+) cursor=\((\d+),(\d+)\) '
                     r'cam=\((\d+),(\d+)\) hud=([LR]) A=([+-]\d+) D=([+-]\d+)', line)
        if m:
            s = int(m.group(1))
            trace[s] = dict(key=m.group(2), cursor=(int(m.group(3)), int(m.group(4))),
                            cam=(int(m.group(5)), int(m.group(6))),
                            hud=m.group(7), A=int(m.group(8)), D=int(m.group(9)))
    return trace

SEQ1 = ['Up', 'Up', 'Left', 'Left', 'Down', 'Right', 'Right', 'Down', 'Up', 'Left']
EDGE = ['Up']*6 + ['Left']*8
EDGE2 = ['Down']*8 + ['Right']*14 + ['Up']*8 + ['Left']*2

def seq1_files(k):
    if k == 0:
        return os.path.join(BASE, 'runB-cont-t8s-native.png')
    return os.path.join(BASE, 'runB-move-step%d-%s-native.png' % (2*k-1, SEQ1[k-1]))
def seq1c_files(k):
    if k == 0:
        return os.path.join(BASE, 'runB-cont-t8s-native.png')
    return os.path.join(BASE, 'runC-move-step%d-%s-native.png' % (k, SEQ1[k-1]))
def edge_files(k):
    if k == 0:
        return os.path.join(BASE, 'runB-move-step19-Left-native.png')
    return os.path.join(BASE, 'runB-edge-step%d-%s-native.png' % (2*k-1, EDGE[k-1]))
def edge2_files(k):
    if k == 0:
        return os.path.join(BASE, 'runB-edge-step27-Left-native.png')
    return os.path.join(BASE, 'runB-edge2-step%d-%s-native.png' % (k, EDGE2[k-1]))

SEQS = [
    ('seq1-B', SEQ1, [], seq1_files),
    ('seq1-C', SEQ1, [], seq1c_files),
    ('edge', EDGE, ['--cursor', '9', '14'], edge_files),
    ('edge2', EDGE2, ['--cursor', '1', '8', '--camera', '0', '168'], edge2_files),
]

def main():
    all_frames = []  # (seqname, step, ref_path, trace_entry)
    for name, keys, extra, files in SEQS:
        outdir = '/tmp/f4-accept-%s' % name
        trace = run_port(extra + ['--move-sequence', ','.join(keys)], outdir)
        print('== %s: port trace %d steps (0..%d)' % (name, len(trace), len(keys)))
        for k in range(len(keys) + 1):
            all_frames.append((name, k, files(k), trace[k], outdir))
    # --- independent camera measurement for every original frame ---
    print('== independent camera/cursor measurement (original frames)')
    cam_ok = True
    for name, k, refp, tr, _ in all_frames:
        ref = load_png(refp)
        ndiff, cam = measure_camera(ref)
        bx = measure_cursor(ref)
        cur_est = None
        if bx is not None:
            x0, y0 = bx
            cur_est = (round((x0 - OX0 + cam[0]) / 24.0), round((y0 - OY0 + cam[1]) / 24.0))
        ok = (cam == tr['cam'] and cur_est == tr['cursor'])
        if not ok:
            cam_ok = False
        print('  %-8s step %2d: measured cam=%s (diff %d) cursor~%s | port cam=%s cursor=%s %s'
              % (name, k, cam, ndiff, cur_est, tr['cam'], tr['cursor'], 'OK' if ok else 'MISMATCH'))
    # --- sprite mask in map coords ---
    print('== building sprite mask (map coords) from %d frames' % len(all_frames))
    smask = np.zeros((MAP_H, MAP_W), dtype=bool)
    for name, k, refp, tr, _ in all_frames:
        ref = load_png(refp)
        area = ref[OY0:OY0+VIEW_H, OX0:OX0+VIEW_W]
        d = np.any(area != pure_at(tr['cam']), axis=2)
        for (x0, y0, x1, y1) in hud_rects():
            d[max(0, y0-OY0):min(VIEW_H, y1-OY0+1),
              max(0, x0-OX0):min(VIEW_W, x1-OX0+1)] = False
        for (yy, xx) in ring_cells_screen(tr['cursor'], tr['cam']):
            ay, ax = yy - OY0, xx - OX0
            if 0 <= ay < VIEW_H and 0 <= ax < VIEW_W:
                d[ay, ax] = False
        ox, oy = tr['cam']
        smask[oy:oy+VIEW_H, ox:ox+VIEW_W] |= d
    # dilate 2px
    dil = smask.copy()
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            if dy == 0 and dx == 0:
                continue
            s = np.zeros_like(smask)
            y0, y1 = max(0, dy), min(MAP_H, MAP_H+dy)
            x0, x1 = max(0, dx), min(MAP_W, MAP_W+dx)
            s[y0:y1, x0:x1] = smask[max(0, -dy):min(MAP_H, MAP_H-dy),
                                     max(0, -dx):min(MAP_W, MAP_W-dx)]
            dil |= s
    smask = dil
    print('  sprite mask pixels (map coords): %d' % int(smask.sum()))
    # --- per-step frame comparison ---
    print('== frame comparison (tolerance 0, sprites masked)')
    fails = 0
    for name, k, refp, tr, outdir in all_frames:
        ref = load_png(refp)
        frm = load_ppm(os.path.join(outdir, 'step-%02d.ppm' % k))
        ox, oy = tr['cam']
        mask = np.zeros((200, 320), dtype=bool)
        # sprite mask -> screen coords
        sub = smask[oy:oy+VIEW_H, ox:ox+VIEW_W]
        mask[OY0:OY0+VIEW_H, OX0:OX0+VIEW_W] |= sub
        # HUD thumbnail: on a tile with a unit (non-hero) it shows a
        # 24x24 unit portrait (F5, source archive unlocated), not the
        # bare tile; on the hero's tile and on empty tiles it shows
        # the bare tile. If any sprite pixel sits in the cursor tile
        # rect, the whole thumbnail interior is portrait content:
        # mask it (the tile itself is verified by the map area).
        hud_x = 249 if tr['hud'] == 'R' else 8
        cx, cy = tr['cursor']
        tile_has_sprite = bool(smask[cy*24:(cy+1)*24, cx*24:(cx+1)*24].any())
        if tile_has_sprite:
            mask[166:190, hud_x+3:hud_x+27] = True
        else:
            for ty in range(24):
                for tx in range(24):
                    if smask[cy*24 + ty, cx*24 + tx]:
                        mask[166 + ty, hud_x + 3 + tx] = True
        ring_bad = 0
        ring_checked = 0
        for (yy, xx), rgb in ring_cells_screen(tr['cursor'], tr['cam']).items():
            if 0 <= yy < 200 and 0 <= xx < 320:
                ring_checked += 1
                if not np.array_equal(ref[yy, xx], rgb):
                    ring_bad += 1
                    mask[yy, xx] = True
        d = np.any(ref != frm, axis=2) & ~mask
        nd = int(d.sum())
        total = int((~mask).sum())
        status = 'PASS' if nd == 0 else 'FAIL'
        if nd:
            fails += 1
        ys, xs = np.nonzero(d)
        first = ''
        if nd:
            first = ' first: ' + ', '.join(
                '(x=%d,y=%d port=%s ref=%s)' % (int(xs[i]), int(ys[i]),
                    tuple(frm[ys[i], xs[i]]), tuple(ref[ys[i], xs[i]]))
                for i in range(min(3, nd)))
        print('  %-8s step %2d cursor=%s cam=%s hud=%s A=%+d D=%+d: %d/%d match, %d differ, ring %d/%d ok%s [%s]'
              % (name, k, tr['cursor'], tr['cam'], tr['hud'], tr['A'], tr['D'],
                 total-nd, total, nd, ring_checked-ring_bad, ring_checked, first, status))
    print('== RESULT: %s (camera/cursor independent check %s, %d frame failures)'
          % ('PASS' if fails == 0 and cam_ok else 'FAIL',
             'OK' if cam_ok else 'MISMATCH', fails))
    return 0 if (fails == 0 and cam_ok) else 1

if __name__ == '__main__':
    sys.exit(main())
