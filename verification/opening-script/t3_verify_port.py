#!/usr/bin/env python3
"""Task 3 port verification: s6 white-helm north frames.

For each s6 bottom-box page (s6b1, s6b3, s6b5) and each shot a/b/c,
template-matches the white helm at (76,46) and the hero at (76,70)
in the port frames (forestb/port/port-s6b*-{a,b,c}.png).

Pass criteria (original semantics, t3_helm_probe.py):
- helmN icon in {360, 361, 362} (north-facing set), never 366/367/368.
- Phase-locked with the hero on the shared idle bob:
  hero 4 -> helm 361, hero 3 -> helm 360, hero 5 -> helm 362.
Also spot-checks s8b2 (hero side, row) and s9b1 (hero front, fig4
hidden) for regressions.

Usage: python3 t3_verify_port.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path

PORT = Path("forestb/port")
OX, OY = 192, 184  # port game-area origin in the 1024x768 root shot

def to_native(p):
    root = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
    crop = root[OY:OY + 400, OX:OX + 640]
    return crop[::2, ::2]  # 320x200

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
    expect = {4: 361, 3: 360, 5: 362}  # hero icon -> helmN icon
    ok = True
    for page in ("s6b1", "s6b3", "s6b5"):
        for shot in "abc":
            p = PORT / f"port-{page}-{shot}.png"
            if not p.exists():
                print(f"{page}-{shot}: missing"); ok = False; continue
            fr = to_native(p)
            (s, idx, x, y, w) = match_at(fr, rgb, msk, wr, 76, 46)
            (hs, hidx, hx, hy, hw) = match_at(fr, rgb, msk, wr, 76, 70)
            lock = "OK" if expect.get(hidx) == idx else "MISMATCH"
            if idx not in (360, 361, 362) or lock != "OK":
                ok = False
            print(f"{page}-{shot}: helmN={idx} {s}/{w} @({x},{y}) "
                  f"hero={hidx} {hs}/{hw} phase-lock:{lock}", flush=True)
    # regression spot-checks
    for page, pos, want in (("s8b2", (100, 70), (3, 4, 5)),
                            ("s9b1", (100, 70), (0, 1, 2))):
        for shot in "abc":
            p = PORT / f"port-{page}-{shot}.png"
            if not p.exists():
                print(f"{page}-{shot}: missing"); ok = False; continue
            fr = to_native(p)
            (s, idx, x, y, w) = match_at(fr, rgb, msk, wr, *pos)
            good = idx in want
            if not good:
                ok = False
            print(f"{page}-{shot}: hero={idx} {s}/{w} "
                  f"{'OK' if good else 'REGRESSION'}", flush=True)
    # s9 fig4 must stay hidden
    for shot in "abc":
        p = PORT / ("port-s9b1-%s.png" % shot)
        fr = to_native(p)
        (s, idx, x, y, w) = match_at(fr, rgb, msk, wr, 124, 70)
        hidden = s < int(w * 0.8)
        if not hidden:
            ok = False
        print(f"s9b1-{shot}: fig4@{124,70} best={idx} {s}/{w} "
              f"{'hidden OK' if hidden else 'VISIBLE - REGRESSION'}",
              flush=True)
    print("TASK3 PORT VERIFY:", "PASS" if ok else "FAIL")

if __name__ == "__main__":
    main()
