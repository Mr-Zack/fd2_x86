#!/usr/bin/env python3
"""Extract the hero sprite template from the PORT (same sprite data and
palette as the original). Drive the port to the first battle, capture
the Map-state frame (hero at (7,14)), walk the hero to (8,14), capture
again. The diff of tile (7,14) between the two frames is the sprite
(no blob in Map state, terrain static). Save the sprite mask and its
pixel colours for template-matching the original's walk frames.
"""
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import t17_verify_fix2_port as base

OUT = base.OUT


def main():
    base.RUNLOG.write_text("")
    r = base.Run()
    r.start()
    try:
        r.drive_opening_chain()
        time.sleep(0.5)
        a = base.shot(str(OUT / "sprite-hero-a.png"))
        assert r.send_and_wait("space",
                               r"status window \(unit 0\) \[unit-turn\]"), \
            "no unit-turn"
        assert r.send_and_wait("Right", r"status Right -> p1"), "no p1"
        base.key("space")
        assert r.waitfor(r"p1 Return -> walk -> p2", 10), "no p2"
        time.sleep(1.0)
        # Do NOT Escape: p2 Esc restores the unit to its origin (7,14).
        # Standby (Down + Space) ends the hero's turn in place at (8,14)
        # and returns to the bare Map state, so tile (7,14) shows terrain.
        assert r.send_and_wait("Down", r"p2 dir Down", 5), "no standby"
        base.key("space")
        assert r.waitfor(r"p2 standby -> map", 10), "no standby confirm"
        time.sleep(0.5)
        b = base.shot(str(OUT / "sprite-hero-b.png"))
        # tile (7,14): x 172..196, y 28..52 (native 320x200)
        d = np.any(a[28:52, 172:196].astype(int) !=
                   b[28:52, 172:196].astype(int), axis=2)
        mask = d
        colors = a[28:52, 172:196][mask]
        base.log(f"sprite pixels in tile (7,14): {int(mask.sum())}/576")
        np.save(str(OUT / "sprite-hero-mask.npy"), mask)
        np.save(str(OUT / "sprite-hero-colors.npy"), colors)
        # also save the mask as an image for inspection
        Image.fromarray((mask * 255).astype("uint8")).save(
            str(OUT / "sprite-hero-mask.png"))
        base.log("sprite template saved")
        return 0
    finally:
        if r.proc:
            r.proc.terminate()
            try:
                r.proc.wait(timeout=5)
            except Exception:
                r.proc.kill()


if __name__ == "__main__":
    sys.exit(main())
