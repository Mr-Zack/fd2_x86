#!/usr/bin/env python3
"""Task 3 probe: s6 white-helm north position (76,46) in the original.

1. Renders FDICON 360,361,362,366,367,368 side by side (2x upscaled)
   to /tmp/t3-icons.png so the facing can be read off.
2. Template-matches the white helm at (76,46) and the hero at (76,70)
   on the run2 s6 bottom-box frames (step-085/087/089) and the audit
   original frames (p073/p075/p077), reporting the best icon overall
   and the scores of 360/361/362 specifically.

Usage: python3 t3_helm_probe.py
"""
import sys
sys.path.insert(0, ".")
from guard_probe import load_icons_all
import numpy as np
from PIL import Image
from pathlib import Path

def match_at(fr, rgb, msk, wr, cx, cy, span=4):
    best = (0, -1, 0, 0, 0)
    scores = {}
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
            for k in (360, 361, 362, 366, 367, 368):
                scores[k] = max(scores.get(k, 0), int(s[k]))
    return best, scores

def main():
    icons = load_icons_all()
    rgb = np.stack([ic[0] for ic in icons])
    msk = np.stack([ic[1] for ic in icons])
    wr = msk.sum(axis=(1, 2))

    # 1. render the six icons side by side, 3x upscale, with labels
    from PIL import ImageDraw
    cell = 24 * 3
    img = Image.new("RGB", (cell * 6, cell + 14), (40, 40, 40))
    d = ImageDraw.Draw(img)
    for j, idx in enumerate((360, 361, 362, 366, 367, 368)):
        ic = Image.fromarray(np.asarray(icons[idx][0]).astype(np.uint8))
        ic = ic.resize((cell, cell), Image.NEAREST)
        img.paste(ic, (j * cell, 0))
        d.text((j * cell + 4, cell + 2), str(idx), fill=(255, 255, 0))
    img.save("/tmp/t3-icons.png")
    print("wrote /tmp/t3-icons.png")

    # 2. match the s6 bottom-box frames
    frames = [
        ("run2 step-085 (s6b1)", Path("run2/native/step-085-native.png")),
        ("run2 step-087 (s6b3)", Path("run2/native/step-087-native.png")),
        ("run2 step-089 (s6b5)", Path("run2/native/step-089-native.png")),
        ("audit p073 (s6b1)",
         Path("~/workspace/goals/fd2-4/hidden_files/audit-t2/orig/p073.png").expanduser()),
        ("audit p075 (s6b3)",
         Path("~/workspace/goals/fd2-4/hidden_files/audit-t2/orig/p075.png").expanduser()),
        ("audit p077 (s6b5)",
         Path("~/workspace/goals/fd2-4/hidden_files/audit-t2/orig/p077.png").expanduser()),
    ]
    for label, p in frames:
        if not p.exists():
            print(f"{label}: missing {p}")
            continue
        fr = np.asarray(Image.open(p).convert("RGB")).astype(np.int16)
        # audit frames are 320x200 native; run2 native also 320x200
        assert fr.shape[:2] == (200, 320), f"{label}: shape {fr.shape}"
        (s, idx, x, y, w), scores = match_at(fr, rgb, msk, wr, 76, 46)
        (hs, hidx, hx, hy, hw), _ = match_at(fr, rgb, msk, wr, 76, 70)
        print(f"{label}: helmN best icon {idx} {s}/{w} @({x},{y}) "
              f"[360:{scores[360]} 361:{scores[361]} 362:{scores[362]} "
              f"366:{scores[366]} 367:{scores[367]} 368:{scores[368]}] "
              f"| hero@(76,70) icon {hidx} {hs}/{hw}", flush=True)

if __name__ == "__main__":
    main()
