#!/usr/bin/env python3
"""T17-fix prerequisite: measure the ORIGINAL's friend (8,16) move-range
blob tile set, to decide whether movement uses FDSHAP entry 1 (tileset 0)
or entry 7 (tileset 6).

Predictions (Dijkstra flood, MV 7, moveIdx 3, enemy-occupied blocked):
  entry 7: 90 tiles; entry 1: 89 tiles.
Discriminating VISIBLE tiles (camera ~(0,312)):
  entry7-only: (2,15),(2,16),(2,17),(12,19)
  entry1-only: (11,13),(12,14),(12,15),(12,17)

Method: drive the original to the first battle, Esc-cycle to the friend,
Space to open the friend's UnitTurn (blob + status window), burst-capture
20 frames (~4 s, covers a blob cycle), then Esc (UnitTurn->p1) + Esc
(p1->Map) for a no-blob frame at the same camera. A tile counts as blob
if its max diff vs the no-blob frame over the burst is > 200 px (handles
the near-identity blob phase state 7).
Output: t17-friend-blob/ + friend-blob-result.json
"""
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-friend-blob"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 friend blob: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    # Select the friend (8,16) by Esc-cycling on the map.
    if not bb.select_unit_by_escape("friend", (8, 16)):
        bb.log("FAIL: could not select friend")
        bot.stop()
        return 1
    fr = bb.grab("friend-selected.png")
    cam = bb.calibrate_camera(fr)
    bb.log("friend selected, cursor=%s cam=%s" % (bb.cursor_tile(fr), cam))
    # Space opens the friend's UnitTurn (status window + blob).
    bot.key("space", 1.0)
    fr = bb.grab("friend-unitturn.png")
    bb.log("after Space: state=%s cursor=%s cam=%s"
           % (bb.state(fr), bb.cursor_tile(fr), bb.calibrate_camera(fr)))
    # Burst-capture 20 frames over ~4 s (covers a full blob cycle).
    for i in range(20):
        bb.grab("burst-%02d.png" % i)
        time.sleep(0.2)
    # Esc: UnitTurn -> p1 (same key also moves nothing), then Esc again:
    # p1 -> Map, cursor back to the friend's tile. No blob in Map state.
    bot.key("Escape", 1.0)
    time.sleep(0.5)
    bot.key("Escape", 1.0)
    time.sleep(0.5)
    fr = bb.grab("friend-noblob.png")
    cam2 = bb.calibrate_camera(fr)
    bb.log("no-blob frame: state=%s cursor=%s cam=%s"
           % (bb.state(fr), bb.cursor_tile(fr), cam2))
    bot.stop()

    # Analyse: max per-tile diff over the burst vs the no-blob frame.
    base = cv2.imread(str(OUT / "friend-noblob.png")).astype(int)
    camx, camy = cam2
    blob = {}
    for i in range(20):
        a = cv2.imread(str(OUT / ("burst-%02d.png" % i))).astype(int)
        d = (a != base).any(axis=2)
        for ty in range(0, 24):
            for tx in range(0, 24):
                x0 = 4 + tx * 24 - camx
                y0 = 4 + ty * 24 - camy
                if x0 < 0 or y0 < 0 or x0 + 24 > 320 or y0 + 24 > 200:
                    continue
                n = int(d[y0:y0 + 24, x0:x0 + 24].sum())
                if n > blob.get((tx, ty), 0):
                    blob[(tx, ty)] = n
    tiles = sorted([t for t, n in blob.items() if n > 200])
    result = {
        "camera": [camx, camy],
        "blob_tiles_gt200": [[tx, ty] for tx, ty in tiles],
        "count": len(tiles),
        "max_diff": {f"{tx},{ty}": blob[(tx, ty)] for tx, ty in tiles},
    }
    with open(OUT / "friend-blob-result.json", "w") as f:
        json.dump(result, f, indent=2)
    bb.log("friend blob tiles (>200px): %d" % len(tiles))
    bb.log(str(tiles))
    return 0


if __name__ == "__main__":
    sys.exit(main())
