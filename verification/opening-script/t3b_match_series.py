#!/usr/bin/env python3
"""Task 3(b) offline matcher: read the t3b time-series frames.

For each page (s4b2, s5b2, s5b3) and each captured frame, matches
fig1 (28,70), fig2 (76,70), hero (100,70), fig4 (124,70) and prints
the icon sequence plus the (hero phase -> fig1, fig2) mapping, so the
walk-cycle set / order / phase-lock can be read off.

Usage: python3 t3b_match_series.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path
import json
from collections import Counter, defaultdict

TS = Path("t3b-timeseries")

def match_at(fr, rgb, msk, wr, cx, cy, span=4):
    best = (0, -1, 0, 0, 0)
    for dy in range(-span, span + 1):
        for dx in range(-span, span + 1):
            x, y = cx + dx, cy + dy
            if x < 0 or y < 0 or x + 24 > 320 or y + 24 > 200:
                continue
            patch = fr[y:y + 24, x:x + 24]
            eq = (patch[None, :, :, :] == rgb) & msk[:, :, :, None]
            s = eq.sum(axis=(1, 2, 3)) // 3
            i = int(s.argmax())
            if s[i] > best[0]:
                best = (int(s[i]), i, x, y, int(wr[i]))
    return best

def main():
    icons = load_icons_all()
    rgb = np.stack([ic[0] for ic in icons])
    msk = np.stack([ic[1] for ic in icons])
    wr = msk.sum(axis=(1, 2))
    # timestamps from the driver log
    tmap = {}
    logp = TS / "t3b-timeseries.jsonl"
    if logp.exists():
        for line in logp.read_text().splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("kind") == "series_frame":
                tmap[f"{e['page']}-{e['i']:02d}"] = e["t"]
    for page in ("s4b2", "s5b2", "s5b3"):
        frames = sorted(TS.glob(f"{page}-*.png"))
        if not frames:
            print(f"{page}: no frames"); continue
        print(f"== {page} ({len(frames)} frames) ==")
        mapping = defaultdict(Counter)
        seq = []
        for p in frames:
            key = p.stem
            fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
            f1 = match_at(fr, rgb, msk, wr, 28, 70)
            f2 = match_at(fr, rgb, msk, wr, 76, 70)
            he = match_at(fr, rgb, msk, wr, 100, 70)
            f4 = match_at(fr, rgb, msk, wr, 124, 70)
            t = tmap.get(key, -1)
            seq.append((t, f1[1], f2[1], he[1], f4[1]))
            mapping[he[1]][(f1[1], f2[1])] += 1
            print(f"  t={t:6.1f} hero={he[1]} fig1={f1[1]} fig2={f2[1]} "
                  f"fig4={f4[1]}", flush=True)
        print(f"  -- {page} hero->(fig1,fig2) counts --")
        for hero in sorted(mapping):
            print(f"  hero={hero}: {dict(mapping[hero])}")
        print(f"  -- {page} fig1 set: {sorted(set(s[1] for s in seq))} "
              f"fig2 set: {sorted(set(s[2] for s in seq))} "
              f"hero set: {sorted(set(s[3] for s in seq))} "
              f"fig4 set: {sorted(set(s[4] for s in seq))}")

if __name__ == "__main__":
    main()
