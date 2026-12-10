#!/usr/bin/env python3
"""Verify the measured original friend blob set against the entry-1 and
entry-7 flood predictions (Dijkstra, MV 7, moveIdx 3, enemy-occupied
blocked, other-friendly tiles passable but not displayed)."""
import json
import struct
from pathlib import Path

import heapq

DATA = Path("/home/hatch/workspace/fd2_x86/data")


def parse_dat(path):
    d = open(path, "rb").read()
    assert d[:6] == b"LLLLLL"
    first = struct.unpack_from("<I", d, 6)[0]
    n = (first - 6) // 4
    offs = [struct.unpack_from("<I", d, 6 + 4 * i)[0] for i in range(n)]
    entries = []
    for i in range(n - 1):
        entries.append(d[offs[i]:offs[i + 1]])
    return entries


def flood(cats, frames, w, h, sx, sy, budget, rec, enemies, friendlies):
    # Dijkstra; returns set of (x, y) in range (displayed: excludes
    # other-friendly tiles, includes own tile).
    cost = {(sx, sy): 0}
    pq = [(0, sx, sy)]
    remaining = {}
    while pq:
        c, x, y = heapq.heappop(pq)
        if cost.get((x, y)) != c:
            continue
        rem = budget - c
        remaining[(x, y)] = rem
        if rem <= 0:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            if (nx, ny) in enemies:
                continue
            frame = frames[ny * w + nx] & 0xFFFF
            cat = cats[frame]
            nc = c + rec[cat]
            if nc > budget:
                continue
            if cost.get((nx, ny), 10 ** 9) <= nc:
                continue
            cost[(nx, ny)] = nc
            heapq.heappush(pq, (nc, nx, ny))
    out = set()
    for (x, y) in remaining:
        if (x, y) in friendlies:
            continue
        out.add((x, y))
    return out


def main():
    shap = parse_dat(DATA / "FDSHAP.DAT")
    field = parse_dat(DATA / "FDFIELD.DAT")
    print("FDSHAP entries:", len(shap), "entry1 len:", len(shap[1]),
          "entry7 len:", len(shap[7]))
    # category tables: byte 1 of each 4-byte record
    cats1 = [shap[1][i * 4 + 1] for i in range(300)]
    cats7 = [shap[7][i * 4 + 1] for i in range(300)]
    # map 0
    m = field[0]
    w, h = struct.unpack_from("<HH", m, 0)
    cells = [struct.unpack_from("<I", m, 4 + 4 * i)[0] for i in range(w * h)]
    frames = [c & 0xFFFF for c in cells]
    print("map0:", w, "x", h)
    rec3 = [1, 20, 2, 3, 3, 20]
    enemies = {(10, 15), (2, 18), (3, 18), (5, 19)}
    friendlies = {(7, 14), (11, 17)}  # other friendlies (not displayed)
    # friend at (8,16), MV 7, moveIdx 3
    s1 = flood(cats1, frames, w, h, 8, 16, 7, rec3, enemies, friendlies)
    s7 = flood(cats7, frames, w, h, 8, 16, 7, rec3, enemies, friendlies)
    print("entry1 total:", len(s1), "entry7 total:", len(s7))
    print("entry1-only:", sorted(s1 - s7))
    print("entry7-only:", sorted(s7 - s1))
    # visible: fully in frame at camera (0,312): x 0..12, y 13..20
    vis = lambda s: {t for t in s if 0 <= t[0] <= 12 and 13 <= t[1] <= 20}
    v1, v7 = vis(s1), vis(s7)
    print("entry1 visible:", len(v1), "entry7 visible:", len(v7))
    measured = json.loads(
        (Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
         / "t17-friend-blob/friend-blob-result.json").read_text())
    meas = {tuple(t) for t in measured["blob_tiles_gt200"]}
    print("measured:", len(meas))
    print("measured - entry1visible:", sorted(meas - v1))
    print("entry1visible - measured:", sorted(v1 - meas))
    print("measured - entry7visible:", sorted(meas - v7))
    print("entry7visible - measured:", sorted(v7 - meas))
    print("measured == entry1 visible:", meas == v1)
    print("measured == entry7 visible:", meas == v7)


if __name__ == "__main__":
    main()
