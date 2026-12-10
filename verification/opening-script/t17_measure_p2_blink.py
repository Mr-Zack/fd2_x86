#!/usr/bin/env python3
"""T17 §8-2: measure the p2 menu icon blink (dual phase) + opening animation.

Run the original to the first battle, move the hero to (8,14), confirm
-> p2 menu opens. Then, for each of the 4 slots (Up=attack, Left=magic,
Right=item, Down=standby), capture two frames ~200 ms apart (blink phase
is ~165 ms, so the pair straddles both phases) and diff them to isolate
the selected-icon variants. Also capture a fast burst right at the menu
opening to check the 4-frame spread animation (REA §6.3).

Output: t17-p2-blink/{frames,events.log}.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-p2-blink"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 p2 blink: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    # Enter movement mode, move to (8,14), confirm -> p2 menu.
    bot.key("space", 1.0)
    bot.key("Right", 0.6)
    bot.key("space", 1.0)
    fr = bb.grab("p2-open.png")
    bb.log("after confirm: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # Fast burst at the menu opening (spread animation, REA §6.3).
    for i in range(12):
        bb.grab("open-burst-%02d.png" % i)
        time.sleep(0.05)
    bb.log("open burst done")
    # For each slot: select it, then capture two frames ~200 ms apart.
    slots = [("Up", "attack"), ("Left", "magic"), ("Right", "item"),
             ("Down", "standby")]
    for key, name in slots:
        bot.key(key, 0.6)
        fr = bb.grab("p2-%s-a.png" % name)
        bb.log("selected %s: state=%s" % (name, bb.state(fr)))
        time.sleep(0.20)
        bb.grab("p2-%s-b.png" % name)
        time.sleep(0.20)
        bb.grab("p2-%s-c.png" % name)
    bb.log("slot captures done")
    bot.stop()
    bb.log("t17 p2 blink done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
