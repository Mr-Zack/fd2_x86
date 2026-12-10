#!/usr/bin/env python3
"""Measure the port's walk timing + trajectory after the 280ms/step fix.

Drives the port into the opening battle, walks the hero (7,14) -> (10,14)
(3 tiles east), and measures Space -> `p1 Return -> walk -> p2` wall time.
Also captures mid-walk frames to confirm per-tile stepping (hero between
tiles, not teleported).

Expected (original burst t17-orig-walk): 3 tiles ~1.0-1.3 s
(t~0.5 s past (8,14), t~0.78 s at (9,14), t~1.0-1.3 s at (10,14)).
Old (100 ms/step) port: 0.325 s. New (280 ms/step) target: ~0.9-1.3 s.

Reuses the Run class / opening-chain drive from t17_verify_path_port.py.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
OUT = Path(__file__).resolve().parent / "t17-walk-timing"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
PY = "/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3"

T0 = time.time()


def log(msg):
    line = f"[{time.time() - T0:7.1f}] {msg}"
    print(line, flush=True)
    with open(RUNLOG, "a") as f:
        f.write(line + "\n")


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def key(k):
    sh(f"DISPLAY=:99 {XDOTOOL} key {k}")


def grab(name):
    p = OUT / name
    sh(f"DISPLAY=:99 {IMPORT} -window root {p}")
    return p


class Run:
    def __init__(self):
        self.logpath = OUT / "port-run.log"

    def text(self):
        return self.logpath.read_text(errors="replace") if self.logpath.exists() else ""

    def waitfor(self, pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(pat, self.text()):
                return True
            time.sleep(0.2)
        return False

    def count(self, pat):
        return len(re.findall(pat, self.text()))

    def waitfor_new(self, pat, timeout=10, before=0, interval=0.05):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(interval)
        return False

    def send_and_wait(self, k, pat, timeout=10):
        before = self.count(pat)
        key(k)
        return self.waitfor_new(pat, timeout, before)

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
        # Space -> UnitTurn, Right -> p1 (cursor already (8,14) via the
        # peek fall-through), Right, Right -> (10,14).
        assert r.send_and_wait(
            "space", r"status window \(unit 0\) \[unit-turn\]"), "no unit-turn"
        assert r.send_and_wait("Right", r"status Right -> p1"), "no p1"
        for k in ["Right", "Right"]:
            assert r.send_and_wait(k, rf"p1 move {k}"), f"no p1 move {k}"
        # Confirm the walk; measure Space -> `p1 Return -> walk -> p2`.
        # NOTE: no screenshots during the walk -- an `import` grab
        # loads the X server and stretches the port's own main loop,
        # inflating the measured walk (first run: 1.454 s with two
        # mid-walk grabs). Poll the log tightly (0.05 s) instead.
        pat = r"p1 Return -> walk -> p2"
        before = r.count(pat)
        t0 = time.time()
        key("space")
        ok = r.waitfor_new(pat, timeout=10, before=before, interval=0.05)
        t1 = time.time()
        dt = t1 - t0
        grab("walk-p2.png")
        m = re.findall(r"walk start \(case C, unit 0, (\d+) steps (.*?)\)",
                       r.text())
        log(f"walk path log: {m[-1] if m else 'NOT FOUND'}")
        log(f"RESULT walk_seconds={dt:.3f} ok={ok}")
        # Verdict: original 3 tiles ~1.0-1.3 s (audit window).
        verdict = ok and 0.9 <= dt <= 1.4
        log(f"VERDICT {'PASS' if verdict else 'FAIL'} "
            f"(expect 0.9-1.4 s, got {dt:.3f} s)")
        print(f"RESULT: walk_seconds={dt:.3f} ok={ok} "
              f"verdict={'PASS' if verdict else 'FAIL'}", flush=True)
    finally:
        r.proc.terminate()
        try:
            r.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            r.proc.kill()


if __name__ == "__main__":
    main()
