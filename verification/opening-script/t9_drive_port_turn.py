#!/usr/bin/env python3
"""fd2-4 task 9 verification: port hero turn after the night walk.

Drives the port to s9b7, presses Return, then captures the hero
turn densely (~0.2 s) after the walk-in. Prints the hero icon per
frame plus the other three figures, so the facing-base sequence
([4,10,4,1]) and the shared phase offset can be derived.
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
OUT = REPO / "verification" / "opening-script" / "t9-turn-port"
RUNLOG = OUT / "port-turn-run.log"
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
        # walk and capture the turn densely after the walk-in.
        assert waitfor(r"dialogue entry 32 sub 9 block 1/", 30), "no s9"
        assert advance_to(32, 9, 7), "no s9 end"
        key("Return")  # night walk starts now
        t_night = time.time()
        # walk-in ends ~5.9 s after the Return (0.5+1.3+1.4+0.4+~2.3);
        # the turn is the next ~2.2 s. Start dense capture at 5.4 s.
        time.sleep(5.4)
        icons = load_icons_all()
        rgb = np.stack([ic[0] for ic in icons])
        msk = np.stack([ic[1] for ic in icons])
        wr = msk.sum(axis=(1, 2))

        def match_at(fr, x, y, cands):
            patch = fr[y:y + 24, x:x + 24]
            eq = (patch[None, :, :, :] == rgb[cands]) & msk[cands][:, :, :, None]
            sc = eq.sum(axis=(1, 2, 3)) // 3
            i = int(sc.argmax())
            return cands[i], int(sc[i]), int(wr[cands[i]])

        for i in range(16):
            p = OUT / f"turn-{i:02d}.png"
            sh(f"DISPLAY=:99 import -window root {p}")
            root = np.asarray(Image.open(p).convert("RGB"))
            nat = root[184:584, 192:832][::2, ::2]
            Image.fromarray(nat.astype("uint8")).save(p)
            fr = nat.astype(np.int16)
            h, hs, hw = match_at(fr, 76, 46, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
            g, gs, gw = match_at(fr, 148, 70, [117, 118, 119])
            f, fs, fw = match_at(fr, 100, 94, [54, 55, 56])
            w, ws, ww = match_at(fr, 172, 118, [366, 367, 368])
            print(f"turn-{i:02d} t={time.time() - t_night:.2f} hero={h}({hs}/{hw}) "
                  f"girl={g}({gs}/{gw}) friend={f}({fs}/{fw}) helm={w}({ws}/{ww})", flush=True)
        print("DONE", flush=True)

    finally:
        sh("pkill -x fd2x86 2>/dev/null; sleep 1")


if __name__ == "__main__":
    sys.exit(main())
