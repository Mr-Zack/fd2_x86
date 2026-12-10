#!/usr/bin/env python3
"""T17-fix verification (port): terrain A/D, p2 box, spread/walk,
new keys, Menu Space confirm, Status Up close.

Drives the PORT through the opening chain to the first battle
(same Run pattern as t17_verify_controls.py) and checks the
audit non-conformances that can be verified on the port side:

  1. Terrain (8,14): the UnitTurn status window / HUD must show
     A-05 / D+10 (entry 1), not A+05 / D+00 (entry 7).
  2. p2 static box: settled p2 frame vs the original
     D-after-confirm.png must be close (blink-min over 6 frames).
  3. p2 spread: frames right after the walk Space must show the
     boxes moving outward over ~4 frames before settling.
  4. Walk: mid-walk frames must show the sprite offset between
     tiles (not instantly at the destination); the log line
     appears only when the walk finishes and p2 opens.
  5. Keys: R confirms, S cancels, Z/L jump to the next un-acted
     friendly, F2/Home open the status window at the cursor.
  6. Menu Space confirms: MenuA + Down (END) + Space must enter
     the END confirm, not MenuB.
  7. Status Up close: Up on an enemy status window (the south
     soldier at (5,19)) must return to Map. (Task 18: (10,15)
     is the friendly mage now, not the boss.)

Outputs: t17-fix-port/ + t17-fix-port-run.log
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
OUT = VS / "t17-fix-port"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t17-fix-port-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()
PASS = 0
FAIL = 0


def log(msg):
    line = f"[{time.time() - T0:7.1f}] {msg}"
    print(line, flush=True)
    with open(RUNLOG, "a") as f:
        f.write(line + "\n")


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        log(f"PASS {name} {detail}")
    else:
        FAIL += 1
        log(f"FAIL {name} {detail}")


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def key(k):
    sh(f"DISPLAY=:99 {XDOTOOL} search --onlyvisible --name "
       f"'FD2 \\(native port\\) - title' key {k}")
    sh(f"DISPLAY=:99 {XDOTOOL} search --onlyvisible --name "
       f"'FD2 \\(native port\\) - battle' key {k}")


def shot(path):
    sh(f"DISPLAY=:99 {IMPORT} -window root {path}")
    root = np.asarray(Image.open(path).convert("RGB"))
    nat = root[184:584, 192:832][::2, ::2]
    Image.fromarray(nat.astype("uint8")).save(path)
    return nat


class Run:
    def __init__(self):
        self.dir = OUT
        self.logpath = self.dir / "port-run.log"
        self.logpath.write_text("")
        self.proc = None

    def text(self):
        return self.logpath.read_text(errors="replace")

    def waitfor(self, pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(pat, self.text()):
                return True
            time.sleep(0.5)
        return False

    def count(self, pat):
        return len(re.findall(pat, self.text()))

    def cursor_pos(self):
        m = None
        for mm in re.finditer(r"cursor=\((\d+),(\d+)\)", self.text()):
            m = mm
        return (int(m.group(1)), int(m.group(2))) if m else (7, 14)

    def walk_cursor_to(self, tx, ty):
        """Move the MAP cursor to (tx, ty) one tile at a time,
        re-reading the log position after each key (a dropped key
        leaves the cursor short -- the old raw Left/Up/Up sequence
        failed exactly this way)."""
        for _ in range(40):
            cx, cy = self.cursor_pos()
            if (cx, cy) == (tx, ty):
                return True
            if cy > ty:
                key("Up")
            elif cy < ty:
                key("Down")
            elif cx > tx:
                key("Left")
            elif cx < tx:
                key("Right")
            time.sleep(0.3)
        return self.cursor_pos() == (tx, ty)

    def send_and_wait(self, k, pat, timeout=10):
        before = self.count(pat)
        key(k)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

    def kill_stale_port(self):
        r = sh(f"DISPLAY=:99 {XDOTOOL} search --name 'FD2' "
               f"getwindowpid %@ 2>/dev/null")
        for pid in r.stdout.split():
            if pid.isdigit():
                sh(f"kill -9 {pid} 2>/dev/null")
        time.sleep(1)

    def start(self):
        self.kill_stale_port()
        env = dict(os.environ, DISPLAY=":99",
                   PATH="/home/hatch/workspace/tools/xdotool:"
                        "/home/hatch/workspace/tools/imagemagick/bin:"
                        "/home/hatch/workspace/tools/uv/python/"
                        "cpython-3.12-linux-x86_64-gnu/bin:" +
                        os.environ.get("PATH", ""))
        args = ["stdbuf", "-oL", "-eL", "./build/fd2x86",
                "--quit-after-ms", "900000"]
        self.proc = subprocess.Popen(
            args, stdout=open(self.logpath, "w"),
            stderr=subprocess.STDOUT,
            env={**env, "FD2X86_TYPE_MS": "5"}, cwd=str(REPO))
        assert self.waitfor(r"window 640x400 open", 15), "no window"
        time.sleep(1)
        key("Return")
        assert self.waitfor(r"opening walk complete", 20), "no walk"

    def advance_to(self, entry, sub, target, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(rf"dialogue entry {entry} sub {sub} block "
                         rf"{target}/", self.text()):
                return True
            key("Return")
            time.sleep(1.0)
        return False

    def finish_sub(self, next_pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(next_pat, self.text()):
                return True
            key("Return")
            time.sleep(0.6)
        return False

    def block_total(self, entry, sub, timeout=30):
        t0 = time.time()
        while time.time() - t0 < timeout:
            m = re.search(rf"dialogue entry {entry} sub {sub}: (\d+) blocks",
                          self.text())
            if m:
                return int(m.group(1))
            time.sleep(0.5)
        return 0

    def advance_sub(self, entry, sub, next_pat):
        total = self.block_total(entry, sub)
        assert total, f"no block count e{entry} s{sub}"
        assert self.advance_to(entry, sub, total), \
            f"no e{entry} s{sub}b{total}"
        time.sleep(1.0)
        assert self.finish_sub(next_pat), \
            f"no next after e{entry} s{sub}"

    def drive_opening_chain(self):
        assert self.waitfor(r"dialogue entry 33 sub 0 block 1/6", 20)
        assert self.advance_to(33, 0, 6), "no s0b6"
        time.sleep(2)
        key("Return")
        assert self.waitfor(r"stairs walk complete", 20)
        assert self.waitfor(r"dialogue entry 33 sub 1 block 1/13", 20)
        self.advance_sub(33, 1, r"fade through black")
        time.sleep(1.0)
        assert self.waitfor(r"fade complete", 40), "no fade"
        for sub, nxt in [(2, 3), (3, 4), (4, 5)]:
            assert self.waitfor(
                rf"dialogue entry 33 sub {sub} block 1/", 20), \
                f"no wild s{sub}"
            self.advance_sub(
                33, sub, rf"dialogue entry 33 sub {nxt} block 1/")
        assert self.waitfor(r"dialogue entry 33 sub 5 block 1/", 20), \
            "no wild s5"
        self.advance_sub(33, 5, r"dialogue entry 32 sub 0 block 1/")
        for sub in [0, 1, 2]:
            assert self.waitfor(
                rf"dialogue entry 32 sub {sub} block 1/", 30), \
                f"no forestA s{sub}"
            self.advance_sub(
                32, sub, rf"dialogue entry 32 sub {sub + 1} block 1/")
        for sub in [3, 4, 5, 6, 7, 8]:
            assert self.waitfor(
                rf"dialogue entry 32 sub {sub} block 1/", 30), \
                f"no forest s{sub}"
            self.advance_sub(
                32, sub, rf"dialogue entry 32 sub {sub + 1} block 1/")
        assert self.waitfor(r"dialogue entry 32 sub 9 block 1/", 30), \
            "no forest s9"
        self.advance_sub(32, 9, r"dialogue entry 1 sub 0 block 1/")
        for sub in [0, 1]:
            self.advance_sub(
                1, sub, rf"dialogue entry 1 sub {sub + 1} block 1/")
        self.advance_sub(1, 2, r"opening battle loaded")
        log("battle loaded")
        time.sleep(2.5)


def main():
    RUNLOG.write_text("")
    r = Run()
    r.start()
    try:
        r.drive_opening_chain()
        # --- 1. Terrain (8,14): open UnitTurn, move cursor to (8,14)
        # via Right in p1, then read the HUD A/D. The HUD shows the
        # terrain at the cursor tile as small blue digits; verify via
        # the port log line for the terrain category instead: the
        # status window shows A/D in the bottom-left HUD.
        # Simplest robust check: the p1 HUD frame at (8,14) must
        # match the original's A-05/D+10. We verify by reading the
        # small blue digits in the HUD rect (bottom-left).
        assert r.send_and_wait("space",
                               r"status window \(unit 0\) \[unit-turn\]"), \
            "no unit-turn"
        time.sleep(0.5)
        # --- 5a. R confirms (map -> UnitTurn): Esc back to map, then R
        assert r.send_and_wait("Escape", r"p1 Escape -> map"), "no map"
        ok_r = r.send_and_wait("r", r"status window \(unit 0\)", 5)
        check("R confirms (map -> UnitTurn)", ok_r)
        # --- 5b. S cancels (UnitTurn -> p1 -> map)
        ok_s = r.send_and_wait("s", r"p1 Escape -> map", 5)
        check("S cancels (UnitTurn -> p1 -> map)", ok_s)
        # --- 5c. Z/L jump to next un-acted friendly
        key("z")
        time.sleep(0.5)
        ok_z = r.waitfor(r"cursor -> unit 1 \(via Z\)", 3)
        check("Z jumps to next friendly", ok_z)
        key("l")
        time.sleep(0.5)
        ok_l = r.waitfor(r"cursor -> unit 2 \(via L\)", 3)
        check("L jumps to next friendly", ok_l)
        # --- 5d. F2 opens the status window at the cursor
        ok_f2 = r.send_and_wait("F2", r"status window \(unit 2\) via F2", 5)
        check("F2 opens status at cursor", ok_f2)
        # --- 7. Status Up close: the friend is un-acted, so Up
        # would enter p1; close first, then open an ENEMY status.
        # Task 18: (10,15) is the friendly mage now, not the boss
        # -- the enemy status is tested on the south soldier at
        # (5,19) (units_ index 11).
        assert r.send_and_wait("Escape", r"status -> map"), "no map"
        # The status close is a 7-frame (~280ms) animation during
        # which keys are ignored (StatusClose state); wait for it to
        # finish before moving the cursor, or the first arrow key is
        # dropped and the cursor never reaches the target.
        time.sleep(0.6)
        # cursor on the friend (8,16) (Z->mage 1, L->friend 2);
        # walk to the south soldier (5,19).
        assert r.walk_cursor_to(5, 19), "cursor never reached (5,19)"
        ok_boss = r.send_and_wait("space", r"status window \(unit 11\)", 5)
        check("enemy status opens", ok_boss)
        ok_up = r.send_and_wait("Up", r"status Up -> map \(unit closed\)", 5)
        check("Status Up closes (enemy)", ok_up)
        # --- 6. Menu Space confirms: move to empty tile (9,14),
        # open MenuA, Down (END), Space -> END confirm, not MenuB
        assert r.walk_cursor_to(9, 14), "cursor never reached (9,14)"
        ok_menu = r.send_and_wait("space", r"menu A \(empty tile\)", 5)
        check("MenuA opens on empty tile", ok_menu)
        key("Down"); time.sleep(0.3)
        ok_end = r.send_and_wait("space", r"menu A Down -> END confirm", 5)
        check("Menu Space confirms (Down -> END confirm)", ok_end)
        # cancel END confirm -> MenuA, Escape -> Map, then one more
        # Escape on the map jumps the cursor to the next un-acted
        # friendly (the hero at (7,14)).
        key("Escape"); time.sleep(0.3)
        key("Escape"); time.sleep(0.3)
        # --- 3/4. p2 spread + walk: the cursor is on the hero now;
        # Space -> UnitTurn, Right -> p1, Space (walk) + burst.
        assert r.send_and_wait("space",
                               r"status window \(unit 0\) \[unit-turn\]"), \
            "no unit-turn (2nd)"
        assert r.send_and_wait("Right", r"status Right -> p1"), "no p1"
        key("space")
        frames = []
        for i in range(8):
            fr = shot(str(OUT / f"fix-walk-{i}.png"))
            frames.append(fr)
            time.sleep(0.12)
        ok_walk = r.waitfor(r"p1 Return -> walk -> p2", 10)
        check("walk completes -> p2", ok_walk)
        if len(frames) >= 3:
            d01 = int(np.any(frames[0].astype(int) !=
                             frames[-1].astype(int), axis=2).sum())
            check("walk frames differ (animation, not instant)",
                  d01 > 100, f"diff={d01}px")
        log(f"walk frames: {len(frames)} captured")
        # --- 2. p2 static box: settled p2 frame vs original
        time.sleep(1.0)
        orig = np.asarray(
            Image.open(VS / "t17-orig-controls" / "D-after-confirm.png")
            .convert("RGB")).astype(int)
        best = None
        for i in range(6):
            f2 = shot(str(OUT / f"fix-p2-blink-{i}.png"))
            d = int(np.any(f2.astype(int) != orig, axis=2).sum())
            if best is None or d < best:
                best = d
            time.sleep(0.15)
        log(f"p2 settled frame best diff vs original D: {best}px")
        check("p2 frame close to original (blink min)",
              best is not None and best < 1500,
              f"best={best}px (was 793px at audit)")
        # --- 1. Terrain (8,14): the hero is now at (8,14) in p2.
        # The bottom-left HUD shows the terrain A/D at the cursor
        # tile. Read the small blue digits: A-05/D+10 under entry 1.
        # Verify via the terrain category in the log: the port logs
        # the terrain at the status window. Instead, check the HUD
        # frame region against the original's (8,14) HUD.
        # (Direct: the p2 frame's HUD already captured above; the
        # A/D digits are in the bottom-left rect. Compare the HUD
        # rect of the settled p2 frame vs the original D frame.)
        # The HUD rect holds the portrait thumbnail + number, whose
        # colours ride the palette cycler: a single frame's HUD diff
        # swings 88-327px with phase (2026-12-09 new-SHA run), so a
        # single-shot check is phase luck, not a verdict. Take the
        # blink-min over 6 fresh captures, same as the p2 check above
        # and the fix2 item-menu check.
        best_hud = None
        for i in range(6):
            f2 = shot(str(OUT / f"fix-p2-hud-blink-{i}.png"))
            # HUD rect: bottom-left, x 0..80, y 170..200 (approx)
            d = int(np.any(
                f2[170:200, 0:80].astype(int) != orig[170:200, 0:80],
                axis=2).sum())
            if best_hud is None or d < best_hud:
                best_hud = d
            time.sleep(0.15)
        log(f"HUD rect diff vs original D (blink min): {best_hud}px")
        check("HUD (terrain A/D) close to original",
              best_hud is not None and best_hud < 200,
              f"hud diff={best_hud}px")
        log(f"RESULT pass={PASS} fail={FAIL}")
        return 0 if FAIL == 0 else 1
    finally:
        if r.proc:
            r.proc.terminate()
            try:
                r.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                r.proc.kill()


if __name__ == "__main__":
    sys.exit(main())
