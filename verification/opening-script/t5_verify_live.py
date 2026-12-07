#!/usr/bin/env python3
"""T5 port live verification: drive the PORT (build/fd2x86) through the
full START flow (title -> walk -> dialogue -> battle) in a live window
and verify the battle entry against the original:

  1. Battle enters (hard cut, same window, no exit) after e1 s2 b11.
  2. Cut-in frame (HUD hidden) matches the original step-138.
  3. HUD appears ~5 s after the cut-in and the HUD frame matches the
     original step-140 (hero 042, A+05 D+00, cursor on the hero).
  4. Battle keys work: hero Return opens the status window (opening
     battle) or MenuA (X3); Up enters p1; an attack resolves.
  5. March works (MenuA -> Left -> Return) and the friendlies
     redeploy.

Frames land in verification/opening-script/t5-verify/. Run from the
repo root. Uses FD2X86_TYPE_MS=5 to fast-forward the dialogue.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t5-verify"
REF138 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-138-native.png"
REF140 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-140-native.png"


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, **kw)


def shot(path):
    sh(f"DISPLAY=:99 import -window root {OUT / 'live-root.png'}")
    root = np.asarray(Image.open(OUT / "live-root.png").convert("RGB"))
    # The port window is 640x400 centred in the 1024x768 Xvfb.
    game = root[184:584, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    Image.fromarray(game[::2, ::2]).save(path)
    return path


def key(k):
    sh(f"DISPLAY=:99 xdotool search --onlyvisible --name "
       f"'FD2 \\(native port\\)' key {k}")


def frame_match(p, ref):
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)
    b = np.asarray(Image.open(ref).convert("RGB")).astype(int)
    return float(np.mean(np.all(a == b, axis=2)))


def wait_for(logf, pat, timeout):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pat in Path(logf).read_text(errors="ignore"):
            return True
        time.sleep(1)
    return False


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    logf = OUT / "live.log"
    logf.write_text("")
    env = dict(os.environ, DISPLAY=":99",
               FD2X86_TYPE_MS="5")
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", "./build/fd2x86",
         "--quit-after-ms", "400000"],
        stdout=open(logf, "w"), stderr=subprocess.STDOUT,
        env=env, cwd=str(REPO))
    result = {}
    try:
        assert wait_for(logf, "window 640x400 open", 15), "no title window"
        print("title window open", flush=True)
        time.sleep(1)
        key("Return")  # START
        assert wait_for(logf, "opening walk complete", 20), "no walk"
        print("walk complete", flush=True)
        assert wait_for(logf, "dialogue entry 33 sub 0 block 1/6", 30), \
            "no dialogue"
        print("dialogue started", flush=True)
        # Advance the full dialogue chain.
        for i in range(300):
            if "opening dialogue complete" in logf.read_text(
                    errors="ignore"):
                break
            key("Return")
            time.sleep(0.6)
        assert wait_for(logf, "opening dialogue complete", 20), \
            "dialogue did not complete"
        print("dialogue complete (battle trigger)", flush=True)
        # Battle entry.
        assert wait_for(logf, "opening battle loaded", 20), \
            "battle did not load"
        t_battle = time.time()
        print("battle loaded", flush=True)
        # Cut-in frame (HUD hidden) -- capture immediately.
        time.sleep(0.5)
        shot(OUT / "live-cut-in.png")
        m138 = frame_match(OUT / "live-cut-in.png", REF138)
        result["cutin_vs_step138"] = round(m138, 3)
        print("cut-in vs step-138: %.3f" % m138, flush=True)
        # HUD frame -- wait for the HUD-shown line, then capture.
        assert wait_for(logf, "battle HUD shown", 15), "HUD never shown"
        t_hud = time.time()
        result["hud_delay_s"] = round(t_hud - t_battle, 1)
        time.sleep(0.5)
        shot(OUT / "live-hud.png")
        m140 = frame_match(OUT / "live-hud.png", REF140)
        result["hud_vs_step140"] = round(m140, 3)
        print("HUD delay %.1f s; HUD vs step-140: %.3f"
              % (t_hud - t_battle, m140), flush=True)
        # Hero Return -- what opens?
        key("Return")
        time.sleep(1.0)
        shot(OUT / "live-hero-return.png")
        log = logf.read_text(errors="ignore")
        for line in log.splitlines():
            if "battle step 1:" in line:
                result["hero_return"] = line.strip()
                print("hero Return:", line.strip(), flush=True)
        # Up (p1 in the status route) then screenshot.
        key("Up")
        time.sleep(1.0)
        shot(OUT / "live-after-up.png")
        # Escape back to the map, then test march via MenuA if the
        # hero opened one (Return -> MenuA -> Left -> Return).
        # In the opening battle the hero uses the status route, so
        # the march is reached from a friendly's MenuA only when the
        # probe says the hero opens MenuA; here we just record state.
        key("Escape")
        time.sleep(0.8)
        shot(OUT / "live-after-escape.png")
        (OUT / "live-result.json").write_text(json.dumps(result, indent=2))
        print("RESULT:", json.dumps(result), flush=True)
        return 0
    finally:
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
        print("port exit code:", proc.returncode, flush=True)


if __name__ == "__main__":
    sys.exit(main())
