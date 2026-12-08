#!/usr/bin/env python3
"""Task 5 port verification: figure positions/icons in the port night walk.

For each port native frame (port-night-nat-NN.png), finds each of the
4 figures by exact template matching along its known lane (x fixed,
y searched 30..200) over its walk icon set. Reports (icon, x, y,
score/written) per figure per frame, plus the frame mean brightness.

Lanes (screen x) and walk sets (shared-bob bases):
  hero      x=76,  base 7  -> {6,7,8} (+ turn 4,9,5,0 at rest)
  red girl  x=148, base 115 -> {114,115,116}
  friend    x=100, base 55  -> {54,55,56}
  white helm x=172, base 367 -> {366,367,368}
Dark-cluster frame (port-00): fig1 base 118, fig2 base 370, hero
base 1, fig4 base 52 at the cluster positions.

Usage: python3 t5_verify_port.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path

TS = Path("t5-nightwalk")
LANES = {
    "hero": (76, [6, 7, 8, 4, 9, 5, 0, 1, 2, 3]),
    "red": (148, [114, 115, 116, 117, 118, 119]),
    "friend": (100, [54, 55, 56]),
    "helm": (172, [366, 367, 368, 369, 370, 371]),
}


def match_lane(fr, rgb, msk, wr, x, cands, y0=30, y1=200):
    best = (0, -1, 0, 0, 0)
    for y in range(y0, min(y1, 177)):
        patch = fr[y:y + 24, x:x + 24]
        eq = (patch[None, :, :, :] == rgb[cands]) & msk[cands][:, :, :, None]
        s = eq.sum(axis=(1, 2, 3)) // 3
        i = int(s.argmax())
        if s[i] > best[0]:
            best = (int(s[i]), cands[i], x, y, int(wr[cands[i]]))
    return best


def main():
    icons = load_icons_all()
    rgb = np.stack([ic[0] for ic in icons])
    msk = np.stack([ic[1] for ic in icons])
    wr = msk.sum(axis=(1, 2))
    for p in sorted(TS.glob("port-night-nat-*.png")):
        fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
        mean = fr.astype(float).mean()
        out = [f"{p.stem[-2:]} mean={mean:5.1f}"]
        for name, (x, cands) in LANES.items():
            s, icon, xx, y, w = match_lane(fr, rgb, msk, wr, x, cands)
            flag = "" if s >= int(w * 0.8) else " WEAK"
            out.append(f"{name}={icon}@{xx},{y}({s}/{w}){flag}")
        print(" ".join(out), flush=True)


if __name__ == "__main__":
    main()
