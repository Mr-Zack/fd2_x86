#!/usr/bin/env python3
"""T18 NC-2 fix verification: small blue digit "8" (kBattle_b8 row 3 col 5).

Fix: src/battle_font.inc kBattle_b8[3*6+5] 233 -> 74.
War-report verification (done before the fix): the original war report
frame (f7E-menu-space-ret.png, native crop [201:601,192:832]) shows
(40,69,138) = palette 74 at the "8" row 3 col 5 pixel (181,179), and
the number-box background is also 74 -- so the shared glyph may be
changed directly and the war report rendering is unchanged by it.
The status window proves the 74 is ink (its background is 73).

Checks (native 320x200 frames):
  1. Mage UnitTurn FULL status window (x9..156, y9..50) blink-min
     diff vs the original t18-orig-north/cls9-after-space.png == 0px
     (NC-2: the two "8" pixels now present).
  2. Mage UnitTurn MP bar region (x29..132, y40..44) still 0px (NC-1
     not regressed).
  3. Hero UnitTurn full window vs t17-orig-controls/A-after-space.png
     blink-min 0px (no "8" in 042/000, but confirms no collateral).
  4. War report (script mode, --battle-sequence war-report): the
     dumped step-08 frame vs the original f7E-menu-space-ret.png
     (strict crop) diff <= 178 (the accept_f7 threshold; the change
     is a no-op there, so expect the same diff as before the fix).

Outputs: t18-digit8-fix/ + t18-digit8-fix-run.log
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "/home/hatch/workspace/goals/fd2-4/hidden_files/audit-t18")
from audit_t18_controls import Run, key, shot  # noqa: E402

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
OUT = VS / "t18-digit8-fix"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t18-digit8-fix-run.log"
RUNLOG.write_text("")
ORIG_MAGE = VS / "t18-orig-north" / "cls9-after-space.png"
ORIG_HERO = VS / "t17-orig-controls" / "A-after-space.png"
ORIG_WAR = REPO / "verification" / "f7-battle" / "f7E-menu-space-ret.png"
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


def win_diff(frame, orig):
    a = frame[9:51, 9:157].astype(int)
    b = orig[9:51, 9:157].astype(int)
    return int(np.any(a != b, axis=2).sum())


def mpbar_diff(frame, orig):
    a = frame[40:45, 29:133].astype(int)
    b = orig[40:45, 29:133].astype(int)
    return int(np.any(a != b, axis=2).sum())


def main():
    orig_mage = np.asarray(Image.open(ORIG_MAGE).convert("RGB"))
    orig_hero = np.asarray(Image.open(ORIG_HERO).convert("RGB"))
    r = Run()
    r.start()
    r.drive_opening_chain()

    # 1+2. Mage UnitTurn: full window + MP bar, blink-min over 6 frames.
    assert walk_cursor_to(r, 10, 15), f"cursor to mage failed: {r.cursor_pos()}"
    assert r.send_and_wait("space", r"status window \(unit 1\) \[unit-turn\]"), \
        "no unit-turn after Space on mage"
    time.sleep(0.5)
    wdiffs, mdiffs = [], []
    for i in range(6):
        fr = shot(str(OUT / f"mage-unitturn-{i}.png"))
        wdiffs.append(win_diff(fr, orig_mage))
        mdiffs.append(mpbar_diff(fr, orig_mage))
        time.sleep(0.2)
    log2(f"mage full-window diffs={wdiffs}, MP bar diffs={mdiffs}")
    check("1 mage UnitTurn full window blink-min 0px vs original",
          min(wdiffs) == 0, f"diffs={wdiffs}")
    check("2 mage UnitTurn MP bar still 0px (NC-1 not regressed)",
          min(mdiffs) == 0, f"diffs={mdiffs}")

    # Back to map, then hero.
    assert r.send_and_wait("Escape", r"p1 Escape -> map"), "no map after Esc"
    time.sleep(0.5)
    assert walk_cursor_to(r, 7, 14), f"cursor to hero failed: {r.cursor_pos()}"
    assert r.send_and_wait("space", r"status window \(unit 0\) \[unit-turn\]"), \
        "no unit-turn after Space on hero"
    time.sleep(0.5)
    wdiffs = []
    for i in range(4):
        fr = shot(str(OUT / f"hero-unitturn-{i}.png"))
        wdiffs.append(win_diff(fr, orig_hero))
        time.sleep(0.2)
    log2(f"hero full-window diffs={wdiffs}")
    check("3 hero UnitTurn full window blink-min 0px vs original",
          min(wdiffs) == 0, f"diffs={wdiffs}")

    # 4. War report (script mode, same sequence/threshold as accept_f7).
    d = OUT / "war-report"
    d.mkdir(parents=True, exist_ok=True)
    binp = REPO / "build" / "fd2x86"
    res = subprocess.run(
        [str(binp), "--map", "3", "--sprites", "--battle",
         "--battle-sequence",
         "Return,Down,Return,Return,Return,Return,Space,Return",
         "--sprite-phase", "0", "--dump-steps", str(d), "--no-window"],
        capture_output=True, text=True, cwd=str(REPO))
    assert res.returncode == 0, res.stderr[-500:]
    with open(d / "step-08.ppm", "rb") as f:
        assert f.readline().strip() == b"P6"
        w, h = map(int, f.readline().split())
        assert int(f.readline().strip()) == 255
        pf = np.frombuffer(f.read(), dtype=np.uint8).reshape(h, w, 3).astype(int)
    rf = np.asarray(Image.open(ORIG_WAR).convert("RGB")).astype(int)
    rf = rf[201:601, 192:832][::2, ::2]
    diff = int(np.any(pf != rf, axis=2).sum())
    log2(f"war report frame diff vs original: {diff}px (threshold 178)")
    check("4 war report frame vs original (threshold 178)",
          diff <= 178, f"diff={diff}px")

    log2(f"RESULTS: pass={PASS} fail={FAIL}")
    print(f"RESULTS: pass={PASS} fail={FAIL}", flush=True)
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
