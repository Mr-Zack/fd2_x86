#!/usr/bin/env python3
"""T11-B helper: match portraits in s4 (spk 15/16) and s6 (spk 68) frames
against all 136 DATO entries, reusing map_portraits.py's decode + palette.

Frames (all top box, native 320x200, portrait region [5:85, 232:312]):
- s4 b0 (spk 15): s1-battle125-6th-t13postbattle/dlg-141, s1-battle125-6th-t11wipe-2/dlg-141
- s4 b1 (spk 16): s1-battle125-6th-t13postbattle/dlg-142, s1-battle125-6th-t11wipe-2/dlg-142
- s6 b0 (spk 68): s1-battle55/dlg-171
- s6 b2 (spk 68): s1-battle55/dlg-173
- s6 b5 (spk 68): s1-battle55/dlg-177
"""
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

TARGETS = [
    ("s4 b0 spk15", "s1-battle125-6th-t13postbattle/dlg-141-dialogue_top.png"),
    ("s4 b0 spk15", "s1-battle125-6th-t11wipe-2/dlg-141-dialogue_top.png"),
    ("s4 b1 spk16", "s1-battle125-6th-t13postbattle/dlg-142-dialogue_top.png"),
    ("s4 b1 spk16", "s1-battle125-6th-t11wipe-2/dlg-142-dialogue_top.png"),
    ("s6 b0 spk68", "s1-battle55/dlg-171-dialogue_top.png"),
    ("s6 b2 spk68", "s1-battle55/dlg-173-dialogue_top.png"),
    ("s6 b5 spk68", "s1-battle55/dlg-177-dialogue_top.png"),
]

results = []
for label, rel in TARGETS:
    im = np.asarray(Image.open(OPEN / rel).convert("RGB")).astype(np.int16)
    assert im.shape == (200, 320, 3), (rel, im.shape)
    region = im[5:85, 232:312]  # top box, forward
    m = (entries_rgb == region).all(axis=3).mean(axis=(1, 2))
    order = np.argsort(-m)
    best, second, third = (int(order[i]) for i in range(3))
    print("%-14s %-55s best=DATO %3d %.3f  2nd=%3d %.3f  3rd=%3d %.3f"
          % (label, rel, best, m[best], second, m[second], third, m[third]))
    results.append({"label": label, "frame": rel, "best": best,
                    "best_frac": round(float(m[best]), 3),
                    "second": second, "second_frac": round(float(m[second]), 3),
                    "third": third, "third_frac": round(float(m[third]), 3)})

json.dump(results, open(OPEN / "e1-s3-s11" / "t11-portraits-b.json", "w"),
          indent=1, ensure_ascii=False)
print("wrote e1-s3-s11/t11-portraits-b.json")
