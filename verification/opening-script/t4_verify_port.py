#!/usr/bin/env python3
"""Task 4 port verification: s4-s5 walking frames.

For each s4/s5 bottom-box page (s4b2, s5b2, s5b3) and each shot a/b/c,
template-matches fig1 (28,70), fig2 (76,70), hero (100,70) and fig4
(124,70) in the port frames (forestb/port/port-sNbM-{a,b,c}.png).

Pass criteria (original semantics, t3b time series + audit/run2):
- s4b2: fig1 = 900 on every shot (frozen in the original: 40/40
  frames + both earlier runs, phase-independent).
- s5: fig1 in {108, 109, 110} (walk base 109).
- s4+s5: fig2 in {369, 370, 371} (walk base 370).
- hero in {3,4,5}, fig4 in {51,52,53} (idle, unchanged).
- Phase-locked on the shared idle bob: hero 4 -> fig1 109 / fig2 370,
  hero 3 -> fig1 108 / fig2 369, hero 5 -> fig1 110 / fig2 371.
  (fig1=900 on s4 is exempt: it is frozen, not phase-dependent.)
Regression spot-checks: s6 helmN in {360,361,362} phase-locked,
s8b2 hero side-facing, s9b1 hero front-facing + fig4 hidden.

Usage: python3 t4_verify_port.py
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
    expect_f1 = {4: 109, 3: 108, 5: 110}
    expect_f2 = {4: 370, 3: 369, 5: 371}
    ok = True
    for page in ("s4b2", "s5b2", "s5b3"):
        for shot in "abc":
            p = PORT / f"port-{page}-{shot}.png"
            if not p.exists():
                print(f"{page}-{shot}: missing"); ok = False; continue
            fr = to_native(p)
            f1 = match_at(fr, rgb, msk, wr, 28, 70)
            f2 = match_at(fr, rgb, msk, wr, 76, 70)
            he = match_at(fr, rgb, msk, wr, 100, 70)
            f4 = match_at(fr, rgb, msk, wr, 124, 70)
            msgs = []
            if page == "s4b2":
                if f1[1] != 900:
                    ok = False; msgs.append("FIG1-NOT-900")
            else:
                if f1[1] not in (108, 109, 110):
                    ok = False; msgs.append("FIG1-NOT-WALK")
                elif expect_f1.get(he[1]) != f1[1]:
                    ok = False; msgs.append("FIG1-PHASE")
            if f2[1] not in (369, 370, 371):
                ok = False; msgs.append("FIG2-NOT-WALK")
            elif expect_f2.get(he[1]) != f2[1]:
                ok = False; msgs.append("FIG2-PHASE")
            if he[1] not in (3, 4, 5):
                ok = False; msgs.append("HERO")
            if f4[1] not in (51, 52, 53):
                ok = False; msgs.append("FIG4")
            print(f"{page}-{shot}: fig1={f1[1]} fig2={f2[1]} hero={he[1]} "
                  f"fig4={f4[1]} {'OK' if not msgs else 'FAIL:' + ','.join(msgs)}",
                  flush=True)
    # regression spot-checks: s6 helmN, s8b2, s9b1
    for page, shot in (("s6b1", "a"), ("s6b3", "a"), ("s6b5", "a")):
        p = PORT / f"port-{page}-{shot}.png"
        fr = to_native(p)
        helm = match_at(fr, rgb, msk, wr, 76, 46)
        hero = match_at(fr, rgb, msk, wr, 76, 70)
        good = helm[1] in (360, 361, 362) and {4: 361, 3: 360, 5: 362}.get(hero[1]) == helm[1]
        if not good:
            ok = False
        print(f"{page}-{shot}: helmN={helm[1]} hero={hero[1]} "
              f"{'OK' if good else 'REGRESSION'}", flush=True)
    for page, want in (("s8b2", (3, 4, 5)), ("s9b1", (0, 1, 2))):
        p = PORT / f"port-{page}-a.png"
        fr = to_native(p)
        he = match_at(fr, rgb, msk, wr, 100, 70)
        good = he[1] in want
        if not good:
            ok = False
        print(f"{page}-a: hero={he[1]} {'OK' if good else 'REGRESSION'}",
              flush=True)
    p = PORT / "port-s9b1-a.png"
    fr = to_native(p)
    f4 = match_at(fr, rgb, msk, wr, 124, 70)
    hidden = f4[0] < int(f4[4] * 0.8)
    if not hidden:
        ok = False
    print(f"s9b1-a: fig4 best={f4[1]} {f4[0]}/{f4[4]} "
          f"{'hidden OK' if hidden else 'VISIBLE - REGRESSION'}", flush=True)
    print("TASK4 PORT VERIFY:", "PASS" if ok else "FAIL")

if __name__ == "__main__":
    main()
