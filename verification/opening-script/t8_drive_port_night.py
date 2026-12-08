#!/usr/bin/env python3
"""fd2-4 task 8 regression check: night-walk dark cluster still bobs.

Drives the port to s9b7, presses Return, then captures the dark
cluster (t < 0.5 s + fade-out) at ~0.3 s intervals. The cluster is
supposed to bob through the shared animator (task 5); the task-8
freeze must NOT freeze it (freezePerBlock=false on that path).
Prints the hero icon per frame; it must change across frames.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, "/home/hatch/workspace/fd2_x86/verification/opening-script")
from guard_probe import load_icons_all

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t8-freeze"
RUNLOG = OUT / "night-run.log"
NAME = r"FD2 \(native port\) - title"
T0 = time.time()


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def key(k):
    sh(f"DISPLAY=:99 xdotool search --onlyvisible --name '{NAME}' key {k}")


def log_text():
    return RUNLOG.read_text(errors="replace") if RUNLOG.exists() else ""


def waitfor(pat, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if re.search(pat, log_text()):
            return True
        time.sleep(0.5)
    return False


def advance_to(entry, sub, target, timeout=90):
    pat = rf"dialogue entry {entry} sub {sub} block {target}/"
    t0 = time.time()
    while time.time() - t0 < timeout:
        if re.search(pat, log_text()):
            return True
        key("Return")
        time.sleep(1.0)
    return False


def main():
    sh("pkill -x fd2x86 2>/dev/null; sleep 1")
    RUNLOG.write_text("")
    import os
    env = dict(os.environ, DISPLAY=":99",
               PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:" + os.environ.get("PATH", ""))
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", "./build/fd2x86", "--quit-after-ms", "900000"],
        stdout=open(RUNLOG, "w"), stderr=subprocess.STDOUT,
        env={**env, "FD2X86_TYPE_MS": "5"}, cwd=str(REPO))
    try:
        assert waitfor(r"window 640x400 open", 15), "no window"
        time.sleep(1)
        key("Return")
        assert waitfor(r"opening walk complete", 20), "no walk"
        assert waitfor(r"dialogue entry 33 sub 0 block 1/6", 20), "no s0"
        assert advance_to(33, 0, 6), "no s0b5"
        time.sleep(2)
        key("Return")
        assert waitfor(r"stairs walk complete", 20), "no stairs"
        assert advance_to(33, 1, 13), "no s1 end"
        key("Return")
        time.sleep(1.0)
        assert waitfor(r"fade complete", 40), "no fade"
        for sub, total in [(2, 5), (3, 4), (4, 1), (5, 12)]:
            assert waitfor(rf"dialogue entry 33 sub {sub} block 1/", 20), f"no wild s{sub}"
            assert advance_to(33, sub, total), f"no wild s{sub} end"
            key("Return")
            time.sleep(1.0)
        for sub in [0, 1, 2]:
            assert waitfor(rf"dialogue entry 32 sub {sub} block 1/", 30), f"no forestA s{sub}"
            m = re.search(rf"dialogue entry 32 sub {sub}: (\d+) blocks", log_text())
            total = int(m.group(1)) if m else None
            assert total, f"no count s{sub}"
            assert advance_to(32, sub, total), f"no forestA s{sub} end"
            key("Return")
            time.sleep(1.0)
        # s3-s8: advance through (no capture, just navigate)
        for sub in [3, 4, 5, 6, 7, 8]:
            assert waitfor(rf"dialogue entry 32 sub {sub} block 1/", 30), f"no s{sub}"
            m = re.search(rf"dialogue entry 32 sub {sub}: (\d+) blocks", log_text())
            total = int(m.group(1)) if m else None
            assert total, f"no count s{sub}"
            assert advance_to(32, sub, total), f"no s{sub} end"
            key("Return")
            time.sleep(1.0)
        # s9: reach block 7, then press Return to start the night
        # walk and capture IMMEDIATELY (the dark cluster is only
        # visible for the first ~1.8 s: 0.5 s hold + 1.3 s fade-out).
        assert waitfor(r"dialogue entry 32 sub 9 block 1/", 30), "no s9"
        assert advance_to(32, 9, 7), "no s9 end"
        key("Return")  # night walk starts now
        icons = load_icons_all()
        rgb = np.stack([ic[0] for ic in icons])
        msk = np.stack([ic[1] for ic in icons])
        wr = msk.sum(axis=(1, 2))

        def match_at(fr, x, y, cands):
            patch = fr[y:y + 24, x:x + 24]
            eq = (patch[None, :, :, :] == rgb[cands]) & msk[cands][:, :, :, None]
            s = eq.sum(axis=(1, 2, 3)) // 3
            i = int(s.argmax())
            return cands[i], int(s[i]), int(wr[cands[i]])

        hero_seq = []
        for i in range(6):
            p = OUT / f"night-{i}.png"
            sh(f"DISPLAY=:99 import -window root {p}")
            root = np.asarray(Image.open(p).convert("RGB"))
            nat = root[184:584, 192:832][::2, ::2]
            Image.fromarray(nat.astype("uint8")).save(p)
            fr = nat.astype(np.int16)
            # hero at screen (124,78), front base 1 -> {0,1,2}
            h, hs, hw = match_at(fr, 124, 78, [0, 1, 2])
            hero_seq.append(h)
            print(f"night-{i} hero={h}({hs}/{hw})", flush=True)
            time.sleep(0.3)
        print("HERO SEQ:", hero_seq, flush=True)
        print("BOBBING" if len(set(hero_seq)) > 1 else "FROZEN?", flush=True)
        return 0
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
