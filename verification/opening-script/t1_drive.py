#!/usr/bin/env python3
"""T1 live driver: run the original FD2 in DOSBox-X from START and record
the whole opening flow (hall walk -> king dialogue -> transition ->
wild friend dialogue -> ... -> battle trigger).

Safety: original ~/workspace/fd2 is NEVER mounted; only the test copy
/tmp/fd2-t1-copy (cp -a, diff-verified, SHA-verified) is mounted.
No mail, no GitHub, no port code touched.

Method (see verification/opening-script/T1-PLAN.md):
- Wait for the title (root-screenshot MD5 51c2b649..., Return advances
  intro scenes, same as F4 wait_title.sh / F6 drives).
- START (Return), then 0.5 s screenshots for 12 s (walk + idle).
- Dialogue loop: after each Return, poll 1 s apart until the visible
  text stops changing (typewriter settled, incl. 0xFFFD pauses), then
  record the settled native frame + read it with read_dialogue.py
  (exact glyph template matching vs fdtext-dump.json). No-box scenes
  are recorded as scenes and polled without keys first (scripted
  walks auto-advance); a Return is pressed only after 10 s static.
- Stops when all 41 e33 blocks (s0..s5) have been seen in order AND
  the tactical map (map 3) is reached, or after 150 steps / 25 min.

Outputs: shots/ (root 1024x768 PNGs), native/ (320x200 PNGs),
t1-events.jsonl (one JSON object per recorded step/scene),
t1-drive.log (human log). Run from the repo root.
"""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script"
SHOTS = OUT / "shots"
NATIVE = OUT / "native"
COPY = Path("/tmp/fd2-t1-copy")
CONF = OUT / "dosbox-fd2-t1.conf"
ORIG = Path("/home/hatch/workspace/fd2")
TITLE_MD5 = "51c2b6490887e2b9ac75abaa72bd2c0f"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
DISPLAY = ":99"

sys.path.insert(0, str(OUT))
from read_dialogue import read_frame as read_dialogue, match, load_dump  # noqa: E402
from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402


