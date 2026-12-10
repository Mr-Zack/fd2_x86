"""Task 17: analyze the original playthrough frames.
1. A-burst: which pixels change over time (range animation? where?)
2. D-burst / E-burst: command-menu animation (which pixels, period?)
3. Hero position: battle-start vs F-after-2s (did the hero move to (8,14)?)
4. Menu icons in D-after-confirm: bounding boxes + colours.
"""
import numpy as np
from PIL import Image
from pathlib import Path

OUT = Path("/home/hatch/workspace/fd2_x86/verification/opening-script/t17-orig-controls")


def load(n):
    return np.asarray(Image.open(OUT / n).convert("RGB")).astype(int)


def burst_stats(tag, n):
    frs = [load(f"{tag}-{i:02d}.png") for i in range(n)]
    # pixels that ever differ from frame 0
    base = frs[0]
    changed = np.zeros(base.shape[:2], dtype=bool)
    for fr in frs[1:]:
        changed |= np.any(fr != base, axis=2)
    ys, xs = np.where(changed)
    print(f"{tag}: {len(frs)} frames, {changed.sum()} changing px")
    if len(ys):
        print(f"  bbox x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]")
        # histogram of changing-pixel rows (top 8)
        import collections
        rows = collections.Counter(ys.tolist())
        print("  top rows:", rows.most_common(8))
        cols = collections.Counter(xs.tolist())
        print("  top cols:", cols.most_common(8))
    # period: frame-to-frame mean abs diff vs frame 0, find repeat
    d = [float(np.mean(np.abs(fr - base))) for fr in frs]
    print("  mean|diff| vs frame0:", [round(v, 3) for v in d])
    return frs, changed


print("=== A burst (after Space on hero: status window?) ===")
burst_stats("A-burst", 24)
print("=== D burst (command menu?) ===")
burst_stats("D-burst", 24)
print("=== E burst (menu selection) ===")
burst_stats("E-burst", 12)
print("=== C burst (after Esc) ===")
burst_stats("C-burst", 8)

# Hero position: compare battle-start vs F-after-2s (diff bbox)
a = load("battle-start.png")
b = load("F-after-2s.png")
diff = np.any(a != b, axis=2)
ys, xs = np.where(diff)
print(f"battle-start vs F-after-2s: {diff.sum()} diff px, bbox x[{xs.min()},{xs.max()}] y[{ys.min()},{ys.max()}]")
# sample the hero's old tile (7,14) and new tile (8,14) regions in both frames
# native 320x200, tile 16px; camera (0,312): screen = (tx*16, ty*16-312)
for (tx, ty) in [(7, 14), (8, 14), (9, 14), (9, 15)]:
    sx, sy = tx * 16, ty * 16 - 312
    if 0 <= sy < 184:
        print(f"  tile ({tx},{ty}) screen ({sx},{sy}): start mean {a[sy:sy+16, sx:sx+16].mean(axis=(0,1)).round(0)} end mean {b[sy:sy+16, sx:sx+16].mean(axis=(0,1)).round(0)}")
