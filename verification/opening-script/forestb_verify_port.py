#!/usr/bin/env python3
"""Verify the fixed port's Forest B frames.

For each port Forest B capture (port-sNbM-{a,b,c}.png), crop the
1024x768 root shot to native 320x200 (port game origin x=192,y=184),
then template-match the 4 figures at their nominal positions
(fig1 (28,70), fig2 (76,70), hero (100,70), fig4 (124,70)) and at the
s6 staggered positions (white-helm (76,46), hero (76,70)).

Checks:
- hero is side-facing (3/4/5) in s4-s8, front-facing (0/1/2) in s9.
- icons change across the a/b/c shots of one page (idle bob animates).
- s6 is staggered (white-helm at y46, hero at x76).
- fig4 is absent in s9.
- fig1/fig2/fig4 cycle their idle sets (117/118/119, 366/367/368,
  51/52/53).

Usage: python3 forestb_verify_port.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path

PORT = Path("forestb/port")
FIGS = [(28, 70), (76, 70), (100, 70), (124, 70)]
NAMES = ["fig1", "fig2", "hero", "fig4"]

def to_native(root_path):
    root = np.asarray(Image.open(root_path).convert("RGB"))
    game = root[184:584, 192:832]
    return game[::2, ::2].astype(np.int16)

def match_at(frame, icons, wr, cx, cy):
    rgb = icons[0]
    best = (0, -1, 0, 0, 0)
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            x, y = cx + dx, cy + dy
            if x < 0 or y < 0 or x + 24 > 320 or y + 24 > 200:
                continue
            patch = frame[y:y + 24, x:x + 24]
            eq = (patch[None, :, :, :] == rgb) & icons[1][:, :, :, None]
            s = eq.sum(axis=(1, 2, 3)) // 3
            j = int(s.argmax())
            if s[j] > best[0]:
                best = (int(s[j]), j, x, y, int(wr[j]))
    return best

def main():
    icons = load_icons_all()
    rgb = np.stack([ic[0] for ic in icons])
    msk = np.stack([ic[1] for ic in icons])
    wr = msk.sum(axis=(1, 2))
    ic = (rgb, msk)
    files = sorted(PORT.glob("port-s*.png"))
    # Group by page tag
    pages = {}
    for f in files:
        tag = f.name.split("-")[1]  # s4b1
        pages.setdefault(tag, []).append(f)
    for tag in sorted(pages, key=lambda t: (int(t[1:].split("b")[0]),
                                            int(t.split("b")[1]))):
        sub = int(tag[1:].split("b")[0])
        row = []
        for f in sorted(pages[tag]):
            fr = to_native(f)
            parts = []
            for (cx, cy), nm in zip(FIGS, NAMES):
                s, idx, x, y, w = match_at(fr, ic, wr, cx, cy)
                if s > 0.8 * w:
                    parts.append(f"{nm}={idx}")
                else:
                    parts.append(f"{nm}=--")
            # s6 staggered check: white-helm at (76,46)
            if sub == 6:
                s, idx, x, y, w = match_at(fr, ic, wr, 76, 46)
                parts.append(f"helmN={idx}" if s > 0.8 * w else "helmN=--")
            row.append(f"{f.name[-5]}:{' '.join(parts)}")
        print(f"{tag}: " + " | ".join(row), flush=True)

if __name__ == "__main__":
    main()
