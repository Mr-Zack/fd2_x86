#!/usr/bin/env python3
"""T3 helper: map (FDTXT header, speaker) -> DATO portrait entry.

Method (empirical, verified against the original):
- Decode every DATO.DAT entry's chunk 0 with the FUN_0004ec66 RLE
  (byte <= 0xC0 = literal palette index; byte >= 0xC1 = run of
  (byte-0xC1+1) copies of the next byte). All 136 entries decode to
  exactly 80x80 consuming the payload exactly.
- The script engine blits chunk 0 to VGA: top portrait at (232,5)
  forward (FUN_0004ebff), bottom portrait right-to-left from (87,115)
  (FUN_0004ec31), so the bottom image is horizontally flipped.
- For each run2 page (timeline.json), extract the portrait region
  (top: [5:85, 232:312]; bottom: [115:195, 8:88]) and match it
  against all 136 decoded portraits (RGB via FDOTHER entry 0 palette,
  x255/63). Aggregate by (header, speaker) with a majority vote.
- Output: speaker-portrait-map.json {\"0xffee:0\": entry, ...} plus a
  per-page report. Match fractions are ~0.6-0.8 (palette cycling),
  but the best entry beats the runner-up by a wide margin.
"""
import json
import struct
import collections
import numpy as np
from PIL import Image
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
DATA = REPO / "data"
OPEN = REPO / "verification" / "opening-script"

# --- palette: FDOTHER entry 0, 6-bit VGA -> 8-bit ---
raw = (DATA / "FDOTHER.DAT").read_bytes()
first = struct.unpack_from("<I", raw, 6)[0]
n = (first - 6) // 4
offs = list(struct.unpack_from("<%dI" % n, raw, 6))
pal = np.frombuffer(raw[offs[0]:offs[0] + 768], dtype=np.uint8)
pal = pal.reshape(256, 3).astype(np.float32) * 255 / 63
pal = np.round(pal).astype(np.uint8)

# --- DATO chunk-0 decode (FUN_0004ec66 RLE) ---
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


entries = []  # 136 x (80,80) uint8 palette indices
for ei in range(136):
    s = doffs[ei]
    hdr = struct.unpack_from("<4I", d, s)
    bounds = [0] + list(hdr[1:4]) + [doffs[ei + 1] - s]
    cs, ce = s + bounds[0], s + bounds[1]
    raw_e = d[cs + 16:ce]  # skip 16-byte pre-header; chunk 0 w/h follows
    w, h, px, used = decode_chunk(raw_e)
    assert (w, h) == (80, 80) and used == len(raw_e), (ei, w, h, used, len(raw_e))
    entries.append(np.frombuffer(px, dtype=np.uint8).reshape(80, 80))
entries_rgb = np.stack([pal[im] for im in entries]).astype(np.int16)
entries_rgb_flip = entries_rgb[:, :, ::-1, :]

# --- FDTXT blocks (header, speaker) ---
dump = json.load(open(OPEN / "fdtext-dump.json"))
ents = dump["entries"]
block_hdr_spk = {}  # (entry, sub, block) -> (header, speaker)
for e in (33, 32, 1):
    for si, sub in enumerate(ents[e]["subs"]):
        if e == 1 and si > 2:
            continue
        for bi, blk in enumerate(sub["blocks"]):
            block_hdr_spk[(e, si, bi)] = (blk["header"], blk["speaker"])

# --- run2 pages: portrait region -> best DATO entry ---
tl = json.load(open(OPEN / "timeline.json"))
votes = collections.defaultdict(collections.Counter)
page_rows = []
for item in tl:
    step = item["step"]
    key = tuple(item["block"])
    if key not in block_hdr_spk:
        continue
    header, spk = block_hdr_spk[key]
    if item["run"] == "run2":
        path = OPEN / "run2" / "native" / ("step-%03d-native.png" % step)
    else:
        path = OPEN / "native" / ("step-%03d-native.png" % step)
    if not path.exists():
        continue
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.int16)
    if item["box"] == "top":
        region = im[5:85, 232:312]
        cand = entries_rgb
    else:
        region = im[115:195, 8:88]
        cand = entries_rgb_flip
    # match fraction per entry
    m = (cand == region).all(axis=3).mean(axis=(1, 2))
    order = np.argsort(-m)
    best, second = int(order[0]), int(order[1])
    votes[(header, spk)][best] += 1
    page_rows.append({
        "step": step, "block": list(key), "box": item["box"],
        "header": hex(header), "speaker": spk,
        "best_entry": best, "best_frac": round(float(m[best]), 3),
        "second_entry": second, "second_frac": round(float(m[second]), 3),
    })

mapping = {}
for (header, spk), counter in sorted(votes.items()):
    entry, count = counter.most_common(1)[0]
    mapping["%s:%d" % (hex(header), spk)] = {
        "dato_entry": entry,
        "pages": sum(counter.values()),
        "votes_for_entry": count,
        "all_votes": dict(counter),
    }

out = {"mapping": mapping, "pages": page_rows}
json.dump(out, open(OPEN / "speaker-portrait-map.json", "w"),
          indent=1, ensure_ascii=False)
print("pages matched:", len(page_rows))
for k in sorted(mapping):
    v = mapping[k]
    print("  %s -> DATO %d (%d/%d pages)" % (k, v["dato_entry"], v["votes_for_entry"], v["pages"]))
