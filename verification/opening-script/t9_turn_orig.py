#!/usr/bin/env python3
"""fd2-4 task 9 ORIGINAL turn night-walk time series.

Drives the ORIGINAL through e32 s4-s9; on the last Forest B page
(s9b7) presses Return, then captures the night-walk scene (the ~11 s
dark-forest walk) as native frames every ~0.3 s until the next
dialogue (e1 s0) appears or ~13 s elapse. Frames saved to
t9-turn/ with timestamps in t9-turn.jsonl.

Navigation reuses the audit t2 orig driver (START flow, glyph
fingerprints, settle rule) with the AGENTS.md lessons applied:
no-box threshold 5 polls before a scene is declared; AUD/COPY/CONF
all point at the t5 directory (audit-t4 lesson: a copied driver that
only seds /orig paths overwrites the old audit's files).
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
RUN = sys.argv[1] if len(sys.argv) > 1 else "1"
OUT = REPO / "verification" / "opening-script" / f"t9-turn/run{RUN}"
ORIG = Path("/home/hatch/workspace/fd2")
COPY = Path("/tmp/fd2-t9-copy")
CONF = Path("/tmp/fd2-t9.conf")
TITLE_MD5 = "51c2b6490887e2b9ac75abaa72bd2c0f"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"
DOSBOX = "/home/hatch/workspace/tools/dosbox-x/bin/dosbox-x"
S4B1 = [558, 346, 334, 313, 581, 946, 342, 983, 1414, 569, 1151,
        835, 974, 360, 1666, 349, 419, 150, 279, 368, 342, 561]
S9B7 = [558, 346, 690, 82, 341, 370, 606, 199, 467, 53, 54, 188,
        865, 310, 380, 356, 1070, 358, 342, 1080, 560, 151, 534,
        648, 1126, 578, 367, 537, 569, 580, 674, 345, 369, 341,
        582, 561]

sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from read_dialogue import read_frame as read_dialogue  # noqa: E402

OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
EV = open(OUT / f"t9-turn-run{RUN}.jsonl", "w")


def log(event, **kw):
    EV.write(json.dumps({"t": round(time.time() - T0, 2), "kind": event, **kw}) + "\n")
    EV.flush()
    print(f"[{time.time() - T0:7.1f}] {event} {kw}", flush=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def find_window():
    for _ in range(20):
        r = sh("DISPLAY=:99 xdotool search --name 'DOSBox'")
        for w in r.stdout.split():
            n = sh(f"DISPLAY=:99 xdotool getwindowname {w}").stdout
            if "FD2" in n and "Quit" not in n:
                return w
        time.sleep(1)
    return None


def grab_native(name):
    raw = OUT / "root.png"
    sh(f"DISPLAY=:99 import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    game = root[201:601, 192:832]
    p = OUT / name
    Image.fromarray(game[::2, ::2]).save(p)
    return p


def md5_root():
    return hashlib.md5(Path(OUT / "root.png").read_bytes()).hexdigest()


def key(wid, k, wait=0.0):
    sh(f"DISPLAY=:99 xdotool key --window {wid} {k}")
    if wait:
        time.sleep(wait)


def settle_page(wid, tag, timeout=25):
    """2 stable glyph polls = dialogue; 5 no-box polls = scene."""
    prev = None
    stable = 0
    no_box = 0
    r = None
    for _ in range(timeout):
        grab_native(tag + ".png")
        r = read_dialogue(str(OUT / (tag + ".png")))
        if r["box"] is None:
            no_box += 1
            if no_box >= 5:
                return ("scene", r)
            prev = None
            stable = 0
        else:
            no_box = 0
            g = tuple(r["glyphs"])
            if g == prev:
                stable += 1
                if stable >= 2:
                    return ("dialogue", r)
            else:
                stable = 0
            prev = g
        time.sleep(1)
    return ("unsettled", r)


def night_series(wid, n=44, interval=0.3):
    """Capture the night walk: n native frames ~interval apart.
    Stops early once a dialogue box is up (e1 s0 reached)."""
    log("night_series_start", n=n, interval=interval)
    for i in range(n):
        t = time.time() - T0
        grab_native(f"night-{i:02d}.png")
        r = read_dialogue(str(OUT / f"night-{i:02d}.png"))
        box = r["box"] is not None
        log("night_frame", i=i, t=round(t, 2), box=box)
        if box:
            log("night_series_done_dialogue_up", i=i)
            return
        time.sleep(interval)
    log("night_series_done_timeout")


def main():
    sh(f"rm -rf {COPY}")
    sh(f"cp -a {ORIG} {COPY}")
    assert sha256(COPY / "FD2.EXE") == EXE_SHA
    assert sha256(COPY / "FD2.SAV") == SAV_SHA
    log("test_copy_ready_sha_ok")
    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n"
        "[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    logf = open(OUT / "dosbox.log", "w")
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", DOSBOX, "-conf", str(CONF)],
        stdout=logf, stderr=subprocess.STDOUT,
        env=dict(os.environ, DISPLAY=":99"), cwd=str(REPO))
    try:
        wid = find_window()
        assert wid, "DOSBox window did not appear"
        log("dosbox_window", wid=wid)
        for i in range(1, 61):
            grab_native(f"title-poll-{i:02d}.png")
            if md5_root() == TITLE_MD5:
                log("title_found", poll=i)
                break
            if i >= 8:
                key(wid, "Return")
            time.sleep(5)
        else:
            raise AssertionError("title never appeared")
        key(wid, "Return")
        log("start_pressed")
        for n in range(24):
            time.sleep(0.5)
            grab_native(f"walk-{n:02d}.png")
            if read_dialogue(str(OUT / f"walk-{n:02d}.png"))["box"]:
                log("walk_done_dialogue_up", shot=n)
                break
        in_forest_b = False
        page = 0
        while page < 140:
            tag = f"p{page:03d}"
            kind, r = settle_page(wid, tag)
            g = list(r["glyphs"]) if r and r["glyphs"] else []
            if kind == "dialogue":
                if not in_forest_b and g == S4B1:
                    in_forest_b = True
                    log("forestB_reached", page=page)
                if in_forest_b and g == S9B7:
                    log("s9b7_reached", page=page)
                    key(wid, "Return")
                    time.sleep(0.5)
                    night_series(wid)
                    log("done")
                    return 0
            else:
                log("scene_page", page=page, kind=kind)
                time.sleep(2)  # AGENTS.md lesson: re-check before Return
            key(wid, "Return")
            time.sleep(0.5)
            page += 1
        log("done_no_s9b7")
        return 1
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
        EV.close()


if __name__ == "__main__":
    sys.exit(main())
