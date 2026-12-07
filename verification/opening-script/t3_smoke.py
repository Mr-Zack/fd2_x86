#!/usr/bin/env python3
"""T3 smoke test: drive the port through the START flow and the first
few dialogue blocks, printing the log to confirm the chain plays
(portraits load, blocks advance, no crash). Fast typewriter.
Run from the repo root: python3 verification/opening-script/t3_smoke.py
"""
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t3-compare"
OUT.mkdir(parents=True, exist_ok=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, **kw)


def main():
    log_path = OUT / "t3-smoke.log"
    logf = open(log_path, "w")
    env = dict(os.environ, DISPLAY=":99", FD2X86_TYPE_MS="5")
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", str(REPO / "build" / "fd2x86"),
         "--quit-after-ms", "120000"],
        stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(REPO))
    try:
        # Wait for the title window + the port's "window open" line.
        t0 = time.time()
        while time.time() - t0 < 15:
            if "window 640x400 open" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("title window never opened (log)")
        # The audio init (ALSA, fails here) runs after the window
        # opens and before the title loop polls keys; a Return sent
        # in that gap is lost. Wait for it to finish first.
        t0 = time.time()
        while time.time() - t0 < 10:
            if "audio init failed" in log_path.read_text():
                break
            time.sleep(0.5)
        time.sleep(1)
        sh("DISPLAY=:99 xdotool search --onlyvisible --name "
           "'FD2 \\(native port\\) - title' key Return")
        t0 = time.time()
        while time.time() - t0 < 10:
            if "menu action: START" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("START confirm never registered")
        print("START confirmed")
        # Wait for the hall dialogue (box at ~9 s after START).
        t0 = time.time()
        while time.time() - t0 < 25:
            if "dialogue entry 33 sub 0" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("hall dialogue never started")
        print("hall dialogue started")
        # Advance through the first 8 blocks (press Return, wait for
        # the next block line). Fast typewriter, so 0.5 s is plenty.
        for i in range(8):
            time.sleep(0.6)
            sh("DISPLAY=:99 xdotool search --onlyvisible --name "
               "'FD2 \\(native port\\) - title' key Return")
            time.sleep(0.4)
            log = log_path.read_text()
            # Print the last few dialogue lines.
            lines = [l for l in log.splitlines()
                     if "dialogue entry" in l or "stairs walk" in l]
            print("--- after Return %d ---" % (i + 1))
            for l in lines[-3:]:
                print("   ", l)
        print("smoke: port still running:", proc.poll() is None)
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
    print("program exit code:", proc.returncode)
    print("log:", log_path)


if __name__ == "__main__":
    sys.exit(main())
