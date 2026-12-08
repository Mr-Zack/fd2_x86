#!/usr/bin/env python3
"""fd2-4 task 8 PORT verification: per-block freeze.

Drives build/fd2x86 through the whole opening to e32 s3 (Forest C)
and s4-s9 (Forest B). For every dialogue block (page) in those
subs, waits for the typewriter to settle, then captures 3 native
frames ~1.2 s apart and logs the block. Frames are named by a
running page number (pNNN) so a block spanning 2 pages cannot
overwrite the first page (AGENTS.md lesson, task 2).

Navigation follows the port's own log lines
("dialogue entry 32 sub N: X blocks" / "block M/X"), NOT the
original's block counts (AGENTS.md lesson, task 7: the port's s0
has 6 blocks, the original's 5).

Output: t8-freeze/port-pNNN-{a,b,c}.png (native 320x200 crops) +
t8-freeze/port-run.log + t8-freeze/port-pages.jsonl.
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
OUT = REPO / "verification" / "opening-script" / "t8-freeze"
RUNLOG = OUT / "port-run.log"
OUT.mkdir(parents=True, exist_ok=True)
T0 = time.time()
EV = open(OUT / "port-pages.jsonl", "w")


def log(event, **kw):
    EV.write(json.dumps({"t": round(time.time() - T0, 2), "kind": event, **kw}) + "\n")
    EV.flush()
    print(f"[{time.time() - T0:7.1f}] {event} {kw}", flush=True)


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def key(name, k):
    sh(f"DISPLAY=:99 xdotool search --onlyvisible --name '{name}' key {k}")


def shot(name):
    p = OUT / name
    sh(f"DISPLAY=:99 import -window root {p}")
    root = np.asarray(Image.open(p).convert("RGB"))
    nat = root[184:584, 192:832][::2, ::2]
    Image.fromarray(nat.astype("uint8")).save(p)
    return p


def log_text():
    return RUNLOG.read_text(errors="replace") if RUNLOG.exists() else ""


def waitfor(pat, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if re.search(pat, log_text()):
            return True
        time.sleep(0.5)
    return False


def wait_block(sub, blk, timeout=30):
    return waitfor(rf"dialogue entry 32 sub {sub} block {blk}/", timeout)


def sub_block_count(sub, timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        m = re.search(rf"dialogue entry 32 sub {sub}: (\d+) blocks", log_text())
        if m:
            return int(m.group(1))
        time.sleep(0.5)
    return None


def advance_to(entry, sub, target, timeout=90):
    """Press Return until "block target/" appears in the log
    (each block can need 2 presses: one to finish typing, one to
    advance). The total after the slash is NOT part of the match:
    intermediate blocks are "block M/N" with N != M. Returns True
    on success."""
    pat = rf"dialogue entry {entry} sub {sub} block {target}/"
    t0 = time.time()
    while time.time() - t0 < timeout:
        if re.search(pat, log_text()):
            return True
        key(NAME, "Return")
        time.sleep(1.0)
    return False


def main():
    sh("pkill -x fd2x86 2>/dev/null; sleep 1")
    RUNLOG.write_text("")
    env = dict(os.environ, DISPLAY=":99",
               PATH="/home/hatch/workspace/tools/xdotool:/home/hatch/workspace/tools/imagemagick/bin:/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin:" + os.environ.get("PATH", ""))
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", "./build/fd2x86",
         "--quit-after-ms", "900000"],
        stdout=open(RUNLOG, "w"), stderr=subprocess.STDOUT,
        env={**env, "FD2X86_TYPE_MS": "5"}, cwd=str(REPO))
    try:
        global NAME
        NAME = r"FD2 \(native port\) - title"
        name = NAME
        assert waitfor(r"window 640x400 open", 15), "no window"
        time.sleep(1)
        key(name, "Return")
        assert waitfor(r"opening walk complete", 20), "no walk"
        assert waitfor(r"dialogue entry 33 sub 0 block 1/6", 20), "no s0"
        assert advance_to(33, 0, 6), "no s0b5"
        time.sleep(2)
        key(name, "Return")  # stairs walk
        assert waitfor(r"stairs walk complete", 20), "no stairs walk"
        assert waitfor(r"dialogue entry 33 sub 1 block 1/13", 20), "no s1"
        assert advance_to(33, 1, 13), "no s1b12"
        key(name, "Return")  # finish block 13 -> fade starts
        time.sleep(1.0)
        assert waitfor(r"fade complete", 40), "no fade"
        # wild s2-s5: advance to the end of s5 (12 blocks)
        assert waitfor(r"dialogue entry 33 sub 2 block 1/", 20), "no wild s2"
        for sub, total in [(2, 5), (3, 4), (4, 1), (5, 12)]:
            assert waitfor(rf"dialogue entry 33 sub {sub} block 1/", 20), f"no wild s{sub}"
            assert advance_to(33, sub, total), f"no wild s{sub} end"
            key(name, "Return")  # finish last block -> next sub
            time.sleep(1.0)
        # forest A s0-s2 (image backdrops, advance through)
        for sub in [0, 1, 2]:
            assert waitfor(rf"dialogue entry 32 sub {sub} block 1/", 30), f"no forestA s{sub}"
            total = sub_block_count(sub)
            assert total, f"no block count s{sub}"
            assert advance_to(32, sub, total), f"no forestA s{sub} end"
            key(name, "Return")  # finish last block -> next sub
            time.sleep(1.0)
        # forest C s3 + forest B s4-s9: capture 3 frames per block
        page = 0
        for sub in [3, 4, 5, 6, 7, 8, 9]:
            assert waitfor(rf"dialogue entry 32 sub {sub} block 1/", 30), f"no forest s{sub}"
            total = sub_block_count(sub)
            assert total, f"no block count s{sub}"
            log("sub_start", sub=sub, blocks=total)
            for blk in range(1, total + 1):
                assert wait_block(sub, blk, 30), f"no s{sub}b{blk}"
                time.sleep(3.5)  # let the typewriter settle
                for tag in ["a", "b", "c"]:
                    shot(f"port-p{page:03d}-{tag}.png")
                    log("page_frame", page=page, sub=sub, block=blk, tag=tag)
                    time.sleep(1.2)
                page += 1
                if blk < total:
                    # Advance to the next block; a block can need
                    # several Returns (pause resume + finish typing +
                    # advance), so loop until it appears.
                    assert advance_to(32, sub, blk + 1), \
                        f"no s{sub}b{blk + 1}"
            if sub < 9:
                # Finish the last block and reach the next sub's
                # block 1 (may need several Returns: pause + finish).
                nxt = sub + 1
                t0 = time.time()
                while time.time() - t0 < 30:
                    if re.search(rf"dialogue entry 32 sub {nxt} "
                                 r"block 1/", log_text()):
                        break
                    key(NAME, "Return")
                    time.sleep(1.0)
        log("done", pages=page)
        return 0
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        EV.close()


if __name__ == "__main__":
    sys.exit(main())
