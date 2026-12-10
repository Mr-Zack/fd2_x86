#!/usr/bin/env python3
"""fd2-4 task 17 verification: UnitTurn entry display vs the original.

Drives the port through the opening chain to the first battle, presses
Space on the hero (7,14) -> UnitTurn, captures the frame, and compares
it pixel-by-pixel against the original A-after-space.png (Space on the
hero in the original battle). Reports the overall diff and the diff
inside the status-window rect (x9..156, y9..50) so the window can be
judged separately from the blob / idle-animation pixels.

Outputs: t17-port-unitturn/port-unitturn.png + t17-port-unitturn-run.log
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
OUT = VS / "t17-port-unitturn"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t17-port-unitturn-run.log"
ORIG = VS / "t17-orig-controls" / "A-after-space.png"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()


def log(msg):
    line = f"[{time.time() - T0:7.1f}] {msg}"
    print(line, flush=True)
    with open(RUNLOG, "a") as f:
        f.write(line + "\n")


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
                "--quit-after-ms", "600000"]
        self.proc = subprocess.Popen(
            args, stdout=open(self.logpath, "w"),
            stderr=subprocess.STDOUT,
            env={**env, "FD2X86_TYPE_MS": "5"}, cwd=str(REPO))
        assert self.waitfor(r"window 640x400 open", 15), "no window"
        time.sleep(1)
        key("Return")  # title START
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
        key("Return")  # stairs walk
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
        time.sleep(2.5)  # HUD cut-in delay


def main():
    RUNLOG.write_text("")
    r = Run()
    r.start()
    r.drive_opening_chain()
    # Hero is at (7,14), cursor starts there. Space -> UnitTurn.
    before = r.count(r"status window \(unit 0\) \[unit-turn\]")
    key("space")
    ok = False
    t0 = time.time()
    while time.time() - t0 < 10:
        if r.count(r"status window \(unit 0\) \[unit-turn\]") > before:
            ok = True
            break
        time.sleep(0.2)
    assert ok, "no unit-turn log line after Space"
    log("UnitTurn entered")
    time.sleep(0.5)
    nat = shot(str(OUT / "port-unitturn.png"))
    log(f"captured {nat.shape}")
    # Compare against the original frame.
    orig = np.asarray(Image.open(ORIG).convert("RGB")).astype(int)
    port = nat.astype(int)
    assert orig.shape == port.shape, f"shape {orig.shape} vs {port.shape}"
    diff = np.any(orig != port, axis=2)
    log(f"overall diff px: {int(diff.sum())} / {diff.size} "
        f"({100.0 * diff.mean():.2f}%)")
    win = diff[9:51, 9:157]
    log(f"window rect (x9..156,y9..50) diff px: {int(win.sum())} / "
        f"{win.size} ({100.0 * win.mean():.2f}%)")
    # Per-region breakdown inside the window.
    for (y0, y1, x0, x1, name) in [
            (9, 27, 9, 60, "name area"),
            (9, 27, 120, 157, "LV area"),
            (28, 38, 9, 157, "HP row"),
            (38, 48, 9, 157, "MP row"),
            (48, 51, 9, 157, "bottom border")]:
        sub = diff[y0:y1, x0:x1]
        log(f"  {name}: {int(sub.sum())}/{sub.size} "
            f"({100.0 * sub.mean():.2f}%)")
    # Save a diff image (red = differs).
    vis = port.copy()
    vis[diff] = [255, 0, 0]
    Image.fromarray(vis.astype("uint8")).save(OUT / "port-unitturn-diff.png")
    log("done")
    r.proc.terminate()
    try:
        r.proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        r.proc.kill()


if __name__ == "__main__":
    main()
