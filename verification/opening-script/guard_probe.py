#!/usr/bin/env python3
"""T2 helper: locate the hall guard NPCs in the original b0/b2 frames.

Method: diff the original native frame against the map32 render at the
T1-measured viewport; threshold on RGB distance (the palette-cycling
shimmer only shifts grey levels slightly, guard sprites are colourful
and differ a lot); connected components -> guard bounding boxes.
Then template-match each guard crop against all FDICON icons over a
small search window to find the icon index + exact top-left.
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

REPO = Path("/home/hatch/workspace/fd2_x86")
sys.path.insert(0, str(REPO / "verification" / "f4-map"))
sys.path.insert(0, str(REPO / "verification" / "f2-render"))
from shap import decode_tokens  # noqa: E402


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


def load_icons_all():
    b = (REPO / "data" / "FDICON.B24").read_bytes()
    w, h, cnt = struct.unpack_from("<HHH", b, 0)
    offs = list(struct.unpack_from("<%dI" % (cnt + 1), b, 6))
    pal = pal0()
    out = []
    for i in range(cnt):
        px, wr = decode_tokens(b[offs[i]:offs[i + 1]], w, h)
        arr = np.frombuffer(px, dtype=np.uint8).reshape(h, w)
        mask = np.frombuffer(wr, dtype=np.uint8).reshape(h, w).astype(bool)
        out.append((pal[arr].astype(np.int16), mask))
    return out


def find_guards(frame_path, viewport, hero_xy=None):
    fr = np.asarray(Image.open(frame_path).convert("RGB")).astype(np.int16)
    m32 = np.asarray(Image.open(REPO / "verification/f4-map/allmaps/map32.png").convert("RGB"))
    vx, vy = viewport
    bg = m32[vy:vy + 200, vx:vx + 320].astype(np.int16)
    # Distance between frame and static map render.
    dist = np.sqrt(((fr - bg) ** 2).sum(axis=2))
    # Visible background = top half (bottom-box page); mask the hero.
    mask = np.zeros((200, 320), dtype=bool)
    mask[0:100, :] = dist[0:100, :] > 30
    if hero_xy is not None:
        hx, hy = hero_xy
        mask[hy:hy + 24, hx:hx + 24] = False
    lab, n = ndimage.label(mask)
    print(f"{frame_path.name} viewport={viewport}: {n} clusters")
    clusters = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(xs) < 20:
            continue
        x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
        clusters.append((x0, y0, x1, y1, len(xs)))
        print(f"  cluster: x {x0}-{x1} y {y0}-{y1} px={len(xs)}")
    return fr, clusters


def match_crop(frame, cx0, cy0, icons):
    """Match a 24x24 sprite near (cx0, cy0) against all FDICON icons.
    Search window +-8 px; score = exact-RGB written pixels."""
    best = (0, -1, 0, 0, 0)
    H, W = 200, 320
    for idx, (rgb, m) in enumerate(icons):
        wr = int(m.sum())
        if wr < 100:
            continue
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                x, y = cx0 + dx, cy0 + dy
                if x < 0 or y < 0 or x + 24 > W or y + 24 > H:
                    continue
                patch = frame[y:y + 24, x:x + 24]
                s = int(((patch == rgb) & m[:, :, None]).sum() // 3)
                if s > best[0]:
                    best = (s, idx, x, y, wr)
    return best


def main():
    icons = load_icons_all()
    print("FDICON icons:", len(icons))
    # b0: run2 step-001, viewport (68,476), hero at (124,22).
    fr, clusters = find_guards(
        REPO / "verification/opening-script/run2/native/step-001-native.png",
        (68, 476), hero_xy=(124, 22))
    for (x0, y0, x1, y1, npx) in clusters:
        # Guess top-left: cluster bbox top-left minus a small margin.
        s, idx, x, y, wr = match_crop(fr, max(0, x0 - 2), max(0, y0 - 2), icons)
        print(f"  b0 guard? bbox x{x0}-{x1} y{y0}-{y1}: best icon {idx} "
              f"at ({x},{y}) {s}/{wr} written")
    # b2: run2 step-003, viewport (68,356), hero hidden behind the box.
    fr2, clusters2 = find_guards(
        REPO / "verification/opening-script/run2/native/step-003-native.png",
        (68, 356), hero_xy=None)
    for (x0, y0, x1, y1, npx) in clusters2:
        s, idx, x, y, wr = match_crop(fr2, max(0, x0 - 2), max(0, y0 - 2), icons)
        print(f"  b2 guard? bbox x{x0}-{x1} y{y0}-{y1}: best icon {idx} "
              f"at ({x},{y}) {s}/{wr} written")


if __name__ == "__main__":
    main()
