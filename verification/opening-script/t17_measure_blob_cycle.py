#!/usr/bin/env python3
"""T17 §8-1: measure the original's blob remap cycle at high frequency.

Run the original to the first battle, press Space (0x18b84 status-display
state: map + blob + status window, waits for a key), then capture native
frames as fast as possible for ~15 s. The blob remap cycle is 20 frames
at ~110 ms/frame (~2.2 s/cycle) per REA §3.3; the A-burst (~0.35 s/frame)
only showed one step, so this run resolves the cycle.

Output: t17-blob-cycle/frame-XXXX.png (native 320x200) + times.log
(timestamps of each capture, seconds since burst start).
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-blob-cycle"
OUT.mkdir(parents=True, exist_ok=True)


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 blob cycle: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached")
    bot = bb.bot
    bot.key("space", 1.0)
    fr = bb.grab("cycle-start.png")
    bb.log("after Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # Burst: grab as fast as possible for 15 s.
    t0 = time.time()
    times = []
    i = 0
    while time.time() - t0 < 15.0:
        bb.grab("frame-%04d.png" % i)
        times.append(time.time() - t0)
        i += 1
    with open(OUT / "times.log", "w") as f:
        for t in times:
            f.write("%.3f\n" % t)
    bb.log("burst done: %d frames in %.1fs" % (i, time.time() - t0))
    bot.stop()
    bb.log("t17 blob cycle done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
