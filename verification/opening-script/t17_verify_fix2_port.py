#!/usr/bin/env python3
"""T17-fix verification (port), new states: item submenu, item picker,
overview, status close animation.

Drives the PORT through the opening chain to the first battle (same Run
pattern as t17_verify_fix_port.py) and checks:

  1. F1 -> overview (log), overview frame vs the original
     t17-orig-overview/ov-open-00.png (96x96 rect at (112,52));
     any key closes back to the map.
  2. Home -> status window at the cursor.
  3. p2 item -> item menu (log); settled item-menu frame vs the
     original t17-orig-itemsub/itemsub-open.png.
  4. Item menu Down -> DISCARD (log) vs itemsub-down.png;
     Up -> USE vs itemsub-up.png.
  5. Item menu Space (USE) -> picker (log); picker frame vs the
     original t17-orig-itemsub/itemsub-use.png.
  6. Picker Down/Up move the selection (log); Esc -> item menu;
     item menu Esc -> p2; p2 Esc -> unit turn (reopen).
  7. Status close: enemy status (south soldier (5,19)),
     Down -> "status -> map", the StatusClose state runs
     7 frames and returns to Map. (Task 18: (10,15) is the
     friendly mage now, not the boss.)

Outputs: t17-fix2-port/ + t17-fix2-port-run.log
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
OUT = VS / "t17-fix2-port"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t17-fix2-port-run.log"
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


def framediff(a, b):
    return int(np.any(a.astype(int) != b.astype(int), axis=2).sum())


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
        re-reading the log position after each key."""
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
        # --- 1. F1 -> overview
        ok_f1 = r.send_and_wait("F1", r"F1 -> overview", 5)
        check("F1 opens overview", ok_f1)
        time.sleep(0.5)
        orig_ov = np.asarray(
            Image.open(VS / "t17-orig-overview" / "ov-open-00.png")
            .convert("RGB")).astype(int)
        f_ov = shot(str(OUT / "fix2-overview.png"))
        # overview rect 96x96 at (112,52); dots blink, so allow
        # a generous threshold and report the number.
        ov_diff = framediff(f_ov[52:148, 112:208],
                            orig_ov[52:148, 112:208])
        log(f"overview rect diff vs original ov-open-00: {ov_diff}px")
        check("overview rect close to original",
              ov_diff < 3000, f"diff={ov_diff}px")
        ok_ov_close = r.send_and_wait("space", r"overview -> map", 5)
        check("overview closes on any key", ok_ov_close)
        # --- 2. Home -> status window at the cursor (hero)
        ok_home = r.send_and_wait("Home", r"status window \(unit 0\) via Home", 5)
        check("Home opens status at cursor", ok_home)
        assert r.send_and_wait("Escape", r"status -> map"), "no map"
        time.sleep(0.6)  # let the 7-frame close animation finish
        # --- 3. p2 item menu: Space -> UnitTurn, Right -> p1,
        # Space (walk to (8,14)) -> p2, Space (item) -> item menu
        assert r.send_and_wait("space",
                               r"status window \(unit 0\) \[unit-turn\]"), \
            "no unit-turn"
        assert r.send_and_wait("Right", r"status Right -> p1"), "no p1"
        key("space")
        assert r.waitfor(r"p1 Return -> walk -> p2", 10), "no p2"
        time.sleep(0.8)  # let the p2 spread settle
        ok_item = r.send_and_wait("space", r"p2 item -> item menu", 5)
        check("p2 item opens item menu", ok_item)
        time.sleep(0.8)  # let the item spread settle
        orig_open = np.asarray(
            Image.open(VS / "t17-orig-itemsub" / "itemsub-open.png")
            .convert("RGB")).astype(int)
        # Blink-min, not a single frame: the idle-sprite / shimmer
        # phase at capture time is random vs the original reference,
        # so a single frame can read ~2750px while another reads
        # ~100px for the same correct menu (regression chain
        # 2026-12-09: open 2743px / up 2755px failed, down 117px
        # passed, all four boxes 0px in every frame). 12 frames at
        # 0.15s cover the blink, idle and cycler phases.
        d_open = None
        for i in range(12):
            f_open = shot(str(OUT / f"fix2-item-open-{i}.png"))
            d = framediff(f_open, orig_open)
            d_open = d if d_open is None else min(d_open, d)
            time.sleep(0.15)
        log(f"item menu open frame blink-min diff vs original: "
            f"{d_open}px")
        check("item menu frame close to original",
              d_open < 1500, f"diff={d_open}px")
        # --- 4. Down -> DISCARD, Up -> USE
        ok_down = r.send_and_wait("Down", r"item menu dir Down", 5)
        check("item menu Down selects DISCARD", ok_down)
        time.sleep(0.3)
        orig_down = np.asarray(
            Image.open(VS / "t17-orig-itemsub" / "itemsub-down.png")
            .convert("RGB")).astype(int)
        d_down = None
        for i in range(12):
            f_down = shot(str(OUT / f"fix2-item-down-{i}.png"))
            d = framediff(f_down, orig_down)
            d_down = d if d_down is None else min(d_down, d)
            time.sleep(0.15)
        log(f"item menu down frame blink-min diff vs original: "
            f"{d_down}px")
        check("item menu down frame close to original",
              d_down < 1500, f"diff={d_down}px")
        ok_up = r.send_and_wait("Up", r"item menu dir Up", 5)
        check("item menu Up selects USE", ok_up)
        time.sleep(0.3)
        orig_up = np.asarray(
            Image.open(VS / "t17-orig-itemsub" / "itemsub-up.png")
            .convert("RGB")).astype(int)
        d_up = None
        for i in range(12):
            f_up = shot(str(OUT / f"fix2-item-up-{i}.png"))
            d = framediff(f_up, orig_up)
            d_up = d if d_up is None else min(d_up, d)
            time.sleep(0.15)
        log(f"item menu up frame blink-min diff vs original: "
            f"{d_up}px")
        check("item menu up frame close to original",
              d_up < 1500, f"diff={d_up}px")
        # --- 5. Space (USE) -> picker
        ok_pick = r.send_and_wait("space", r"item menu USE -> picker", 5)
        check("item menu USE opens picker", ok_pick)
        time.sleep(0.5)
        orig_use = np.asarray(
            Image.open(VS / "t17-orig-itemsub" / "itemsub-use.png")
            .convert("RGB")).astype(int)
        f_use = shot(str(OUT / "fix2-picker.png"))
        d_use = framediff(f_use, orig_use)
        log(f"picker frame diff vs original: {d_use}px")
        check("picker frame close to original",
              d_use < 1500, f"diff={d_use}px")
        # --- 6. Picker Down/Up move the selection
        ok_pdown = r.send_and_wait("Down", r"item picker Down -> 1", 5)
        check("picker Down moves to row 1", ok_pdown)
        ok_pup = r.send_and_wait("Up", r"item picker Up -> 0", 5)
        check("picker Up moves to row 0", ok_pup)
        # Picker Esc -> item menu; item menu Esc -> p2
        ok_pesc = r.send_and_wait("Escape", r"item picker Escape -> item menu", 5)
        check("picker Esc returns to item menu", ok_pesc)
        ok_iesc = r.send_and_wait("Escape", r"item menu Escape -> p2", 5)
        check("item menu Esc returns to p2", ok_iesc)
        # p2 Esc -> unit turn (reopen)
        ok_pesc2 = r.send_and_wait("Escape", r"p2 Escape -> unit turn", 5)
        check("p2 Esc reopens unit turn", ok_pesc2)
        # --- 7. Status close animation: Esc to map, then open an
        # ENEMY status and close with Down (any key). The close runs
        # 7 frames (~280 ms) and returns to Map. Task 18: (10,15)
        # is the friendly mage now, not the boss -- the enemy
        # status is tested on the south soldier at (5,19)
        # (units_ index 11).
        assert r.send_and_wait("Escape", r"p1 Escape -> map"), "no map"
        # cursor is on the hero (7,14); walk to the soldier (5,19).
        assert r.walk_cursor_to(5, 19), "cursor never reached (5,19)"
        ok_boss = r.send_and_wait("space", r"status window \(unit 11\)", 5)
        check("enemy status opens", ok_boss)
        ok_close = r.send_and_wait("Down", r"status -> map", 5)
        check("status closes on Down (any key)", ok_close)
        time.sleep(0.6)
        # After the close animation the map accepts keys again:
        # Space on the soldier tile must reopen the status window.
        ok_reopen = r.send_and_wait("space", r"status window \(unit 11\)", 5)
        check("map accepts keys after close animation", ok_reopen)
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
