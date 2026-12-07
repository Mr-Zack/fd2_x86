#!/usr/bin/env python3
"""T1 helper: test remaining full-screen image candidates for the hall
background against the known-good hall frame (F6 walk-01 native).

Candidates not covered by F4-ANALYSIS §2.4 (which excluded BG.DAT
56 items and FDOTHER 320x200 entries 11/56/59/60/61/62/74):
- FDOTHER 320x200 entries 75, 97, 100 (untested) + 42 (312x192) +
  69/71/72/73 (320x147, top/bottom halves?).
- BG.DAT 320x100 entries stacked top+bottom (hall is 320x200).
Palettes: FDOTHER entry 0 (map palette, used by the hall per F4 §2.3)
and entry 8 (title palette). Comparison masks out the hero
(x124..148, y98..122) and the 4 guards, and reports mean abs diff
over the rest; a true source must be ~0 (F2 title match was 0).
Also reports whether the candidate contains a solid-red 24x24 area
(the carpet is solid (190,0,0)) -- F4's BG exclusion rested on this.
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
sys.path.insert(0, str(REPO / "verification" / "f2-render"))
from f2_decode import dat_entries, decode_image  # noqa: E402

REF = np.asarray(Image.open(
    REPO / "verification" / "f6-text" / "native" / "walk-01-native.png"
).convert("RGB")).astype(int)


def pal(entry):
    b, e = dat_entries(str(REPO / "data" / "FDOTHER.DAT"))
    o, l = e[entry]
    d = b[o:o + l]
    assert l == 768, (entry, l)
    return np.array([tuple(((d[j * 3 + k] << 2) | (d[j * 3 + k] >> 4))
                           for k in range(3)) for j in range(256)],
                    dtype=np.uint8)


def to_rgb(px, w, h, palette):
    arr = np.frombuffer(px, dtype=np.uint8).reshape(h, w)
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    for i in range(256):
        rgb[arr == i] = palette[i]
    return rgb.astype(int)


def mask_hero(shape):
    m = np.ones(shape[:2], dtype=bool)
    m[98:123, 124:149] = False  # hero at walk-01
    # 4 guards (approx boxes from d2-000): upper pair + lower pair
    for (y0, y1, x0, x1) in [(40, 75, 55, 80), (40, 75, 240, 265),
                             (130, 165, 55, 80), (130, 165, 240, 265)]:
        m[y0:y1, x0:x1] = False
    return m


def solid_red_24(rgb):
    red = np.all(rgb == np.array([190, 0, 0]), axis=2)
    # integral image for 24x24 all-red windows
    ii = np.pad(red.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    s = (ii[24:, 24:] - ii[:-24, 24:] - ii[24:, :-24] + ii[:-24, :-24])
    return bool((s == 24 * 24).any())


def main():
    mask = mask_hero(REF.shape)
    print("reference: walk-01 native; masked px=%d/64000" % int(mask.sum()))
    b, e = dat_entries(str(REPO / "data" / "FDOTHER.DAT"))
    for idx in (75, 97, 100, 42, 69, 71, 72, 73):
        o, l = e[idx]
        try:
            w, h, px = decode_image(b[o:o + l])
        except Exception as ex:
            print("FDOTHER %d: F2 decode FAILED (%s)" % (idx, ex))
            continue
        for pal_i in (0, 8):
            rgb = to_rgb(px, w, h, pal(pal_i))
            print("FDOTHER %d: %dx%d pal%d solid_red_24=%s" % (
                idx, w, h, pal_i, solid_red_24(rgb)))
            if (w, h) == (320, 200):
                d = np.abs(rgb - REF).mean(axis=2)
                print("   full-frame meanAbsDiff=%.2f masked=%.2f exact-match-masked=%d/%d"
                      % (float(d.mean()), float(d[mask].mean()),
                         int((d[mask] == 0).sum()), int(mask.sum())))
    # BG stacking: all pairs (top, bottom) of 320x100 entries is 43^2;
    # cheap pre-filter: only entries containing solid red 24x24 can be
    # the carpet half. Report which BG entries contain any solid red.
    b, e = dat_entries(str(REPO / "data" / "BG.DAT"))
    red_entries = []
    for i, (o, l) in enumerate(e):
        try:
            w, h, px = decode_image(b[o:o + l])
        except Exception:
            continue
        if (w, h) not in ((320, 100), (318, 100), (320, 101)):
            continue
        rgb = to_rgb(px, w, h, pal(0))
        if solid_red_24(rgb):
            red_entries.append(i)
    print("BG entries with a solid-red 24x24 area (pal0):", red_entries)
    # Also check with pal8 (title palette) for completeness.
    red8 = []
    for i, (o, l) in enumerate(e):
        try:
            w, h, px = decode_image(b[o:o + l])
        except Exception:
            continue
        if (w, h) not in ((320, 100), (318, 100), (320, 101)):
            continue
        if solid_red_24(to_rgb(px, w, h, pal(8))):
            red8.append(i)
    print("BG entries with a solid-red 24x24 area (pal8):", red8)


if __name__ == "__main__":
    main()