def sh(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    with open(OUT / "t1-drive.log", "a") as f:
        f.write(line + "\n")


def event(obj):
    with open(OUT / "t1-events.jsonl", "a") as f:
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
    """Crop the DOSBox game area to a 320x200 native frame."""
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
    # NOTE (T1 run2): a killed DOSBox can leave a "Quit DOSBox-X warning"
    # dialog window on Xvfb with no pid; it sorts first in xdotool
    # search and swallows all keys + covers the game in screenshots.
    # Always pick the real game window (title contains "FD2").
    for _ in range(10):
        r = sh(["xdotool", "search", "--name", "DOSBox"],
               env={**os.environ, "DISPLAY": DISPLAY})
        wins = r.stdout.split()
        for w in wins:
            n = sh(["xdotool", "getwindowname", w],
                   env={**os.environ, "DISPLAY": DISPLAY}).stdout
            if "FD2" in n and "Quit" not in n:
                return w
        if wins:
            # no game window yet (only a stale dialog?) -- wait/retry
            pass
        time.sleep(1)
    return None


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    NATIVE.mkdir(parents=True, exist_ok=True)
    (OUT / "t1-drive.log").write_text("")
    (OUT / "t1-events.jsonl").write_text("")
    t_start = time.monotonic()

    # --- test copy (never the original) ---
    assert ORIG.joinpath("FD2.EXE").exists()
    if COPY.exists():
        sh(["rm", "-rf", str(COPY)])
    r = sh(["cp", "-a", str(ORIG), str(COPY)])
    assert r.returncode == 0, r.stderr
    r = sh(["diff", "-r", str(ORIG), str(COPY)])
    assert r.returncode == 0, "copy differs from original!"
    h = hashlib.sha256((COPY / "FD2.EXE").read_bytes()).hexdigest()
    assert h == EXE_SHA, "copy EXE SHA mismatch: %s" % h
    log("test copy ready: %s (diff -r clean, EXE SHA ok)" % COPY)
    for p in (COPY / "FD2.SAV", COPY / "FD2.TMP"):
        log("copy before: %s sha=%s" % (p.name, hashlib.sha256(p.read_bytes()).hexdigest()[:16]))

    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    log("config written: %s" % CONF)

    # --- kill stale DOSBox, launch ---
    sh(["pkill", "-f", "dosbox-x -conf"])
    time.sleep(1)
    env = {**os.environ, "DISPLAY": DISPLAY}
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", "/usr/bin/dosbox-x", "-conf", str(CONF)],
        stdout=open(OUT / "t1-dosbox.log", "w"),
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
        log("title poll %d md5=%s" % (i, m))
        if m == TITLE_MD5:
            title_at = time.monotonic()
            log("TITLE at poll %d (%.1fs after launch)" % (i, title_at - t_start))
            break
        if i >= 8:
            key("Return", win)
            log("title poll %d: Return to advance intro" % i)
        time.sleep(5)
    assert title_at, "title never appeared"
    event({"kind": "title", "t": round(title_at - t_start, 1),
           "poll": i})

    # --- START ---
    t0 = time.monotonic()
    key("Return", win)
    log("START pressed (Return on title) t0=%.1f" % (t0 - t_start))
    event({"kind": "start", "t": round(t0 - t_start, 1)})

    # --- Phase A: walk, 0.5 s shots for 12 s ---
    for n in range(24):
        time.sleep(0.5)
        root, nat = shot_pair("walk-%02d" % n)
        log("walk shot %02d t=%.1fs" % (n, time.monotonic() - t0))
        if nat:
            r = read_dialogue(str(nat))
            if r["box"]:
                log("  walk shot %02d: dialogue box already up (%s)" % (n, r["box"]))
                break
    log("walk capture done t=%.1fs" % (time.monotonic() - t0))

    # --- Phase B: dialogue / scene loop ---
    dump = load_dump()
    seen = []          # (entry, sub, block) per settled page
    scene_n = 0
    scenes_after_s5 = 0
    step = 0
    s5_seen = False
    while step < 150 and time.monotonic() - t0 < 1500:
        step += 1
        # settle: poll 1 s apart until the visible glyphs stop changing
        settled = None
        prev_glyphs = None
        stable = 0
        r = root = nat = None
        for _ in range(12):
            root, nat = shot_pair("step-%03d" % step)
            if nat is None:
                time.sleep(1)
                continue
            r = read_dialogue(str(nat))
            if r["box"] is None:
                settled = ("scene", r, root, nat)
                break
            g = tuple(r["glyphs"])
            if g == prev_glyphs:
                stable += 1
                if stable >= 2:
                    settled = ("dialogue", r, root, nat)
                    break
            else:
                stable = 0
            prev_glyphs = g
            time.sleep(1)
        if settled is None:
            log("step %d: never settled (no usable frame); pressing Return and moving on" % step)
            key("Return", win)
            time.sleep(1)
            continue
        kind, r, root, nat = settled
        t = time.monotonic() - t0
        if kind == "scene":
            scene_n += 1
            if s5_seen:
                scenes_after_s5 += 1
            log("step %d t=%.1fs: NO dialogue box (scene #%d)" % (step, t, scene_n))
            event({"kind": "scene", "step": step, "t": round(t, 1),
                   "scene_n": scene_n, "shot": root.name,
                   "native": nat.name if nat else None})
            # poll without keys: scripted walks auto-advance.
            changed = False
            base_md5 = md5_file(nat) if nat else ""
            for w in range(10):
                time.sleep(1)
                root2, nat2 = shot_pair("scene-%02d-%02d" % (scene_n, w))
                if nat2 is None:
                    continue
                r2 = read_dialogue(str(nat2))
                if r2["box"] is not None:
                    log("  scene #%d: dialogue box appeared after %ds" % (scene_n, w + 1))
                    changed = True
                    break
                if md5_file(nat2) != base_md5:
                    log("  scene #%d: frame changed after %ds (scripted motion)" % (scene_n, w + 1))
                    base_md5 = md5_file(nat2)
                    changed = True
                    # keep watching a little longer for the box
                    for w2 in range(5):
                        time.sleep(1)
                        root3, nat3 = shot_pair("scene-%02d-%02d-b" % (scene_n, w2))
                        if nat3 and read_dialogue(str(nat3))["box"] is not None:
                            break
                    break
            if not changed:
                log("  scene #%d: static 10s, pressing Return" % scene_n)
                key("Return", win)
                time.sleep(1)
            continue
        # dialogue page settled
        hits = match(r["glyphs"], dump)
        log("step %d t=%.1fs: box=%s glyphs=%d hits=%s" % (
            step, t, r["box"], len(r["glyphs"]), hits))
        event({"kind": "dialogue", "step": step, "t": round(t, 1),
               "box": r["box"], "rows": r["rows"], "glyphs": r["glyphs"],
               "hits": hits, "shot": root.name,
               "native": nat.name if nat else None})
        if hits:
            seen.append(hits[0][:3])
        # stop check: all 41 e33 blocks seen in order, then map reached?
        # (checked after the Return below; here just advance)
        key("Return", win)
        time.sleep(0.5)
        # battle/map check: after s5 b11, a Return should leave dialogue;
        # detect map by "no box for a while + grass/map pixels" is done
        # by the scene branch on the next iteration.
        if seen and seen[-1] == (33, 5, 11) and not s5_seen:
            s5_seen = True
            log("last e33 block s5 b11 seen; watching for the battle/map transition")
            # give the transition up to 30 s, then fall through to scene loop
            for w in range(6):
                time.sleep(5)
                root4, nat4 = shot_pair("after-s5b11-%d" % w)
                if nat4:
                    r4 = read_dialogue(str(nat4))
                    log("  after-s5b11 +%ds box=%s" % ((w + 1) * 5, r4["box"]))
                    if r4["box"] is None:
                        break
            # continue the main loop: it will record the map scene
        # hard stop once s5 b11 has been seen and 3 post-s5 scenes recorded
        if s5_seen and scenes_after_s5 >= 3:
            log("s5 b11 seen + %d post-s5 scenes recorded; ending loop" % scenes_after_s5)
            break

    log("loop ended: steps=%d scenes=%d seen-blocks=%s" % (step, scene_n, seen))
    event({"kind": "end", "steps": step, "scenes": scene_n,
           "seen": [list(s) for s in seen],
           "elapsed": round(time.monotonic() - t0, 1)})

    # --- final stills + shutdown ---
    time.sleep(2)
    root, nat = shot_pair("final")
    log("final shot: %s" % root)
    for p in (COPY / "FD2.SAV", COPY / "FD2.TMP"):
        log("copy after: %s sha=%s" % (p.name, hashlib.sha256(p.read_bytes()).hexdigest()[:16]))
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log("dosbox stopped (rc=%s); original untouched, check:" % proc.returncode)
    h = hashlib.sha256((ORIG / "FD2.EXE").read_bytes()).hexdigest()
    log("original FD2.EXE SHA still %s (expected %s)" % (h, EXE_SHA))
    assert h == EXE_SHA
    log("T1 DRIVE DONE")


if __name__ == "__main__":
    main()
