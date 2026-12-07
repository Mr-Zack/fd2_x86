#!/usr/bin/env python3
"""T1 resume driver: continue the live run in the EXISTING DOSBox
window after the detect_box portrait bug was fixed.

Why: the original driver (t1_drive.py) ran steps 1-63, but from
step 50 on it misread dialogue pages whose bottom box carries a
portrait (hero, s5 b4 p1) as "no box" scenes -- detect_box measured
the fill fraction over the full box region (portrait + text ate
>50%), so the box was missed and no Return was ever pressed; the
game sat on s5 b4 p1 for ~110 s while the driver logged bogus
scenes #6-#19. read_dialogue.detect_box now measures the text area
only (bottom x95..311, top x8..223) with threshold 0.35, and
step-050 re-reads correctly as (33,5,4,0,55).

This script attaches to the running DOSBox window (id 2097163),
does NOT relaunch, does NOT touch the test copy or the original,
and appends to the same t1-drive.log / t1-events.jsonl (no
truncation). Step/scene numbering continues from the events file.
Times t are seconds since the original START (2026-12-03 08:12:41
local, from the first driver's log), computed from wall clock.
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import t1_drive as d  # noqa: E402

START_WALL = datetime(2026, 12, 3, 8, 12, 41)


def t_now():
    return (datetime.now() - START_WALL).total_seconds()


def main():
    ev_path = d.OUT / "t1-events.jsonl"
    step = scene_n = 0
    seen = []
    s5_seen = False
    for line in open(ev_path):
        e = json.loads(line)
        if e.get("kind") == "dialogue":
            step = max(step, e["step"])
            if e.get("hits"):
                seen.append(tuple(e["hits"][0][:3]))
                if tuple(e["hits"][0][:3]) == (33, 5, 11):
                    s5_seen = True
        elif e.get("kind") == "scene":
            step = max(step, e["step"])
            scene_n = max(scene_n, e["scene_n"])
    d.log("RESUME: attaching to running DOSBox; last step=%d scene_n=%d "
          "seen=%s" % (step, scene_n, seen))
    win = d.find_window()
    assert win, "no DOSBox window found"
    d.log("RESUME: window id=%s t=%.1fs" % (win, t_now()))

    dump = d.load_dump()
    scenes_after_s5 = 0
    while step < 150 and t_now() < 1500:
        step += 1
        settled = None
        prev_glyphs = None
        stable = 0
        r = root = nat = None
        for _ in range(12):
            root, nat = d.shot_pair("step-%03d" % step)
            if nat is None:
                time.sleep(1)
                continue
            r = d.read_dialogue(str(nat))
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
            d.log("step %d: never settled; pressing Return and moving on" % step)
            d.key("Return", win)
            time.sleep(1)
            continue
        kind, r, root, nat = settled
        t = t_now()
        if kind == "scene":
            scene_n += 1
            if s5_seen:
                scenes_after_s5 += 1
            d.log("step %d t=%.1fs: NO dialogue box (scene #%d)" % (step, t, scene_n))
            d.event({"kind": "scene", "step": step, "t": round(t, 1),
                     "scene_n": scene_n, "shot": root.name,
                     "native": nat.name if nat else None})
            changed = False
            base_md5 = d.md5_file(nat) if nat else ""
            for w in range(10):
                time.sleep(1)
                root2, nat2 = d.shot_pair("scene-%02d-%02d" % (scene_n, w))
                if nat2 is None:
                    continue
                r2 = d.read_dialogue(str(nat2))
                if r2["box"] is not None:
                    d.log("  scene #%d: dialogue box appeared after %ds" % (scene_n, w + 1))
                    changed = True
                    break
                if d.md5_file(nat2) != base_md5:
                    d.log("  scene #%d: frame changed after %ds (scripted motion)" % (scene_n, w + 1))
                    base_md5 = d.md5_file(nat2)
                    changed = True
                    for w2 in range(5):
                        time.sleep(1)
                        root3, nat3 = d.shot_pair("scene-%02d-%02d-b" % (scene_n, w2))
                        if nat3 and d.read_dialogue(str(nat3))["box"] is not None:
                            break
                    break
            if not changed:
                d.log("  scene #%d: static 10s, pressing Return" % scene_n)
                d.key("Return", win)
                time.sleep(1)
            continue
        hits = d.match(r["glyphs"], dump)
        d.log("step %d t=%.1fs: box=%s glyphs=%d hits=%s" % (
            step, t, r["box"], len(r["glyphs"]), hits))
        d.event({"kind": "dialogue", "step": step, "t": round(t, 1),
                 "box": r["box"], "rows": r["rows"], "glyphs": r["glyphs"],
                 "hits": hits, "shot": root.name,
                 "native": nat.name if nat else None})
        if hits:
            seen.append(hits[0][:3])
        d.key("Return", win)
        time.sleep(0.5)
        if seen and seen[-1] == (33, 5, 11) and not s5_seen:
            s5_seen = True
            d.log("last e33 block s5 b11 seen; watching for the battle/map transition")
            for w in range(6):
                time.sleep(5)
                root4, nat4 = d.shot_pair("after-s5b11-%d" % w)
                if nat4:
                    r4 = d.read_dialogue(str(nat4))
                    d.log("  after-s5b11 +%ds box=%s" % ((w + 1) * 5, r4["box"]))
                    if r4["box"] is None:
                        break
        if s5_seen and scenes_after_s5 >= 3:
            d.log("s5 b11 seen + %d post-s5 scenes recorded; ending loop" % scenes_after_s5)
            break

    d.log("loop ended: steps=%d scenes=%d seen-blocks=%s" % (step, scene_n, seen))
    d.event({"kind": "end", "steps": step, "scenes": scene_n,
             "seen": [list(s) for s in seen],
             "elapsed": round(t_now(), 1)})
    time.sleep(2)
    root, nat = d.shot_pair("final")
    d.log("final shot: %s" % root)
    import hashlib
    for p in (d.COPY / "FD2.SAV", d.COPY / "FD2.TMP"):
        d.log("copy after: %s sha=%s" % (p.name, hashlib.sha256(p.read_bytes()).hexdigest()[:16]))
    # stop DOSBox by window close (same session the first driver owned)
    d.sh(["xdotool", "windowclose", win])
    time.sleep(3)
    d.sh(["pkill", "-f", "dosbox-x -conf"])
    h = hashlib.sha256((d.ORIG / "FD2.EXE").read_bytes()).hexdigest()
    d.log("original FD2.EXE SHA still %s (expected %s)" % (h, d.EXE_SHA))
    assert h == d.EXE_SHA
    d.log("T1 RESUME DONE")


if __name__ == "__main__":
    main()
