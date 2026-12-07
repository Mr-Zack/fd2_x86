#!/usr/bin/env python3
"""T3 typewriter timing check: verify the port types at ~90 ms/glyph
(the original's measured rate, ~11 glyphs/sec). Launches the port
with the DEFAULT type interval, waits for the hall dialogue block
e33 s0 b0 (14 glyphs) to start, then polls the screen until all 14
glyphs are visible and reports the elapsed typing time. Expect
~1.26 s (14 x 90 ms). At the old 45 ms rate it would be ~0.63 s.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t3-compare"
sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from read_dialogue import read_frame  # noqa: E402


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sh("pkill -f fd2x86 2>/dev/null; sleep 1")
    logpath = OUT / "type-run.log"
    logf = open(logpath, "w")
    env = dict(os.environ, DISPLAY=":99")
    env.pop("FD2X86_TYPE_MS", None)  # default 90 ms
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", str(REPO / "build" / "fd2x86"),
         "--quit-after-ms", "120000"],
        stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(REPO))
    try:
        # Wait for the title window.
        wid = None
        for _ in range(30):
            r = sh("DISPLAY=:99 xdotool search --name 'FD2 \\(native port\\)'")
            for w in r.stdout.split():
                n = sh(f"DISPLAY=:99 xdotool getwindowname {w}").stdout
                if "title" in n:
                    wid = w
                    break
            if wid:
                break
            time.sleep(0.5)
        assert wid, "port title window did not appear"
        time.sleep(1)
        sh(f"DISPLAY=:99 xdotool key --window {wid} Return")
        # Wait for the s0 dialogue to start.
        t_start = None
        t0 = time.time()
        while time.time() - t0 < 30:
            txt = logpath.read_text(errors="ignore")
            if "dialogue entry 33 sub 0" in txt:
                t_start = time.time()
                break
            time.sleep(0.1)
        assert t_start is not None, "dialogue did not start"
        print("s0 dialogue started; polling glyph count...")
        # Poll the frame until 14 glyphs are visible.
        done_t = None
        last_ng = -1
        while time.time() - t_start < 10:
            raw = OUT / "type-root.png"
            sh(f"DISPLAY=:99 import -window root {raw}")
            root = np.asarray(Image.open(raw).convert("RGB"))
            r = sh(f"DISPLAY=:99 xdotool getwindowgeometry --shell {wid}")
            geo = dict(l.split("=") for l in r.stdout.splitlines()
                       if "=" in l)
            x, y = int(geo.get("X", 0)), int(geo.get("Y", 0))
            game = root[y:y + 400, x:x + 640]
            if game.shape[:2] != (400, 640):
                time.sleep(0.1)
                continue
            p = OUT / "type-frame.png"
            Image.fromarray(game[::2, ::2]).save(p)
            try:
                ng = len(read_frame(str(p)).get("glyphs", []))
            except Exception:
                ng = -1
            if ng != last_ng:
                print(f"  t={time.time()-t_start:.2f}s glyphs={ng}")
                last_ng = ng
            if ng >= 14:
                done_t = time.time() - t_start
                break
            time.sleep(0.1)
        if done_t is None:
            print("TYPE-CHECK: FAIL (14 glyphs never visible)")
            return 1
        print(f"s0 b0 (14 glyphs) fully typed in {done_t:.2f}s")
        # 14 glyphs at 90 ms = 1.26 s; allow detection/poll latency.
        if 1.0 <= done_t <= 1.8:
            print("TYPE-CHECK: PASS (~90 ms/glyph)")
            return 0
        print("TYPE-CHECK: FAIL (expected ~1.26 s)")
        return 1
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()


if __name__ == "__main__":
    sys.exit(main())
