#!/usr/bin/env python3
"""Task 19: replay the ORIGINAL p1 cursor probe on the PORT and compare.

The original probe (t19_measure_orig_cursor.py, MEMDUMP ground truth)
measured, at 10 checkpoints, the original's (cursor, screen, camera):
  s0 (7,14)/(0,312), s1 (4,14)/(0,312), s2 (4,13)/(0,288),
  s3 (4,12)/(0,264), s4 (4,14)/(0,264), s5 (11,14)/(0,264),
  s6 (13,14)/(48,264), s7 (0,14)/(0,264), s8 (0,23)/(0,384),
  s9 (0,0)/(0,0).
This driver sends the SAME key sequence to the port (T1 hero UnitTurn)
and reads (cursor, cam) from the port's own battle-step log after each
key, plus a frame at each checkpoint vs the original stepN.png.

Decisive checks are the log (cursor, cam) values -- exact. Frames are
compared with a 4-frame blink-min; the control (two port frames 1 s
apart at the same checkpoint) gives the cycler/blob noise floor. A
one-tile camera error would shift the whole map 24 px (tens of
thousands of px diff), far above the noise floor.

Outputs: t19-port-cursor/ + t19-port-cursor-run.log
"""
import json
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
OUT = VS / "t19-port-cursor"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t19-port-cursor-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()
PASS = 0
FAIL = 0

ORIG = VS / "t19-orig-cursor" / "steps.json"
EXPECTED = json.loads(ORIG.read_text())

# (step, keys) -- same sequence as the original probe.
SEQUENCE = [
    (1, ["Left", "Left", "Left"]),
    (2, ["Up"]),
    (3, ["Up"]),
    (4, ["Down", "Down"]),
    (5, ["Right"] * 7),
    (6, ["Right", "Right"]),
    (7, ["Left"] * 13),
    (8, ["Down"] * 9),
    (9, ["Up"] * 23),
]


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

    def send_and_wait(self, k, pat, timeout=10):
        before = self.count(pat)
        key(k)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

    def last_step(self, keyname):
        """(cursor, cam) from the latest battle step log for keyname."""
        ms = re.findall(
            rf"battle step \d+: key={keyname} state=\d+ turn=\d+ "
            rf"cursor=\((\d+),(\d+)\) cam=\((\d+),(\d+)\)", self.text())
        if not ms:
            return None, None
        m = ms[-1]
        return (int(m[0]), int(m[1])), (int(m[2]), int(m[3]))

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
        time.sleep(2)
        # The title window needs a moment after "window open" before it
        # accepts keys (a 1 s sleep raced and the Return was lost once);
        # retry Return until the opening walk actually starts.
        t0 = time.time()
        started = False
        while time.time() - t0 < 15:
            key("Return")
            if self.waitfor(r"opening walk", 3):
                started = True
                break
            time.sleep(1)
        assert started, "no walk"
        assert self.waitfor(r"opening walk complete", 20), "no walk done"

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


def main():
    r = Run()
    try:
        r.start()
        r.drive_opening_chain()
        log("battle loaded")
        time.sleep(2.5)  # HUD delay ~2 s after cut-in.
        sha = sh("sha256sum ~/workspace/fd2_x86/build/fd2x86").stdout.split()[0]
        log(f"port SHA {sha}")

        # S0: open the hero UnitTurn; the step line after Space shows
        # the (cursor, cam) before any move.
        assert r.send_and_wait("space", r"status window \(unit 0\)", 10), \
            "no UnitTurn"
        cur, cam = r.last_step("Space")
        exp = EXPECTED[0]["globals"]
        check("s0 cursor+cam (T1 baseline)",
              cur == (exp["cursorX"], exp["cursorY"]) and
              cam == tuple(exp["camera_px"]),
              f"port={cur},{cam} orig=({exp['cursorX']},{exp['cursorY']}),"
              f"{tuple(exp['camera_px'])}")

        results = []
        for step, keys in SEQUENCE:
            for k in keys:
                assert r.send_and_wait(
                    k, rf"battle step \d+: key={k} ", 10), f"no step for {k}"
                time.sleep(0.6)
            exp = EXPECTED[step]["globals"]
            cur, cam = r.last_step(keys[-1])
            ok = (cur == (exp["cursorX"], exp["cursorY"]) and
                  cam == tuple(exp["camera_px"]))
            check(f"s{step} cursor+cam [{EXPECTED[step]['note']}]", ok,
                  f"port={cur},{cam} "
                  f"orig=({exp['cursorX']},{exp['cursorY']}),"
                  f"{tuple(exp['camera_px'])}")
            # Frame check: 4 frames blink-min vs the original step frame.
            orig = np.asarray(
                Image.open(VS / "t19-orig-cursor" / f"step{step}.png")
                .convert("RGB"))
            diffs = []
            frames = []
            for i in range(4):
                f = shot(str(OUT / f"port-step{step}-{i}.png"))
                frames.append(f)
                diffs.append(framediff(f, orig))
                time.sleep(0.3)
            ctrl = framediff(frames[0], frames[-1])
            log(f"s{step} frame diffs vs orig={diffs} min={min(diffs)} "
                f"(control port-vs-port={ctrl})")
            results.append({"step": step, "cursor": cur, "cam": cam,
                            "frame_diffs": diffs, "control": ctrl,
                            "expected_cursor": (exp["cursorX"], exp["cursorY"]),
                            "expected_cam": tuple(exp["camera_px"])})
        (OUT / "results.json").write_text(json.dumps(results, indent=1))
        log(f"RESULTS: pass={PASS} fail={FAIL}")
        return 0 if FAIL == 0 else 1
    finally:
        try:
            r.proc.terminate()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
