#!/usr/bin/env python3
"""T2 comparison: port hall walk + s0 dialogue vs the original (T1 run2).

Runs the port live on Xvfb :99 (title -> START -> walk -> s0 dialogue),
captures all 7 dialogue pages (b0, b1, b2, b3p1, b3p2, b4, b5) as
320x200 native frames (cropped from the root screenshot using the
window's actual geometry), and compares each against the matching
T1 run2 original frame (verification/opening-script/run2/native/
step-001..007-native.png).

Also checks the walk dump frames against the map32 render at the
model camera (background check, sprites excluded).

Reports, per page: full-frame exact match, visible-background match
(the half opposite the dialogue box, sprites excluded), and the
hero/guard template matches. The hero's dialogue icon is the idle
icon at dialogue start (phase-dependent: 6/7/8 -- run1/run2 show 7,
the D2 burst shows 8), so the icon is reported, not asserted to be 8.
The dialogue box frame + portrait are T3 scope (pre-existing
DialogRenderer behaviour, unchanged by T2) and are reported
separately, not counted as T2 failures.

Run from the repo root: python3 verification/opening-script/t2_compare.py
Exits 0 only if the visible backgrounds match at >=85% and the hero /
guards template-match exactly (diff 0) on every page where visible.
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
RUN2 = REPO / "verification" / "opening-script" / "run2" / "native"
OUT = REPO / "verification" / "opening-script" / "t2-compare"
sys.path.insert(0, str(REPO / "verification" / "f4-map"))
sys.path.insert(0, str(REPO / "verification" / "f2-render"))
sys.path.insert(0, str(REPO / "verification" / "opening-script"))
from guard_probe import load_icons_all  # noqa: E402

# run2 step -> (block index, page label, side). Side from the T1
# per-page table: b0 bottom, b1 top, b2 bottom, b3 top (2 pages),
# b4 top, b5 bottom.
PAGES = [
    ("step-001", 0, "b0", "bottom"),
    ("step-002", 1, "b1", "top"),
    ("step-003", 2, "b2", "bottom"),
    ("step-004", 3, "b3p1", "top"),
    ("step-005", 3, "b3p2", "top"),
    ("step-006", 4, "b4", "top"),
    ("step-007", 5, "b5", "bottom"),
]
# Per-page camera Y (T1): b0 476, b1 92, b2 356, b3 92, b4 92, b5 356.
CAM_Y = [476, 92, 356, 92, 92, 356]


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, **kw)


def win_geom(name_pat):
    """(x, y, w, h) of the first visible window matching name_pat."""
    r = sh(f"DISPLAY=:99 xdotool search --onlyvisible --name '{name_pat}'")
    wid = r.stdout.split()
    if not wid:
        return None
    r = sh(f"DISPLAY=:99 xdotool getwindowgeometry {wid[0]}")
    m = re.search(r"Position: (\d+),(\d+)", r.stdout)
    g = re.search(r"Geometry: (\d+)x(\d+)", r.stdout)
    if not m or not g:
        return None
    return (int(m.group(1)), int(m.group(2)),
            int(g.group(1)), int(g.group(2)))


def grab_native(path, geom):
    """Root screenshot -> 320x200 native frame via the window geometry."""
    x, y, w, h = geom
    raw = OUT / "raw-root.png"
    sh(f"DISPLAY=:99 import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    game = root[y:y + h, x:x + w]
    assert game.shape[0] == 400 and game.shape[1] == 640, game.shape
    Image.fromarray(game[::2, ::2]).save(path)
    return path


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    log_path = OUT / "t2-port-run.log"
    logf = open(log_path, "w")
    env = dict(os.environ, DISPLAY=":99",
               FD2X86_WALK_DUMP_DIR=str(OUT / "walk-steps"))
    # Fresh walk dumps.
    sh(f"rm -rf {OUT / 'walk-steps'}")
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL",
         str(REPO / "build-final" / "fd2x86"), "--quit-after-ms", "90000"],
        stdout=logf, stderr=subprocess.STDOUT, env=env,
        cwd=str(REPO))
    try:
        # Wait for the title window.
        geom = None
        for _ in range(15):
            geom = win_geom(r"FD2 \(native port\) - title")
            if geom:
                break
            time.sleep(1)
        assert geom, "title window did not appear"
        print("title window geometry:", geom)
        # The window can exist in X before the SDL event loop starts
        # polling (and the port's stdout is block-buffered to a file,
        # so without stdbuf the log lines below would never appear in
        # time). Wait for the port's own "window open" line, exactly
        # like test-start-flow.sh, before sending any key.
        t0 = time.time()
        while time.time() - t0 < 15:
            if "window 640x400 open" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("title window never opened (log)")
        time.sleep(1)
        sh("DISPLAY=:99 xdotool search --onlyvisible --name "
           "'FD2 \\(native port\\) - title' key Return")
        # Confirm the key landed before waiting on the dialogue.
        t0 = time.time()
        while time.time() - t0 < 10:
            if "menu action: START" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("START confirm never registered")
        # Wait for the dialogue (box at ~9 s after START).
        t0 = time.time()
        while time.time() - t0 < 25:
            if "opening dialogue block 1/6" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("dialogue block 1 never started")
        print("dialogue started at %.1f s after START" % (time.time() - t0))
        # Capture the 7 pages.
        for i, (step, bi, label, side) in enumerate(PAGES):
            time.sleep(2.5)  # let the page finish typing
            geom = win_geom(r"FD2 \(native port\) - title")
            assert geom, "title window vanished at page %s" % label
            p = OUT / ("port-%s.png" % label)
            grab_native(p, geom)
            print("captured %s -> %s" % (label, p.name))
            sh("DISPLAY=:99 xdotool search --onlyvisible --name "
               "'FD2 \\(native port\\) - title' key Return")
            time.sleep(0.3)
        # Wait for the program to enter map 3, then exit.
        t0 = time.time()
        while time.time() - t0 < 15:
            if "entering map 3" in log_path.read_text():
                break
            time.sleep(0.5)
        print("entered map 3:",
              "entering map 3" in log_path.read_text())
    finally:
        try:
            # By now the port is near its own 90 s quit-after-ms; 60 s
            # is plenty. Line-buffered (stdbuf) logging means killing
            # it here loses no log lines.
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
    print("program exit code:", proc.returncode)
    print("--- comparison vs T1 run2 originals ---")
    icons = load_icons_all()
    m32 = np.asarray(Image.open(
        REPO / "verification" / "f4-map" / "allmaps" / "map32.png"
        ).convert("RGB"))

    def icon_match(frame, idx, x, y):
        rgb, m = icons[idx]
        patch = frame[y:y + 24, x:x + 24]
        return int(((patch == rgb) & m[:, :, None]).sum() // 3), int(m.sum())

    fails = 0
    for step, bi, label, side in PAGES:
        port = np.asarray(Image.open(
            OUT / ("port-%s.png" % label)).convert("RGB")).astype(np.int16)
        orig = np.asarray(Image.open(
            RUN2 / ("%s-native.png" % step)).convert("RGB")).astype(np.int16)
        full = float((np.all(port == orig, axis=2)).mean())
        # Visible background: the half opposite the dialogue box,
        # excluding the sprites drawn in that half.
        if side == "bottom":
            rows = slice(0, 100)
            sprites = []
            if bi == 0:
                sprites = [(124, 22), (52, 22), (220, 22)]
        else:
            rows = slice(100, 200)
            sprites = []
        m = np.zeros((200, 320), dtype=bool)
        m[rows, :] = True
        for (x, y) in sprites:
            m[y:y + 24, x:x + 24] = False
        bg = float((np.all(port == orig, axis=2))[m].mean())
        line = ("%s (%s, camY %d): full %.3f  visible-bg %.3f"
                % (label, side, CAM_Y[bi], full, bg))
        # Hero / guards on the pages where visible.
        if bi == 0:
            best = max(((icon_match(port, i, 124, 22)[0], i)
                        for i in (6, 7, 8)))
            line += "  hero icon %d (%d/%d)" % (
                best[1], best[0], icon_match(port, best[1], 124, 22)[1])
            if best[0] != icon_match(port, best[1], 124, 22)[1]:
                fails += 1
                line += " MISMATCH"
            for (gx, gname) in ((52, "guardL"), (220, "guardR")):
                s, wr = icon_match(port, 817, gx, 22)
                if s != wr:
                    # Try the animator neighbours (phase-dependent).
                    s2, _ = icon_match(port, 816, gx, 22)
                    s3, _ = icon_match(port, 818, gx, 22)
                    s = max(s, s2, s3)
                line += "  %s %d/%d" % (gname, s, wr)
                if s != wr:
                    fails += 1
                    line += " MISMATCH"
        if bi in (2, 5):
            for (gx, gname) in ((52, "guardL"), (220, "guardR")):
                got = None
                for cand in (827, 828, 829, 830):
                    s, wr = icon_match(port, cand, gx, 22)
                    if s == wr:
                        got = cand
                        break
                line += "  %s icon %s" % (gname, got)
                if got is None:
                    fails += 1
                    line += " MISMATCH"
        if bg < 0.85:
            fails += 1
            line += "  LOW-BG"
        print(line)
        # Side-by-side image for the report.
        combo = np.zeros((200, 640, 3), dtype=np.uint8)
        combo[:, :320] = port.astype(np.uint8)
        combo[:, 320:] = orig.astype(np.uint8)
        Image.fromarray(combo).save(OUT / ("side-%s.png" % label))
    # Walk background check: port dump frames vs the static map32
    # render at the model camera (sprites excluded).
    print("--- walk background vs static map32 ---")
    walk_dir = OUT / "walk-steps"
    worst = 1.0
    for f, cam_y in ((0, 812), (25, 812), (44, 812), (80, 668), (128, 476)):
        p = walk_dir / ("step-%03d.ppm" % f)
        if not p.exists():
            print("walk frame %d missing" % f)
            fails += 1
            continue
        fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
        bg = m32[cam_y:cam_y + 200, 68:388].astype(np.int16)
        m = np.ones((200, 320), dtype=bool)
        hero_y = max(22, 198 - 4 * f)
        m[hero_y:hero_y + 24, 124:148] = False
        if cam_y <= 522:  # upper guards visible
            gy = 498 - cam_y
            for gx in (52, 220):
                m[gy:gy + 24, gx:gx + 24] = False
        frac = float((np.all(fr == bg, axis=2))[m].mean())
        worst = min(worst, frac)
        print("walk tick %3d camY %3d: background %.4f" % (f, cam_y, frac))
        if frac < 0.99:
            fails += 1
    print("worst walk background: %.4f" % worst)
    print("T2-COMPARE:", "FAIL (%d)" % fails if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
