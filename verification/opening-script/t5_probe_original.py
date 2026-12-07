#!/usr/bin/env python3
"""T5 original probe: drive the ORIGINAL FD2 (DOSBox-X, test copy) through
the opening dialogue to the first battle (e1 s2 b11 trigger), then probe
the battle itself:

  1. Hero Return -> what opens? (MenuA vs status window vs p1) -- the
     key question for the hero attack path (F7 X3 says MenuA; the
     FUN_000117e7 decompile says the p1 executor for any un-acted
     friendly, hero included).
  2. March formation (if MenuA exists): MenuA -> Left -> Return, then
     read the friendly positions.
  3. White-blue faction: move the cursor to (11,17) and Return; is it
     selectable (friendly) or does it show an enemy status?
  4. HUD appearance time after the hard cut (T1 audit said ~5 s).
  5. The blue cursor box over the hero (rendering shape).

Safety: the original ~/workspace/fd2 is NEVER mounted; only the test
copy /tmp/fd2-t5-probe (cp -a, SHA-verified) is mounted.
Frames land in verification/opening-script/t5-probe/.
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
OUT = REPO / "verification" / "opening-script" / "t5-probe"
ORIG = Path("/home/hatch/workspace/fd2")
COPY = Path("/tmp/fd2-t5-probe")
CONF = REPO / "verification" / "opening-script" / "dosbox-fd2-t1.conf"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"
REF138 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-138-native.png"
REF140 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-140-native.png"
sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from read_dialogue import (read_frame as read_dialogue, match,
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
    raw = OUT / "probe-root.png"
    sh(f"DISPLAY=:99 import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    assert root.shape[:2] == (768, 1024), root.shape
    game = root[201:601, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    Image.fromarray(game[::2, ::2]).save(path)
    return path


def key(wid, k):
    sh(f"DISPLAY=:99 xdotool key --window {wid} {k}")


def frame_match(p, ref):
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)
    b = np.asarray(Image.open(ref).convert("RGB")).astype(int)
    return float(np.mean(np.all(a == b, axis=2)))


def current_block(dump):
    p = OUT / "probe-cur.png"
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
    sh(f"rm -rf {COPY}")
    sh(f"cp -a {ORIG} {COPY}")
    assert sha256(COPY / "FD2.EXE") == EXE_SHA, "FD2.EXE SHA mismatch"
    assert sha256(COPY / "FD2.SAV") == SAV_SHA, "FD2.SAV SHA mismatch"
    print("test copy ready, SHA verified", flush=True)
    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    logf = open(OUT / "probe-dosbox.log", "w")
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", "/usr/bin/dosbox-x",
         "-conf", str(CONF)],
        stdout=logf, stderr=subprocess.STDOUT,
        env=dict(os.environ, DISPLAY=":99"), cwd=str(REPO))
    result = {}
    try:
        wid = find_window()
        assert wid, "DOSBox window did not appear"
        print("DOSBox window:", wid, flush=True)
        time.sleep(3)
        for _ in range(6):
            key(wid, "Return")
            time.sleep(1.5)
        # Phase A: drive to the battle by FRAME matching, not glyph
        # matching. The first probe run false-positived on b11 (the
        # `match` subsequence test fires on half-typed pages); the
        # second run missed b11 entirely and drove into the battle
        # unnoticed. The battle cut-in frame (map 00, no HUD) is
        # distinctive -- poll for a step-138 match > 0.90 after each
        # Return. (The second run DID reach the battle this way and
        # accidentally proved the hero's Return opens the STATUS
        # window: probe-cur.png shows 索爾 LV 1 HP 042/042 MV 04
        # EV 008 AP 012, weapon 短劍 +AP 010, armor 皮甲 +DP 008,
        # item 藥草 +HP 040 -- the hero's real ch1 stats.)
        deadline = time.time() + 900
        t_cut = None
        cut_path = OUT / "probe-cut-in.png"
        nret = 0
        while time.time() < deadline:
            key(wid, "Return")
            nret += 1
            time.sleep(0.8)
            grab_native(cut_path)
            if frame_match(cut_path, REF138) > 0.90:
                t_cut = time.time()
                print("battle cut-in detected (Return #%d)" % nret,
                      flush=True)
                break
        if t_cut is None:
            print("FAIL: no battle cut-in within 15 min", flush=True)
            return 1
        result["cut_in_returns"] = nret
        # The trigger Return fired just before this poll, so the
        # cut-in time is approximate (within ~1 poll interval).
        result["cut_in_s"] = None  # timed precisely below if needed
        # Phase B: poll for the HUD (match step-140).
        t_hud = None
        hud_path = OUT / "probe-hud.png"
        for i in range(40):
            time.sleep(0.5)
            grab_native(hud_path)
            m = frame_match(hud_path, REF140)
            if m > 0.90:
                t_hud = time.time()
                print("HUD detected %.1f s after cut-in poll (match %.3f)"
                      % (t_hud - t_cut, m), flush=True)
                break
        if t_hud is None:
            print("WARNING: HUD not matched within 20 s", flush=True)
            result["hud_s"] = None
        else:
            result["hud_s"] = round(t_hud - t_cut, 2)
        # Phase D: hero Return -- what opens?
        time.sleep(1.0)
        key(wid, "Return")
        time.sleep(1.0)
        grab_native(OUT / "probe-hero-return.png")
        print("hero Return pressed, frame saved", flush=True)
        # Phase E: one more key to see the next state (Up = p1 in the
        # port's status route; Left = march in MenuA). We press Up
        # first (harmless in MenuA: moves the selection).
        key(wid, "Up")
        time.sleep(1.0)
        grab_native(OUT / "probe-after-up.png")
        print("Up pressed, frame saved", flush=True)
        # Phase F: Escape back to the map, then move the cursor to
        # the white-blue tile (11,17) and Return (faction probe).
        # Cursor starts on the hero (7,14); (11,17) = Right x4,
        # Down x3.
        key(wid, "Escape")
        time.sleep(0.8)
        grab_native(OUT / "probe-after-escape.png")
        for _ in range(4):
            key(wid, "Right")
            time.sleep(0.4)
        for _ in range(3):
            key(wid, "Down")
            time.sleep(0.4)
        grab_native(OUT / "probe-cursor-whiteblue.png")
        key(wid, "Return")
        time.sleep(1.0)
        grab_native(OUT / "probe-whiteblue-return.png")
        print("white-blue Return pressed, frame saved", flush=True)
        (OUT / "probe-result.json").write_text(json.dumps(result, indent=2))
        print("RESULT:", json.dumps(result), flush=True)
        return 0
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
        print("original FD2.EXE SHA still:",
              sha256(ORIG / "FD2.EXE") == EXE_SHA, flush=True)


if __name__ == "__main__":
    sys.exit(main())
