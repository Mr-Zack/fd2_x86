#!/usr/bin/env python3
"""T4: verify the R1 night-walk brightness fix.

Drives the port through the opening chain to the night walk
(e32 s9 -> ~11 s dark forest hold -> e1 s0), captures a frame
mid-hold, and reports its mean brightness. The T3 audit R1
measured: original night 31.5 / 37.3, daytime forest 62.6
(so the original is ~50% of daytime); the T3 port was 15.5
(25%, too dark by ~2x). With the fix (palette * 0.5) the port
should now read ~31.
"""
import os
import re
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification/opening-script/t4-locate"
OUT.mkdir(parents=True, exist_ok=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, **kw)


def win_id():
    r = sh(r"DISPLAY=:99 xdotool search --onlyvisible --name "
           r"'FD2 \(native port\) - title'")
    w = r.stdout.split()
    return w[0] if w else None


def main():
    # Close stale windows.
    for wid in sh("DISPLAY=:99 xdotool search --name 'FD2'").stdout.split():
        sh(f"DISPLAY=:99 xdotool windowclose {wid}")
    time.sleep(0.5)
    log_path = OUT / "t4-night-run.log"
    logf = open(log_path, "w")
    env = dict(os.environ, DISPLAY=":99", FD2X86_TYPE_MS="5")
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", str(REPO / "build" / "fd2x86"),
         "--quit-after-ms", "900000"],
        stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(REPO))
    try:
        # Wait for the title window, then START.
        wid = None
        for _ in range(15):
            wid = win_id()
            if wid:
                break
            time.sleep(1)
        assert wid, "title window did not appear"
        t0 = time.time()
        while time.time() - t0 < 15:
            if "window 640x400 open" in log_path.read_text():
                break
            time.sleep(0.5)
        t0 = time.time()
        while time.time() - t0 < 10:
            if "audio init failed" in log_path.read_text():
                break
            time.sleep(0.5)
        time.sleep(1)
        sh(f"DISPLAY=:99 xdotool key --window {wid} Return")
        # Wait for the night walk to start, then capture mid-hold.
        t0 = time.time()
        while time.time() - t0 < 600:
            if "night walk (dark forest hold" in log_path.read_text():
                break
            # Advance the dialogue: press Return when a new block
            # line appears (reuse the log as the signal).
            sh(f"DISPLAY=:99 xdotool key --window {wid} Return")
            time.sleep(0.6)
        else:
            raise RuntimeError("night walk never started")
        print("night walk started; capturing mid-hold")
        time.sleep(5)  # mid-hold
        geom = sh(f"DISPLAY=:99 xdotool getwindowgeometry {wid}").stdout
        m = re.search(r"Position: (\d+),(\d+)", geom)
        g = re.search(r"Geometry: (\d+)x(\d+)", geom)
        x, y, w, h = (int(m.group(1)), int(m.group(2)),
                      int(g.group(1)), int(g.group(2)))
        raw = OUT / "t4-night-raw.png"
        sh(f"DISPLAY=:99 import -window root {raw}")
        root = np.asarray(Image.open(raw).convert("RGB"))
        game = root[y:y + h, x:x + w]
        frame = game[::2, ::2]
        Image.fromarray(frame).save(OUT / "t4-night-port.png")
        mean = float(frame.astype(np.float32).mean())
        print(f"night frame mean brightness: {mean:.1f} "
              f"(original 31.5/37.3, T3 port was 15.5, target ~31)")
        # Daytime forestB reference for the ratio.
        comp = np.load(REPO / "verification/opening-script/backgrounds/"
                       "forestB.npy")
        from render_all import PAL
        day = float(PAL[comp].astype(np.float32).mean())
        print(f"daytime forestB mean: {day:.1f}; "
              f"night/day ratio: {mean / day:.2f} (target ~0.50)")
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    main()
