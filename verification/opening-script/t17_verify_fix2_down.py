#!/usr/bin/env python3
"""Re-check the item-menu DOWN frame with a blink-min: the fix2 driver
took a single down frame (full-frame diff 2768px vs the original) and
failed it, but the four boxes themselves differ by only 32px -- the
rest is map background shimmer / idle-sprite phase. Capture 6 down
frames and take the min full-frame diff and the box-only diff vs
t17-orig-itemsub/itemsub-down.png.
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import t17_verify_fix2_port as base

OUT = base.OUT
VS = base.VS


def main():
    base.RUNLOG.write_text("")
    r = base.Run()
    r.start()
    try:
        r.drive_opening_chain()
        assert r.send_and_wait("space",
                               r"status window \(unit 0\) \[unit-turn\]"), \
            "no unit-turn"
        assert r.send_and_wait("Right", r"status Right -> p1"), "no p1"
        key = base.key
        key("space")
        assert r.waitfor(r"p1 Return -> walk -> p2", 10), "no p2"
        time.sleep(0.8)
        assert r.send_and_wait("space", r"p2 item -> item menu", 5), \
            "no item menu"
        time.sleep(0.8)
        assert r.send_and_wait("Down", r"item menu dir Down", 5), \
            "no down"
        time.sleep(0.3)
        orig = np.asarray(
            Image.open(VS / "t17-orig-itemsub" / "itemsub-down.png")
            .convert("RGB")).astype(int)
        best_full, best_box = None, None
        for i in range(6):
            f = base.shot(str(OUT / f"fix2-down-min-{i}.png"))
            full = base.framediff(f, orig)
            box = int(np.any(
                f[8:72, 172:244].astype(int) != orig[8:72, 172:244],
                axis=2).sum())
            base.log(f"down frame {i}: full={full}px box-area={box}px")
            best_full = full if best_full is None else min(best_full, full)
            best_box = box if best_box is None else min(best_box, box)
            time.sleep(0.15)
        base.log(f"down blink-min: full={best_full}px box-area={best_box}px")
        base.check("item menu down frame (blink-min, full)",
                   best_full is not None and best_full < 1500,
                   f"best={best_full}px")
        base.check("item menu down boxes (blink-min)",
                   best_box is not None and best_box < 100,
                   f"best={best_box}px")
        base.log(f"RESULT pass={base.PASS} fail={base.FAIL}")
        return 0 if base.FAIL == 0 else 1
    finally:
        if r.proc:
            r.proc.terminate()
            try:
                r.proc.wait(timeout=5)
            except Exception:
                r.proc.kill()


if __name__ == "__main__":
    sys.exit(main())
