#!/usr/bin/env python3
"""Task 5 offline tracker: figure positions/icons in the night walk.

For each t5-nightwalk/night-*.png frame, finds each of the 4 figures
by template matching (cv2.matchTemplate, TM_CCORR_NORMED with the
icon mask, so the ~50% darkening of the night frames cancels out).
Candidate icon sets are the figures' known walk/idle sets; the best
(icon, x, y, score) per figure per frame is printed, plus the frame
mean brightness (to mark the fade phases).

Usage: python3 t5_track_night.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
import cv2
from PIL import Image
from pathlib import Path

TS = Path("t5-nightwalk")
CANDS = {
    "fig1": [108, 109, 110, 117, 118, 119, 900],
    "fig2": [360, 361, 362, 366, 367, 368, 369, 370, 371],
    "hero": [0, 1, 2, 3, 4, 5],
    "fig4": [51, 52, 53],
}


def best_match(fr, rgb, msk, icon):
    """Best (score, x, y) of icon in frame fr (both uint8 RGB)."""
    tpl = rgb.astype(np.uint8)
    mask = (msk.astype(np.uint8)) * 255
    res = cv2.matchTemplate(fr, tpl, cv2.TM_CCORR_NORMED, mask=mask)
    _, score, _, loc = cv2.minMaxLoc(res)
    return float(score), int(loc[0]), int(loc[1])


def main():
    icons = load_icons_all()
    frames = sorted(TS.glob("night-*.png"))
    for p in frames:
        fr = np.asarray(Image.open(p).convert("RGB"))
        mean = fr.astype(float).mean()
        out = [f"{p.stem} mean={mean:5.1f}"]
        for name, cands in CANDS.items():
            best = (0.0, -1, -1, -1)
            for icon in cands:
                rgb, msk = icons[icon]
                s, x, y = best_match(fr, rgb, msk, icon)
                if s > best[0]:
                    best = (s, icon, x, y)
            s, icon, x, y = best
            out.append(f"{name}={icon}@{x},{y}({s:.2f})")
        print(" ".join(out), flush=True)


if __name__ == "__main__":
    main()
