#!/usr/bin/env python3
"""T1 helper: read a 320x200 native frame's dialogue box by exact glyph
template matching (font/glyphs.npy, 1824x16x16), and match the visible
glyph sequence against fdtext-dump.json blocks.

Geometry (F6-ANALYSIS §4, verified on slow-* frames here):
- top box: fill y 5..85, text rows y0 = 9, 28, 47; first-row x0 = 15,
  later-row x0 = 31; right edge 223.
- bottom box: fill y 101..185, text rows y0 = 119, 138, 157;
  first-row x0 = 95, later-row x0 = 111; right edge 303.
- cell 16x16, step 16; main text colour (105,138,203) = palette 205.
A cell is read by Hamming distance between the main-colour mask and
each glyph bitmap; blank cells (mask empty) end the row. A match is
accepted only when the best distance is 0 (F6 measured ~0.0); the
script reports the best distance so near-misses are visible.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
GLYPHS = np.load(REPO / "verification" / "f6-text" / "font" / "glyphs.npy")
TEXT_RGB = np.array([105, 138, 203], dtype=np.uint8)
FILL_RGB = np.array([40, 69, 138], dtype=np.uint8)

BOXES = {
    "top": {"rows": [9, 28, 47], "x0": [15, 31, 31], "y": (4, 87)},
    "bottom": {"rows": [119, 138, 157], "x0": [95, 111, 111], "y": (100, 187)},
}


def detect_box(a):
    """Return 'top'/'bottom'/None by fill-colour presence in each box.

    The text area only: the bottom box carries a portrait at x<95
    (T1: s5 pages fill_frac dropped to 0.471 over the full region and
    the box was missed), the top box a portrait at x>223 (king).
    Threshold 0.35 on the text area is robust for both.
    """
    regions = {"top": (4, 87, 8, 223), "bottom": (100, 187, 95, 311)}
    out = []
    for name, (y0, y1, x0, x1) in regions.items():
        region = a[y0:y1, x0:x1]
        frac = float((np.all(region == FILL_RGB, axis=2)).mean())
        out.append((name, frac))
    best = max(out, key=lambda t: t[1])
    return best[0] if best[1] > 0.35 else None, dict(out)


def read_cell(a, x0, y0):
    cell = a[y0:y0 + 16, x0:x0 + 16]
    mask = np.all(cell == TEXT_RGB, axis=2).astype(np.uint8)
    n = int(mask.sum())
    if n == 0:
        return None, 0, 0  # blank cell
    # Hamming distance to every glyph (glyph bitmap is 0/1).
    diff = np.abs(GLYPHS.astype(np.int16) - mask.astype(np.int16)).sum(axis=(1, 2))
    idx = int(diff.argmin())
    return idx, int(diff[idx]), n


def read_frame(path):
    im = Image.open(path).convert("RGB")
    assert im.size == (320, 200), f"{path}: size {im.size} != 320x200"
    a = np.array(im)
    box, fracs = detect_box(a)
    result = {"file": str(path), "box": box, "fill_frac": fracs,
              "rows": [], "glyphs": []}
    if box is None:
        return result
    g = BOXES[box]
    for ri, y0 in enumerate(g["rows"]):
        row = []
        x0 = g["x0"][ri]
        if ri == 0:
            # fd2-4 task 14 tool fix (audit found, 2026-12-08): row 0
            # starts at the margin (x0 15 top / 95 bottom) only when
            # it holds the block's first line. On a scrolled or
            # continuation page the first visible line is a
            # continuation line, which starts at the indent
            # (x0 31 top / 111 bottom). Reading row 0 only at the
            # margin misses that line and shifts every row down by
            # one (s6 b2 / s9 b1 were misread as a 2+3 page split).
            # Probe both: use the margin when it has ink, else the
            # indent.
            _, _, n_margin = read_cell(a, x0, y0)
            if n_margin == 0:
                _, _, n_indent = read_cell(a, g["x0"][1], y0)
                if n_indent > 0:
                    x0 = g["x0"][1]
        # 13 cells only at the margin; a continuation row at the
        # indent holds 12 like the other rows.
        ncols = 13 if (ri == 0 and x0 == g["x0"][0]) else 12
        for ci in range(ncols):
            x = x0 + ci * 16
            idx, dist, n = read_cell(a, x, y0)
            if idx is None:
                break
            row.append({"idx": idx, "dist": dist, "ink": n})
            if dist != 0:
                result.setdefault("nonzero", []).append(
                    {"row": ri, "col": ci, "idx": idx, "dist": dist})
        result["rows"].append([c["idx"] for c in row])
        result["glyphs"].extend(c["idx"] for c in row)
    return result


def load_dump():
    return json.load(open(REPO / "verification" / "opening-script" / "fdtext-dump.json"))


def block_lines(block):
    """Full glyph sequence of a block, in display order (all lines)."""
    out = []
    for line in block["lines"]:
        out.extend(line["glyphs"])
    return out


def match(glyphs, dump):
    """Find blocks whose full glyph sequence contains the visible
    sequence as a contiguous subsequence (typewriter may show a
    prefix of a later line; the 3-line window shows a contiguous
    slice of the block). Returns list of (entry, sub, block, offset).
    """
    hits = []
    if not glyphs:
        return hits
    for e in dump["entries"]:
        for s in e["subs"]:
            for bi, b in enumerate(s["blocks"]):
                full = block_lines(b)
                n = len(glyphs)
                for off in range(0, max(1, len(full) - n + 1)):
                    if full[off:off + n] == glyphs:
                        hits.append((e["entry"], s["sub"], bi, off, len(full)))
                        break
    return hits


def main():
    dump = load_dump()
    for path in sys.argv[1:]:
        r = read_frame(path)
        hits = match(r["glyphs"], dump)
        print("%s box=%s rows=%s" % (Path(path).name, r["box"], r["rows"]))
        if r.get("nonzero"):
            print("  NONZERO matches:", r["nonzero"][:5])
        print("  match:", hits if hits else "NONE (glyphs=%s)" % (r["glyphs"],))


if __name__ == "__main__":
    main()
