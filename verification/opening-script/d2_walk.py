#!/usr/bin/env python3
"""T1 helper (v2): re-analyse the existing F5 Run D2 burst (200 XWD
frames, ~0.09 s/frame, 18 s from START) for the hall walk.

Findings that shape the method:
- The hall background is NOT static: only 19144/64000 pixels are
  constant across 10 samples 0.9 s apart; floor/panel pixels cycle
  through several grey levels (palette cycling / shimmer). A median
  background is therefore meaningless; use per-frame direct
  FDICON template matching (the F5 method) instead.
- Consecutive frames are aligned (best shift dy=0, 63488/64000 match),
  so no window drift.
Method: for each frame, exact-RGB template-match FDICON icons 6/7/8
(back-facing triplet, base 7) over the whole frame with numpy stride
tricks; report best (icon, x, y, matched written px). Also report
diff vs previous frame and dialogue-box detection (read_dialogue)
for frames 85..120.
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
D2 = REPO / "verification" / "f5-sprite"
OUT = REPO / "verification" / "opening-script" / "d2"
sys.path.insert(0, str(REPO / "verification" / "f4-map"))
sys.path.insert(0, str(REPO / "verification" / "f2-render"))
sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from shap import decode_tokens  # noqa: E402
from read_dialogue import read_frame as read_dialogue  # noqa: E402


def read_xwd(path):
    d = Path(path).read_bytes()
    (hsize, ver, fmt, depth, w, h, xoff, border, bunit, bord,
     bpad, bpp, bpl, vclass, rmask, gmask, bmask, bprgb,
     cmap_entries, ncolors, win_w, win_h, win_x, win_y,
     win_bdr) = struct.unpack(">25I", d[:100])
    assert (w, h, bpp) == (1024, 768, 24), (w, h, bpp)
    assert fmt == 2, fmt  # ZPixmap
    off = hsize + ncolors * 12
    # Empirically (verified vs known-good walk-01 native, meanAbs 2.0):
    # each 4096-byte row holds only 3072 bytes of 3-byte BGR pixels.
    px = np.frombuffer(d, dtype=np.uint8, count=h * bpl, offset=off)
    px = px.reshape(h, bpl)[:, : w * 3].reshape(h, w, 3)
    rgb = px[:, :, [2, 1, 0]].copy()
    return rgb


def native(rgb1024):
    game = rgb1024[201:601, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    return game[::2, ::2]


def pal0():
    b = (REPO / "data" / "FDOTHER.DAT").read_bytes()
    first = struct.unpack_from("<I", b, 6)[0]
    n = (first - 6) // 4
    offs = list(struct.unpack_from("<%dI" % n, b, 6))
    if offs and offs[-1] == len(b):
        offs.pop()
    o, l = offs[0], offs[1] - offs[0]
    d = b[o:o + l]
    return np.array([tuple(((d[j * 3 + k] << 2) | (d[j * 3 + k] >> 4))
                           for k in range(3)) for j in range(256)],
                    dtype=np.uint8)


def load_icons(indices):
    b = (REPO / "data" / "FDICON.B24").read_bytes()
    w, h, cnt = struct.unpack_from("<HHH", b, 0)
    offs = list(struct.unpack_from("<%dI" % (cnt + 1), b, 6))
    pal = pal0()
    out = {}
    for i in indices:
        px, wr = decode_tokens(b[offs[i]:offs[i + 1]], w, h)
        arr = np.frombuffer(px, dtype=np.uint8).reshape(h, w)
        mask = np.frombuffer(wr, dtype=np.uint8).reshape(h, w).astype(bool)
        out[i] = (pal[arr].astype(np.int16), mask)
    return out


def best_match(frame, icons):
    """Full-frame exact template match for icons 6/7/8. Returns
    (match_px, icon, x, y, written_px)."""
    f = frame.astype(np.int16)
    H, W = 200, 320
    win = np.lib.stride_tricks.sliding_window_view(f, (24, 24), axis=(0, 1))
    # win shape: (177, 297, 24, 24, 3) -- view, no copy.
    best = None
    for idx, (rgb, mask) in icons.items():
        # win axes: (y, x, channel, wy, wx); rgb -> (channel, wy, wx).
        eq = np.all(win == rgb.transpose(2, 0, 1)[None, None, :, :, :],
                    axis=2) & mask[None, None, :, :]
        score = eq.sum(axis=(2, 3))
        y, x = np.unravel_index(int(score.argmax()), score.shape)
        m = int(score[y, x])
        if best is None or m > best[0]:
            best = (m, idx, int(x), int(y), int(mask.sum()))
    return best


def main():
    files = sorted(D2.glob("runD2-burst-*.xwd"))
    print("frames:", len(files))
    OUT.mkdir(parents=True, exist_ok=True)
    frames = [native(read_xwd(f)) for f in files]
    icons = load_icons([6, 7, 8])
    print("frame diff_prev best_icon x y match/written")
    prev = None
    results = []
    for t, fr in enumerate(frames):
        d = 0 if prev is None else int(np.any(fr != prev, axis=2).sum())
        m, idx, x, y, wr = best_match(fr, icons)
        results.append((t, d, idx, x, y, m, wr))
        print(t, d, "icon=%d (%d,%d) %d/%d" % (idx, x, y, m, wr))
        if t in (0, 11, 12, 20, 40, 60, 80, 92, 93, 94, 100, 120, 150, 199):
            Image.fromarray(fr).save(OUT / ("d2-%03d-native.png" % t))
        prev = fr
    # Dialogue-box detection on frames 85..120 (written to temp PNGs).
    print("--- dialogue detection frames 85..120 ---")
    for t in range(85, 121):
        p = OUT / ("tmp-%03d.png" % t)
        Image.fromarray(frames[t]).save(p)
        r = read_dialogue(str(p))
        p.unlink()
        print(t, "box=", r["box"], "rows=", r["rows"] if r["box"] else "")
    print("saved key natives to", OUT)


if __name__ == "__main__":
    main()
