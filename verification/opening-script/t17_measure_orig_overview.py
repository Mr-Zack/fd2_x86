#!/usr/bin/env python3
"""T17-fix: measure the ORIGINAL's F1/PgUp full-map overview (0x2000a)
and the independent status window's 7-frame close animation.

Drive the original to the first battle, then:
 A. F1 -> capture a burst (zoom-in + overview + unit dots), then
    press Space to close and capture the zoom-back burst.
 B. Space on the boss (10,15) -> status window; press Down (any key
    closes) and capture a rapid burst to catch the 7-frame close
    animation.

Output: t17-orig-overview/ frames + events.log
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-orig-overview"
OUT.mkdir(parents=True, exist_ok=True)


def burst(bb, prefix, n, delay=0.12):
    for i in range(n):
        bb.grab("%s-%02d.png" % (prefix, i))
        time.sleep(delay)


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 orig overview: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    # --- A. F1 overview ---
    bot.key("F1", 0.5)
    bb.log("F1 pressed")
    burst(bb, "ov-open", 12, 0.15)
    bb.log("overview burst done")
    bot.key("space", 0.3)
    bb.log("Space pressed (close overview)")
    burst(bb, "ov-close", 12, 0.15)
    bb.log("overview close burst done")
    # --- B. status window close animation ---
    # Move the cursor to the boss (10,15): from (7,14) Right x3, Down x1.
    for _ in range(3):
        bot.key("Right", 0.3)
    bot.key("Down", 0.3)
    fr = bb.grab("status-before.png")
    bb.log("cursor=%s state=%s" % (bb.cursor_tile(fr), bb.state(fr)))
    bot.key("space", 0.8)
    fr = bb.grab("status-open.png")
    bb.log("status open: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    bot.key("Down", 0.1)
    bb.log("Down pressed (close status)")
    burst(bb, "status-close", 12, 0.12)
    bb.log("status close burst done")
    bot.stop()
    bb.log("t17 orig overview done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
