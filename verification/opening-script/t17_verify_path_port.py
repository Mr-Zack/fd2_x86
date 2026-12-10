#!/usr/bin/env python3
"""T17-fix path-order verification (port): the new DFS-first-wins
findPath must reproduce the original's walk paths.

Drives the PORT to the first battle (same Run pattern as
t17_verify_fix_port.py), then walks the hero to three destinations
and reads the walk path from the port log line
"p1 Return -> walk start (case C, unit 0, N steps (x,y)...)":

  (8,15): expect [(8,14),(8,15)] -- EAST first (DFS-first).
          The old Dijkstra walked SOUTH first via (7,15); the
          original measurement (t17_measure_orig_path.py, skin
          centroid: dx=+18.2, dy=+0.0 at t=+0.264) proves EAST.
  (4,15): expect [(6,14),(5,14),(4,14),(4,15)] -- WEST first.
          Both models agree here; the original measurement proves
          WEST (dx=-14.0, dy=+0.0 at t=+0.125).
  (9,15): expect [(8,14),(9,14),(9,15)] -- EAST first (DFS-first).
          The old Dijkstra went [(7,15),(8,15),(9,15)].

Expected paths come from t17_compare_path_order.py with the
first-minimal-wins DFS model (corrected 2026-12-09 after the
(4,15) measurement refuted last-wins).

Driver notes (learned from the first run, 2026-12-09 05:00):
- The Right key that enters p1 from UnitTurn ALSO moves the p1
  cursor one tile east (REA peek semantics: the key is not
  consumed by the status window). So after "status Right -> p1"
  the cursor is already at (8,14); the case key lists below are
  relative to (8,14), not (7,14).
- All waits must use a count baseline (waitfor_new): a plain
  re.search matches the FIRST (stale) walk line from an earlier
  case, which made the driver read case 1's path for case 2 and
  send Escape while case 2's walk was still running.

Outputs: t17-path-port/ + t17-path-port-run.log
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
OUT = VS / "t17-path-port"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t17-path-port-run.log"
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

    def waitfor_new(self, pat, timeout=10):
        """Wait for a NEW occurrence of pat (count increases)."""
        before = self.count(pat)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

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


# (destination, cursor keys AFTER the p1-entry Right -- the cursor
# is already at (8,14) then --, expected walk path)
CASES = [
    ((8, 15), ["Down"], [(8, 14), (8, 15)]),
    ((4, 15), ["Left", "Left", "Left", "Left", "Down"],
     [(6, 14), (5, 14), (4, 14), (4, 15)]),
    ((9, 15), ["Right", "Down"], [(8, 14), (9, 14), (9, 15)]),
]


def main():
    RUNLOG.write_text("")
    r = Run()
    r.start()
    try:
        r.drive_opening_chain()
        for dest, keys, expected in CASES:
            # Space -> UnitTurn, Right -> p1 (cursor already (8,14)
            # via the peek fall-through), cursor keys -> dest.
            assert r.send_and_wait(
                "space", r"status window \(unit 0\) \[unit-turn\]"), \
                "no unit-turn"
            assert r.send_and_wait("Right", r"status Right -> p1"), "no p1"
            for k in keys:
                assert r.send_and_wait(k, rf"p1 move {k}"), \
                    f"no p1 move {k} to {dest}"
            # Space confirms the walk; parse the NEWEST walk-start
            # line (count baseline, last findall match).
            before = r.count(r"walk start \(case C")
            key("space")
            path = None
            t0 = time.time()
            while time.time() - t0 < 10:
                if r.count(r"walk start \(case C") > before:
                    ms = re.findall(
                        r"walk start \(case C, unit 0, \d+ steps "
                        r"((?:\(\d+,\d+\))+)\)", r.text())
                    if ms:
                        path = [(int(a), int(b)) for a, b in
                                re.findall(r"\((\d+),(\d+)\)", ms[-1])]
                        break
                time.sleep(0.2)
            check(f"walk to {dest} path = DFS-first {expected}",
                  path == expected,
                  f"got={path} want={expected}")
            # Wait for THIS walk to finish (count baseline), then
            # cancel back to the map: p2 Esc -> UnitTurn, Esc -> Map.
            assert r.waitfor_new(r"p1 Return -> walk -> p2", 10), \
                f"no p2 after walk to {dest}"
            assert r.send_and_wait("Escape", r"p2 Escape -> unit turn"), \
                "no unit turn after p2 Esc"
            assert r.send_and_wait("Escape", r"p1 Escape -> map"), \
                "no map after UnitTurn Esc"
            time.sleep(0.5)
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
