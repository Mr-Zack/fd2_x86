#!/usr/bin/env python3
"""T17-fix: measure the ORIGINAL's walk animation (path + per-step timing).

Drive the original to the first battle, select the hero, move the p1
cursor to (10,14) (3 tiles right), confirm, and capture native frames
as fast as possible during the walk. Track the hero sprite's screen
position over time (template-match the hero icon) to reconstruct the
walk path and the per-tile step duration.

Output: t17-orig-walk/ + walk-result.json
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
OUT = BASE / "t17-orig-walk"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 orig walk: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    # Select the hero (already the cursor), Space -> UnitTurn.
    bot.key("space", 1.0)
    fr = bb.grab("walk-unitturn.png")
    bb.log("after Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # Move the p1 cursor 3 right to (10,14). The first key exits
    # UnitTurn into p1 (peek); the next keys move the cursor.
    for k in ("Right", "Right", "Right"):
        bot.key(k, 0.6)
    fr = bb.grab("walk-p1.png")
    bb.log("p1 cursor=%s state=%s" % (bb.cursor_tile(fr), bb.state(fr)))
    # Confirm: hero walks (7,14) -> (10,14). Capture fast during walk.
    t0 = time.time()
    bot.key("space", 0.15)
    times = []
    i = 0
    while time.time() - t0 < 6.0:
        bb.grab("walk-%03d.png" % i)
        times.append(time.time() - t0)
        i += 1
        time.sleep(0.05)
    fr = bb.grab("walk-end.png")
    bb.log("walk end: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    with open(OUT / "times.log", "w") as f:
        for t in times:
            f.write("%.3f\n" % t)
    bb.log("walk burst done: %d frames" % i)
    bot.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
