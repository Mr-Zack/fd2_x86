#!/usr/bin/env python3
"""T17-fix: measure the ORIGINAL's p2 item submenu (0x1bbdc).

Drive the original to the first battle, select the hero, Space
(UnitTurn), Right (p1 cursor to (8,14)), Space (walk + p2, item
initially selected), Space (open the item submenu), and capture
frames. Then try Down/Up to move in the submenu, and Space to use
the herb, capturing each step.

Output: t17-orig-itemsub/ frames + events.log
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-orig-itemsub"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 orig itemsub: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    bot.key("space", 1.0)
    fr = bb.grab("itemsub-unitturn.png")
    bb.log("after Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    bot.key("Right", 0.6)
    fr = bb.grab("itemsub-p1.png")
    bb.log("p1 cursor=%s state=%s" % (bb.cursor_tile(fr), bb.state(fr)))
    bot.key("space", 0.5)
    fr = bb.grab("itemsub-p2.png")
    bb.log("after walk: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # p2: item is initially selected (attack/magic disabled). Space
    # opens the item submenu.
    bot.key("space", 1.0)
    fr = bb.grab("itemsub-open.png")
    bb.log("after item Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    time.sleep(0.5)
    bb.grab("itemsub-open2.png")
    # Try moving down in the submenu.
    bot.key("Down", 0.6)
    fr = bb.grab("itemsub-down.png")
    bb.log("after Down: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    bot.key("Up", 0.6)
    fr = bb.grab("itemsub-up.png")
    bb.log("after Up: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # Use the item (Space on the herb).
    bot.key("space", 1.0)
    fr = bb.grab("itemsub-use.png")
    bb.log("after use Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    time.sleep(1.0)
    bb.grab("itemsub-use2.png")
    # Now p2 Esc (used-item branch): should NOT reset/reopen.
    bot.key("Escape", 1.0)
    fr = bb.grab("itemsub-esc.png")
    bb.log("after p2 Esc: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    time.sleep(0.5)
    bb.grab("itemsub-esc2.png")
    bot.stop()
    bb.log("t17 orig itemsub done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
