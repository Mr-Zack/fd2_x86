#!/usr/bin/env python3
"""T13: near-miss check. Re-read every dlg frame (140..190) in battles
49/51/55/56/58/59; for frames with >=5 glyphs and NO exact (1,5..8)
hit, compare the visible glyphs against every e1 s5/s6/s7/s8 block at
every offset and report the best (matches, mismatches) so a single
misread cell cannot hide a real s7/s8 page."""
import json
import re
import sys
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
sys.path.insert(0, str(VS))
from read_dialogue import read_frame, load_dump  # noqa: E402


def block_lines(block):
    out = []
    for line in block["lines"]:
        out.extend(line["glyphs"])
    return out


dump = load_dump()
e = [x for x in dump["entries"] if x["entry"] == 1][0]
blocks = []
for s in e["subs"]:
    if s["sub"] in (5, 6, 7, 8):
        for bi, b in enumerate(s["blocks"]):
            blocks.append((s["sub"], bi, block_lines(b)))


def best_near(glyphs):
    """Best (sub, block, offset, matches, mismatches) over all blocks
    and offsets, comparing the visible glyphs position-wise."""
    best = None
    n = len(glyphs)
    for sub, bi, full in blocks:
        for off in range(0, max(1, len(full) - n + 1)):
            seg = full[off:off + n]
            m = sum(1 for a, b in zip(glyphs, seg) if a == b)
            mm = n - m
            if best is None or (m, -mm) > (best[3], -best[4]):
                best = (sub, bi, off, m, mm)
    return best


for bnum in [49, 51, 55, 56, 58, 59]:
    d = VS / f"s1-battle{bnum}"
    files = sorted(d.glob("dlg-*-dialogue_*.png"),
                   key=lambda p: int(re.search(r"dlg-(\d+)-", p.name).group(1)))
    for p in files:
        dlg = int(re.search(r"dlg-(\d+)-", p.name).group(1))
        if not (140 <= dlg <= 190):
            continue
        r = read_frame(p)
        g = r["glyphs"]
        if len(g) < 5:
            continue
        fstr = "".join(map(chr, g))
        exact = False
        for sub, bi, full in blocks:
            if fstr in "".join(map(chr, full)):
                exact = True
                break
        if exact:
            continue
        sub, bi, off, m, mm = best_near(g)
        print(f"battle{bnum} dlg-{dlg:03d} {r['box']} n={len(g)} "
              f"near=(1,{sub},{bi}) off={off} match={m}/{len(g)} "
              f"mismatch={mm} nonzero={r.get('nonzero')}")
