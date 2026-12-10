#!/usr/bin/env python3
"""T17-fix: measure the ORIGINAL's walk PATH (DFS vs Dijkstra order).

The port's Dijkstra and the original's DFS (0x4e4f6/0x4e5cc) agree on
the reachable set but the path ORDER differs on 12/40 destinations
(t17_compare_path_order.py). Two discriminating cases, run in turn:

(1) (4,15) -- DONE 2026-12-09 ~04:49. Port: (6,14),(5,14),(4,14),
(4,15) [west first]. DFS-LAST model: (7,15),(6,15),(5,15),(4,15)
[south first]. Original walked WEST first (tight-region skin
centroid dx=-14.0 at t=+0.125, dx=-29.7 at t=+0.295, dy=+0.0/+0.1;
hero ended (4,15) score 1.000). DFS-LAST is RULED OUT. But
DFS-FIRST-wins also predicts west-first here, so this case does not
separate Dijkstra from DFS-first.

(2) (8,15) -- THIS RUN. Port (Dijkstra): (7,15),(8,15) [south
first]. DFS-first-wins: (8,14),(8,15) [east first]. The first step
already differs (south vs east), so one mid-walk frame settles it.
Reached via Right then Down (no top-edge Up).

NOTE: the (4,13) destination was abandoned: the original's p1 cursor
cannot move Up from (4,14) to (4,13) -- three Up attempts all left
the ring at (4,14) (score 1.0, camera still (0,312), so it is not a
stale-camera misread). (4,13) is row 13, the topmost visible row, all
cat 0 / cost 1 and in range (cost 4 = MV 4), so the block is a
p1-cursor edge constraint, not terrain/range/camera.

Drive the original to the first battle, select the hero, move the p1
cursor to the destination with per-key cursor verification, then start
a fast capture thread BEFORE sending the walk confirm, so frames
straddle the keypress. The walk is 2-4 steps at ~100ms/step; the
capture loop runs at ~4fps. Analysis (skin-centroid sprite tracking)
is in t17_analyze_orig_path.py.

Output: t17-orig-path/ + path-frames.json.
"""
import json
import sys
import threading
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-orig-path"
OUT.mkdir(parents=True, exist_ok=True)

# p1 cursor path: Right then Down, with the expected cursor tile
# after each key (the first Right also exits UnitTurn).
CURSOR_KEYS = [("Right", (8, 14)), ("Down", (8, 15))]


def move_cursor(bot, bb):
    """Send each cursor key, verify the cursor reached the expected
    tile, retry the key (up to 3 times) if it did not move."""
    for k, want in CURSOR_KEYS:
        for attempt in range(3):
            bot.key(k, 0.6)
            fr = bb.grab("path-cursor.png")
            got = bb.cursor_tile(fr)
            bb.log("cursor key %s attempt %d: got=%s want=%s" %
                   (k, attempt + 1, got, want))
            if got == want:
                break
            time.sleep(0.4)
        else:
            bb.log("FAIL: cursor never reached %s after %s" % (want, k))
            return False
    return True


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 orig path: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    bot.key("space", 1.0)
    fr = bb.grab("path-unitturn.png")
    bb.log("after Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    if not move_cursor(bot, bb):
        bot.stop()
        return 1
    fr = bb.grab("path-p1.png")
    bb.log("p1 cursor=%s state=%s" % (bb.cursor_tile(fr), bb.state(fr)))
    # Fast capture thread, then confirm the walk.
    frames = []
    stop = threading.Event()

    def capture():
        i = 0
        while not stop.is_set():
            t = time.time()
            f = bb.grab("path-burst-%03d.png" % i)
            frames.append((i, t, f))
            i += 1

    th = threading.Thread(target=capture, daemon=True)
    t_key = None
    th.start()
    time.sleep(0.3)
    t_key = time.time()
    bot.key("space", 0.1)
    time.sleep(1.5)
    stop.set()
    th.join(timeout=5)
    fr = bb.grab("path-end.png")
    bb.log("walk end: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    recs = []
    for i, t, f in frames:
        recs.append({"i": i, "t": round(t - t_key, 3), "shape": list(f.shape)})
    with open(OUT / "path-frames.json", "w") as fh:
        json.dump(recs, fh, indent=1)
    bb.log("burst done: %d frames, key at t=0" % len(frames))
    bot.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
