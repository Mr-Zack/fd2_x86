#!/usr/bin/env python3
"""T18 fix verification: mage UnitTurn MP bar is yellow-green (audit NC-1).

Fix: src/battle.cpp UnitTurn MP>0 bar drawUnitBar(39, fillLen, 37, 35, 35)
(red, the empty-slot colour) -> drawUnitBar(39, fillLen, 165, 157, 155):
top/track 155 (142,182,20), body 157 (101,150,12), bottom/edge 165
(52,101,12) -- the same three DAC indices the independent status
window already uses for its MP bar, measured from the original frame.

Checks (native 320x200 frames, MP bar rect x29..132, y40..44):
  1. Mage (10,15) Space -> UnitTurn: MP bar region blink-min diff vs
     the original t18-orig-north/cls9-after-space.png == 0px.
  2. Hero (7,14) Space -> UnitTurn: empty MP slot still red
     (main colour (142,0,0)), i.e. the fix did not touch the maxMp==0 path.
  3. Mage F2 independent status window: MP bar yellow-green
     (main colour (101,150,12) in the body rows).

Outputs: t18-mpbar-fix/ + t18-mpbar-fix-run.log
"""
import os
import re
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "/home/hatch/workspace/goals/fd2-4/hidden_files/audit-t18")
from audit_t18_controls import Run, key, shot, log  # noqa: E402

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
OUT = VS / "t18-mpbar-fix"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t18-mpbar-fix-run.log"
RUNLOG.write_text("")
ORIG = VS / "t18-orig-north" / "cls9-after-space.png"
T0 = time.time()
PASS = 0
FAIL = 0


def log2(msg):
    line = f"[{time.time() - T0:7.1f}] {msg}"
    print(line, flush=True)
    with open(RUNLOG, "a") as f:
        f.write(line + "\n")


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        log2(f"PASS {name} {detail}")
    else:
        FAIL += 1
        log2(f"FAIL {name} {detail}")


def walk_cursor_to(r, tx, ty):
    for _ in range(60):
        cx, cy = r.cursor_pos()
        if (cx, cy) == (tx, ty):
            return True
        if cy > ty:
            key("Up")
        elif cy < ty:
            key("Down")
        elif cx > tx:
            key("Left")
        else:
            key("Right")
        time.sleep(0.35)
    return r.cursor_pos() == (tx, ty)


def mpbar_diff(frame, orig):
    """Diff of the MP bar fill rows (x29..132, y40..44) vs the original."""
    a = frame[40:45, 29:133].astype(int)
    b = orig[40:45, 29:133].astype(int)
    return int(np.any(a != b, axis=2).sum())


def row_main(frame, y):
    import collections
    row = [tuple(frame[y, x]) for x in range(29, 133)]
    return collections.Counter(row).most_common(1)[0][0]


def main():
    orig = np.asarray(Image.open(ORIG).convert("RGB"))
    log2(f"orig MP bar rows: " +
         ", ".join(f"y{y}={row_main(orig, y)}" for y in range(40, 45)))
    r = Run()
    r.start()
    r.drive_opening_chain()

    # 1. Mage UnitTurn MP bar vs original (blink-min over 6 frames).
    assert walk_cursor_to(r, 10, 15), f"cursor to mage failed: {r.cursor_pos()}"
    assert r.send_and_wait("space", r"status window \(unit 1\) \[unit-turn\]"), \
        "no unit-turn after Space on mage"
    time.sleep(0.5)
    diffs = []
    for i in range(6):
        fr = shot(str(OUT / f"mage-unitturn-{i}.png"))
        diffs.append(mpbar_diff(fr, orig))
        log2(f"mage frame {i}: MP bar diff {diffs[-1]}px, "
             f"rows " + ", ".join(f"y{y}={row_main(fr, y)}" for y in range(40, 45)))
        time.sleep(0.2)
    check("1 mage UnitTurn MP bar blink-min 0px vs original",
          min(diffs) == 0, f"diffs={diffs}")

    # Back to map: Esc in UnitTurn -> p1 -> Map.
    assert r.send_and_wait("Escape", r"p1 Escape -> map"), "no map after Esc"
    time.sleep(0.5)

    # 2. Hero empty MP slot still red.
    assert walk_cursor_to(r, 7, 14), f"cursor to hero failed: {r.cursor_pos()}"
    assert r.send_and_wait("space", r"status window \(unit 0\) \[unit-turn\]"), \
        "no unit-turn after Space on hero"
    time.sleep(0.5)
    fr = shot(str(OUT / "hero-unitturn.png"))
    hero_orig = np.asarray(
        Image.open(VS / "t17-orig-controls" / "A-after-space.png")
        .convert("RGB"))
    hero_rows = [row_main(fr, y) for y in range(40, 45)]
    log2(f"hero MP bar rows: {hero_rows}")
    hd = int(np.any(
        fr[39:47, 29:133].astype(int) !=
        hero_orig[39:47, 29:133].astype(int), axis=2).sum())
    check("2 hero empty MP slot still red (0px vs orig hero frame)",
          hd == 0, f"MP bar rect diff {hd}px, rows={hero_rows}")

    # Back to map, then F2 independent status window on the mage.
    assert r.send_and_wait("Escape", r"p1 Escape -> map"), "no map after Esc 2"
    time.sleep(0.5)
    assert walk_cursor_to(r, 10, 15), f"cursor to mage 2 failed: {r.cursor_pos()}"
    key("F2")
    time.sleep(0.8)
    fr = shot(str(OUT / "mage-status-f2.png"))
    # Independent status window: bar at x180..284, y39..45; body rows y41..43.
    import collections
    body = [tuple(fr[y, x]) for y in range(41, 44) for x in range(182, 283)]
    main_col = collections.Counter(body).most_common(1)[0][0]
    log2(f"mage F2 MP bar body main colour: {main_col}")
    check("3 mage F2 status window MP bar yellow-green",
          main_col == (101, 150, 12), f"main={main_col}")

    log2(f"RESULTS: pass={PASS} fail={FAIL}")
    print(f"RESULTS: pass={PASS} fail={FAIL}", flush=True)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
