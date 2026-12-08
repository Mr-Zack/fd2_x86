#!/usr/bin/env python3
"""Focused original driver: hall walk -> e33 s0 dialogue -> stairs walk.
Captures the king/queen at the hall top during the STAIRS WALK
(camera 68,92, no dialogue box). Original-only; never touches the port.
Outputs to verification/opening-script/hall-kingqueen/."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "hall-kingqueen"
SHOTS = OUT / "shots"
NATIVE = OUT / "native"
COPY = Path("/tmp/fd2-hall-copy")
CONF = OUT / "dosbox-fd2-hall.conf"
ORIG = Path("/home/hatch/workspace/fd2")
TITLE_MD5 = "51c2b6490887e2b9ac75abaa72bd2c0f"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
DISPLAY = ":99"
DOSBOX = "/home/hatch/workspace/tools/dosbox-x/bin/dosbox-x"

sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from read_dialogue import read_frame as read_dialogue  # noqa: E402
from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    with open(OUT / "drive.log", "a") as f:
        f.write(line + "\n")


def event(obj):
    with open(OUT / "events.jsonl", "a") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def md5_file(p):
    return hashlib.md5(Path(p).read_bytes()).hexdigest()


def root_shot(name):
    p = SHOTS / name
    r = sh(["import", "-window", "root", str(p)],
           env={**os.environ, "DISPLAY": DISPLAY})
    if r.returncode != 0:
        log("import failed for %s: %s" % (name, r.stderr.strip()))
        return None
    return p


def to_native(root_path):
    im = np.asarray(Image.open(root_path).convert("RGB"))
    if im.shape[:2] != (768, 1024):
        log("unexpected root size %s for %s" % (im.shape, root_path))
        return None
    game = im[201:601, 192:832]
    assert game.shape == (400, 640, 3), game.shape
    nat = game[::2, ::2]
    p = NATIVE / (Path(root_path).stem + "-native.png")
    Image.fromarray(nat).save(p)
    return p


def shot_pair(tag):
    root = root_shot(tag + ".png")
    if root is None:
        return None, None
    return root, to_native(root)


def key(k, win):
    sh(["xdotool", "key", "--window", win, k],
       env={**os.environ, "DISPLAY": DISPLAY})


def find_window():
    for _ in range(10):
        r = sh(["xdotool", "search", "--name", "DOSBox"],
               env={**os.environ, "DISPLAY": DISPLAY})
        wins = r.stdout.split()
        for w in wins:
            n = sh(["xdotool", "getwindowname", w],
                   env={**os.environ, "DISPLAY": DISPLAY}).stdout
            if "FD2" in n and "Quit" not in n:
                return w
        time.sleep(1)
    return None


def settle_page(win, tag, timeout=15):
    """Poll 1s apart until the dialogue glyphs stop changing (2 stable
    polls) or no box is present. Returns (kind, read_result, native)."""
    prev = None
    stable = 0
    for _ in range(timeout):
        root, nat = shot_pair(tag)
        if nat is None:
            time.sleep(1)
            continue
        r = read_dialogue(str(nat))
        if r["box"] is None:
            return ("scene", r, nat)
        g = tuple(r["glyphs"])
        if g == prev:
            stable += 1
            if stable >= 2:
                return ("dialogue", r, nat)
        else:
            stable = 0
        prev = g
        time.sleep(1)
    return ("unsettled", r if 'r' in dir() else None, nat)


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    NATIVE.mkdir(parents=True, exist_ok=True)
    (OUT / "drive.log").write_text("")
    (OUT / "events.jsonl").write_text("")
    t_start = time.monotonic()

    assert ORIG.joinpath("FD2.EXE").exists()
    h = hashlib.sha256((COPY / "FD2.EXE").read_bytes()).hexdigest()
    assert h == EXE_SHA, "copy EXE SHA mismatch"
    log("test copy OK: %s" % COPY)

    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    log("config written")

    sh(["pkill", "-f", "dosbox-x -conf"])
    time.sleep(1)
    env = {**os.environ, "DISPLAY": DISPLAY}
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", DOSBOX, "-conf", str(CONF)],
        stdout=open(OUT / "dosbox.log", "w"),
        stderr=subprocess.STDOUT, env=env)
    log("dosbox launched pid=%d" % proc.pid)
    win = find_window()
    assert win, "no DOSBox window appeared"
    log("dosbox window id=%s" % win)

    # --- wait for title ---
    title_at = None
    for i in range(1, 61):
        root, _ = shot_pair("title-poll-%02d" % i)
        m = md5_file(root) if root else "?"
        if m == TITLE_MD5:
            title_at = time.monotonic()
            log("TITLE at poll %d (%.1fs after launch)" % (i, title_at - t_start))
            break
        if i >= 8:
            key("Return", win)
            log("title poll %d: Return to advance intro" % i)
        time.sleep(5)
    assert title_at, "title never appeared"
    event({"kind": "title", "t": round(title_at - t_start, 1)})

    # --- START ---
    t0 = time.monotonic()
    key("Return", win)
    log("START pressed (Return on title)")
    event({"kind": "start", "t": 0})

    # --- Phase A: walk, 0.5s shots for 12s ---
    for n in range(24):
        time.sleep(0.5)
        root, nat = shot_pair("walk-%02d" % n)
        if nat:
            r = read_dialogue(str(nat))
            if r["box"]:
                log("walk shot %02d: dialogue box already up" % n)
                break
    log("walk capture done t=%.1fs" % (time.monotonic() - t0))

    # --- Phase B: e33 s0 dialogue, 7 pages ---
    pages = ["s0b0", "s0b1", "s0b2", "s0b3p1", "s0b3p2", "s0b4", "s0b5"]
    for pg in pages:
        kind, r, nat = settle_page(win, pg, timeout=15)
        if kind == "dialogue":
            log("%s settled: box=%s glyphs=%d" % (pg, r["box"], len(r["glyphs"])))
            event({"kind": "dialogue", "page": pg, "box": r["box"],
                   "glyphs": r["glyphs"], "t": round(time.monotonic() - t0, 1)})
        else:
            log("%s: kind=%s (no settled dialogue!)" % (pg, kind))
            event({"kind": "dialogue-missing", "page": pg, "result": kind,
                   "t": round(time.monotonic() - t0, 1)})
        key("Return", win)
        time.sleep(0.5)
    log("s0 dialogue done t=%.1fs" % (time.monotonic() - t0))

    # --- Phase C: stairs walk, 0.5s shots until s1 box appears ---
    s1_seen = 0
    for n in range(30):
        time.sleep(0.5)
        root, nat = shot_pair("stairs-%02d" % n)
        if nat is None:
            continue
        r = read_dialogue(str(nat))
        if r["box"]:
            log("stairs shot %02d: s1 dialogue box up (box=%s)" % (n, r["box"]))
            s1_seen += 1
            if s1_seen >= 2:
                break
        else:
            log("stairs shot %02d: no box (walk)" % n)
    log("stairs capture done t=%.1fs" % (time.monotonic() - t0))

    # --- Phase D: 2-3 s1 dialogue pages ---
    for pg in ["s1b0", "s1b1", "s1b2"]:
        kind, r, nat = settle_page(win, pg, timeout=15)
        if kind == "dialogue":
            log("%s settled: box=%s glyphs=%d" % (pg, r["box"], len(r["glyphs"])))
            event({"kind": "dialogue", "page": pg, "box": r["box"],
                   "glyphs": r["glyphs"], "t": round(time.monotonic() - t0, 1)})
        else:
            log("%s: kind=%s" % (pg, kind))
        key("Return", win)
        time.sleep(0.5)
    log("s1 capture done t=%.1fs" % (time.monotonic() - t0))

    time.sleep(1)
    root, nat = shot_pair("final")
    log("final shot: %s" % root)
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log("dosbox stopped (rc=%s)" % proc.returncode)
    h = hashlib.sha256((ORIG / "FD2.EXE").read_bytes()).hexdigest()
    log("original FD2.EXE SHA still %s (expected %s)" % (h, EXE_SHA))
    assert h == EXE_SHA
    log("HALL DRIVER DONE")


if __name__ == "__main__":
    main()
