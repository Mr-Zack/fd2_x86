#!/usr/bin/env python3
"""T4: locate the FDFIELD map numbers for the wild / forest / battle
dialogue backgrounds by sliding comparison against the 33 pre-rendered
FDFIELD maps (verification/f4-map/allmaps/, rendered with FDOTHER pal0
+ FDSHAP 2g by render_all.py).

Reference: the 7 composite backgrounds from T3
(verification/opening-script/backgrounds/*.npy, 200x320 palette indices,
dialogue box removed by compositing top-box + bottom-box pages).

Method (two stages):
  Stage 1 (identification): slide a 320x200 window over each of the 33
  maps on a 24 px (one tile) grid, compare (subsampled 1/16 of pixels)
  against each composite. The correct map stands out even a few px off.
  Stage 2 (refinement): for the top-3 maps per composite, slide at 1 px
  around the best coarse viewport (+/-24 px), full-res exact match.
  Reports the best map + viewport (x,y) + agreement for each background.

Sprites are baked into the composites, so a correct map+viewport is
expected at ~0.85+ (sprite pixels + palette-cycle variation), while a
wrong map sits at ~0.3-0.5. Agreement is the exact palette-index match
fraction over the whole 320x200 window.
"""
import sys
sys.path.insert(0, 'verification/f4-map')
sys.path.insert(0, 'verification/f2-render')
import numpy as np
import struct
from f2_decode import dat_entries
from shap import decode_tokens
from PIL import Image
import json

COMPS = ["wild", "forestA", "forestC", "forestB", "e1s0", "e1s1", "e1s2"]
BGDIR = "verification/opening-script/backgrounds"

def map_index(g):
    """Render map g to a palette-index image (H x W uint8), mirroring
    render_all.render_map but returning the index image instead of RGB."""
    b, e = dat_entries('/home/hatch/workspace/fd2/FDFIELD.DAT')
    o, l = e[g * 3]
    d = b[o:o + l]
    w, h = struct.unpack('<HH', d[:4])
    cells = struct.unpack('<%dI' % (w * h), d[4:4 + 4 * w * h])
    # tileset 2g
    b2, e2 = dat_entries('/home/hatch/workspace/fd2/FDSHAP.DAT')
    o2, l2 = e2[2 * g]
    d2 = b2[o2:o2 + l2]
    tw, th, cnt = struct.unpack('<HHH', d2[:6])
    offs = list(struct.unpack('<%dI' % cnt, d2[6:6 + 4 * cnt]))
    frames = []
    for i in range(cnt):
        end = offs[i + 1] if i + 1 < cnt else l2
        try:
            frames.append(decode_tokens(d2[offs[i]:end], tw, th))
        except Exception:
            frames.append((bytes(tw * th), bytes(tw * th)))
    idximg = np.zeros((h * 24, w * 24), dtype=np.uint8)
    for y in range(h):
        for x in range(w):
            lo = cells[y * w + x] & 0xFFFF
            if lo >= len(frames):
                continue
            px, wr = frames[lo]
            arr = np.frombuffer(px, dtype=np.uint8).reshape(24, 24)
            region = idximg[y * 24:(y + 1) * 24, x * 24:(x + 1) * 24]
            m = np.frombuffer(wr, dtype=np.uint8).reshape(24, 24).astype(bool)
            region[m] = arr[m]
    return idximg

def main():
    comps = {n: np.load(f"{BGDIR}/{n}.npy") for n in COMPS}
    print("rendering 33 maps to index images ...", flush=True)
    maps = {}
    for g in range(33):
        maps[g] = map_index(g)
        print(f"  map {g:02d}: {maps[g].shape}", flush=True)

    results = {}
    # ---- Stage 1: 24px grid, subsampled pixels ----
    print("\nstage 1: 24px grid over all maps (subsampled 1/16 px)", flush=True)
    stage1 = {}
    for name, comp in comps.items():
        # subsample composite: every 4th pixel
        cs = comp[::4, ::4]
        best = []  # (agree, g, x, y)
        for g, mi in maps.items():
            H, W = mi.shape
            # subsample the map the same way (offset 0); the window's
            # subsampled pixels line up with the composite's when the
            # viewport is a multiple of 4.
            ms = mi[::4, ::4]
            hs, ws = ms.shape
            ch, cw = cs.shape
            for y in range(0, hs - ch + 1, 6):  # 6 subsampled px = 24 full px
                for x in range(0, ws - cw + 1, 6):
                    win = ms[y:y + ch, x:x + cw]
                    agree = float((win == cs).mean())
                    best.append((agree, g, x * 4, y * 4))
        best.sort(reverse=True)
        stage1[name] = best[:5]
        print(f"  {name}: " + "; ".join(
            f"map{g:02d}@({x},{y})={a:.3f}" for a, g, x, y in best[:3]),
            flush=True)

    # ---- Stage 2: 1px refinement around the top-3 stage-1 hits ----
    print("\nstage 2: 1px refinement around top-3 stage-1 hits", flush=True)
    for name, comp in comps.items():
        cands = {}
        for a, g, x, y in stage1[name][:3]:
            cands.setdefault(g, []).append((x, y))
        best = (0.0, None, None, None)
        for g, pts in cands.items():
            mi = maps[g]
            H, W = mi.shape
            for (x0, y0) in pts:
                for y in range(max(0, y0 - 24), min(H - 200, y0 + 24) + 1):
                    for x in range(max(0, x0 - 24), min(W - 320, x0 + 24) + 1):
                        win = mi[y:y + 200, x:x + 320]
                        agree = float((win == comp).mean())
                        if agree > best[0]:
                            best = (agree, g, x, y)
        results[name] = {"agree": best[0], "map": best[1],
                         "x": best[2], "y": best[3]}
        print(f"  {name}: map{best[1]:02d} @ ({best[2]},{best[3]}) "
              f"agree={best[0]:.4f}", flush=True)

    print("\n=== SUMMARY ===")
    for name in COMPS:
        r = results[name]
        print(f"{name:8s} map{r['map']:02d} viewport=({r['x']},{r['y']}) "
              f"agreement={r['agree']:.4f}")
    json.dump(results, open("verification/opening-script/t4-map-locate.json", "w"),
              indent=2)
    print("wrote verification/opening-script/t4-map-locate.json")

if __name__ == "__main__":
    main()
