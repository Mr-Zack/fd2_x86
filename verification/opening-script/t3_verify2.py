#!/usr/bin/env python3
"""T3 verify-2: confirm the original, when allowed to fully type
e1 s1 b1 (4 lines, no pause) and e1 s0 b2, shows the same scrolled
3-line window as the port (lines 1-3), not the truncated lines 0-2
the T1 run captured (the T1 driver pressed Return early, skipping
the tail). Drives the original in DOSBox-X from a test copy, rapidly
advancing (Return) through the opening until each target block, then
waits for full typing and captures the frame.

Safety: the original ~/workspace/fd2 is NEVER mounted; only the
test copy /tmp/fd2-t3-verify (cp -a, SHA-verified) is mounted.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t3-compare"
ORIG = Path("/home/hatch/workspace/fd2")
COPY = Path("/tmp/fd2-t3-verify")
CONF = REPO / "verification" / "opening-script" / "dosbox-fd2-t1.conf"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"
sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from read_dialogue import (read_frame as read_dialogue, match,  # noqa: E402
                           load_dump)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, **kw)


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def find_window():
    """The real DOSBox game window (name contains FD2, not Quit)."""
    for _ in range(10):
        r = sh("DISPLAY=:99 xdotool search --name 'DOSBox'")
        for w in r.stdout.split():
            n = sh(f"DISPLAY=:99 xdotool getwindowname {w}").stdout
            if "FD2" in n and "Quit" not in n:
                return w
        time.sleep(1)
    return None


def grab_native(path):
    raw = OUT / "verify2-root.png"
    sh(f"DISPLAY=:99 import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    assert root.shape[:2] == (768, 1024), root.shape
    game = root[201:601, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    Image.fromarray(game[::2, ::2]).save(path)
    return path


def key_return(wid):
    sh(f"DISPLAY=:99 xdotool key --window {wid} Return")


def current_block(dump):
    """Read the screen; return the set of (entry, sub, block) the
    visible glyphs match, and the glyph count. Empty set if no box."""
    p = OUT / "verify2-cur.png"
    grab_native(p)
    try:
        r = read_dialogue(str(p))
    except Exception:
        return set(), 0
    if not r or r.get("box") is None or not r.get("glyphs"):
        return set(), 0
    hits = match(r["glyphs"], dump)
    return {(h[0], h[1], h[2]) for h in hits}, len(r["glyphs"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dump = load_dump()
    # Recreate the test copy (read-only original, SHA-verified).
    sh(f"rm -rf {COPY}")
    sh(f"cp -a {ORIG} {COPY}")
    assert sha256(COPY / "FD2.EXE") == EXE_SHA, "FD2.EXE SHA mismatch"
    assert sha256(COPY / "FD2.SAV") == SAV_SHA, "FD2.SAV SHA mismatch"
    print("test copy ready, SHA verified")
    # Config: mount ONLY the test copy (never the original).
    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    logf = open(OUT / "verify2-dosbox.log", "w")
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", "/usr/bin/dosbox-x",
         "-conf", str(CONF)],
        stdout=logf, stderr=subprocess.STDOUT,
        env=dict(os.environ, DISPLAY=":99"), cwd=str(REPO))
    try:
        wid = find_window()
        assert wid, "DOSBox window did not appear"
        print("DOSBox window:", wid)
        time.sleep(3)
        # Skip the title intro (Return advances intro scenes).
        for _ in range(6):
            key_return(wid)
            time.sleep(1.5)
        targets = {(1, 0, 2): "verify2-e1s0b2.png",
                   (1, 1, 1): "verify2-e1s1b1.png"}
        found = {}
        deadline = time.time() + 900
        while time.time() < deadline and len(found) < len(targets):
            blocks, nglyphs = current_block(dump)
            hit = None
            for t in targets:
                if t in blocks and t not in found:
                    hit = t
                    break
            if hit is not None:
                # Found a target. Wait for it to FULLY type: poll
                # until the glyph count stops increasing for 2 s.
                print("reached target", hit, "waiting for full typing")
                prev = -1
                stable = 0
                t0 = time.time()
                while time.time() - t0 < 25:
                    b2, g = current_block(dump)
                    if g == prev and g > 0:
                        stable += 1
                        if stable >= 4:
                            break
                    else:
                        stable = 0
                        prev = g
                    time.sleep(0.5)
                p = OUT / targets[hit]
                grab_native(p)
                found[hit] = str(p)
                print("captured fully-typed", hit, "->", p,
                      "(glyphs=%d)" % prev)
            key_return(wid)
            time.sleep(0.6)
        print("found:", found)
        if len(found) < len(targets):
            print("WARNING: not all targets reached")
            return 1
        return 0
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
        print("original FD2.EXE SHA still:",
              sha256(ORIG / "FD2.EXE") == EXE_SHA)


if __name__ == "__main__":
    sys.exit(main())
