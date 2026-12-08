#!/usr/bin/env python3
"""T15: match the shopkeeper portrait in dlg-211 (e0 s585, town shop
greeting) against all 136 DATO entries. Bottom box: portrait is
mirrored (flipped horizontally), spans x8-87, y115-194.
Reuses t11_measure_portraits_b.py's DATO decode + palette."""
import json
import struct
import numpy as np
from PIL import Image
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
DATA = REPO / "data"
OPEN = REPO / "verification" / "opening-script"

raw = (DATA / "FDOTHER.DAT").read_bytes()
first = struct.unpack_from("<I", raw, 6)[0]
n = (first - 6) // 4
offs = list(struct.unpack_from("<%dI" % n, raw, 6))
pal = np.frombuffer(raw[offs[0]:offs[0] + 768], dtype=np.uint8)
pal = pal.reshape(256, 3).astype(np.float32) * 255 / 63
pal = np.round(pal).astype(np.uint8)

d = (DATA / "DATO.DAT").read_bytes()
doffs = list(struct.unpack_from("<137I", d, 6))


def decode_chunk(payload):
    w, h = struct.unpack_from("<HH", payload, 0)
    src = 4
    ah = 0
    al = 0
    out = bytearray(w * h)
    for i in range(w * h):
        if ah != 0:
            ah = (ah - 1) & 0xFF
        else:
            al = payload[src]
            src += 1
            if al > 0xC0:
                ah = (al - 0xC1) & 0xFF
                al = payload[src]
                src += 1
            else:
                ah = 0
        out[i] = al
    return w, h, bytes(out), src


entries = []
for ei in range(136):
    s = doffs[ei]
    hdr = struct.unpack_from("<4I", d, s)
    bounds = [0] + list(hdr[1:4]) + [doffs[ei + 1] - s]
    cs, ce = s + bounds[0], s + bounds[1]
    raw_e = d[cs + 16:ce]
    w, h, px, used = decode_chunk(raw_e)
    assert (w, h) == (80, 80) and used == len(raw_e), (ei, w, h, used, len(raw_e))
    entries.append(np.frombuffer(px, dtype=np.uint8).reshape(80, 80))
entries_rgb = np.stack([pal[im] for im in entries]).astype(np.int16)
# bottom box: mirrored, so flip each DATO portrait horizontally
entries_rgb_flip = np.flip(entries_rgb, axis=2)

im = np.asarray(Image.open(
    OPEN / "s1-battle125-6th-t13postbattle/dlg-211-dialogue_bottom.png"
).convert("RGB")).astype(np.int16)
assert im.shape == (200, 320, 3), im.shape
region = im[115:195, 8:88]  # bottom box, mirrored
m = (entries_rgb_flip == region).all(axis=3).mean(axis=(1, 2))
order = np.argsort(-m)
best, second, third = (int(order[i]) for i in range(3))
print("dlg-211 shopkeeper: best=DATO %d %.3f  2nd=%d %.3f  3rd=%d %.3f"
      % (best, m[best], second, m[second], third, m[third]))
# also try unflipped (in case the box is not mirrored)
m2 = (entries_rgb == region).all(axis=3).mean(axis=(1, 2))
order2 = np.argsort(-m2)
b2, s2, t2 = (int(order2[i]) for i in range(3))
print("dlg-211 unflipped: best=DATO %d %.3f  2nd=%d %.3f  3rd=%d %.3f"
      % (b2, m2[b2], s2, m2[s2], t2, m2[t2]))
json.dump({"best_flipped": best, "best_flipped_frac": round(float(m[best]), 3),
           "second_flipped": second, "second_flipped_frac": round(float(m[second]), 3),
           "best_unflipped": b2, "best_unflipped_frac": round(float(m2[b2]), 3)},
          open(OPEN / "e1-s3-s11" / "t15-shopkeeper-portrait.json", "w"),
          indent=1, ensure_ascii=False)
print("wrote e1-s3-s11/t15-shopkeeper-portrait.json")
