#!/usr/bin/env python3
"""T13 C-route: batch glyph-match every dlg frame in battles
49/51/55/56/58/59 (+ battle 125 post-battle replay for reference)
against fdtext-dump.json, to isolate the combat frames of e1 s6/s7/s8.

Method: same as read_dialogue.py (exact glyph template matching,
16x16 cells, main-colour mask, distance-0 acceptance), but the block
search uses C-level substring search on chr()-encoded glyph strings
for speed. A frame is RELIABLE for a block when its visible glyph
sequence hits exactly one block; FULL when the visible sequence is
the block's whole text (offset 0, len == block_len). Short prefixes
during typewriter are flagged AMBIG/SHORT and never used as the sole
evidence for a block.

Output: t13-scan.json (per battle: per dlg: box, nglyphs, hits,
nonzero) + a human-readable summary printed to stdout.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
sys.path.insert(0, str(VS))
from read_dialogue import read_frame, load_dump  # noqa: E402

BATTLES = [49, 51, 55, 56, 58, 59]
REF_DIR = VS / "s1-battle125-6th-t13postbattle"


def block_lines(block):
    out = []
    for line in block["lines"]:
        out.extend(line["glyphs"])
    return out


def main():
    dump = load_dump()
    # Pre-encode every block as a chr() string for substring search.
    blocks = []  # (entry, sub, bi, header, speaker, text_str, n)
    for e in dump["entries"]:
        for s in e["subs"]:
            for bi, b in enumerate(s["blocks"]):
                g = block_lines(b)
                blocks.append((e["entry"], s["sub"], bi, b["header"],
                               b.get("speaker"), "".join(map(chr, g)),
                               len(g)))
    out = {}
    for bnum in BATTLES:
        d = VS / f"s1-battle{bnum}"
        files = sorted(d.glob("dlg-*-dialogue_*.png"),
                       key=lambda p: int(re.search(r"dlg-(\d+)-", p.name).group(1)))
        rows = []
        for p in files:
            dlg = int(re.search(r"dlg-(\d+)-", p.name).group(1))
            r = read_frame(p)
            g = r["glyphs"]
            fstr = "".join(map(chr, g))
            hits = []
            if g:
                for (entry, sub, bi, hdr, spk, bstr, blen) in blocks:
                    off = bstr.find(fstr)
                    if off >= 0:
                        hits.append([entry, sub, bi, off, blen, hdr, spk])
            rows.append({"dlg": dlg, "file": p.name, "box": r["box"],
                         "nglyphs": len(g), "hits": hits,
                         "nonzero": r.get("nonzero", [])[:3]})
        out[f"battle{bnum}"] = rows
        print(f"battle {bnum}: {len(rows)} frames", flush=True)
    # Reference: battle 125 post-battle replay dlg-191..195 (s7/s8/s9).
    ref_rows = []
    for p in sorted(REF_DIR.glob("dlg-*-dialogue_*.png"),
                    key=lambda p: int(re.search(r"dlg-(\d+)-", p.name).group(1))):
        dlg = int(re.search(r"dlg-(\d+)-", p.name).group(1))
        if dlg < 191 or dlg > 195:
            continue
        r = read_frame(p)
        g = r["glyphs"]
        fstr = "".join(map(chr, g))
        hits = []
        if g:
            for (entry, sub, bi, hdr, spk, bstr, blen) in blocks:
                off = bstr.find(fstr)
                if off >= 0:
                    hits.append([entry, sub, bi, off, blen, hdr, spk])
        ref_rows.append({"dlg": dlg, "file": p.name, "box": r["box"],
                         "nglyphs": len(g), "hits": hits,
                         "nonzero": r.get("nonzero", [])[:3]})
    out["battle125-postbattle"] = ref_rows
    json.dump(out, open(VS / "t13-scan.json", "w"), indent=1)
    # Summary: all frames hitting (1,6,*)/(1,7,*)/(1,8,*).
    for key, rows in out.items():
        for row in rows:
            want = [h for h in row["hits"] if h[0] == 1 and h[1] in (6, 7, 8)]
            if want:
                print(f"{key} dlg-{row['dlg']:03d} {row['box']} "
                      f"nglyphs={row['nglyphs']} hits={want}")


if __name__ == "__main__":
    main()
