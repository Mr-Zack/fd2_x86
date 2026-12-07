"""T5 battle bot helpers: read the opening-battle state from a native
320x200 frame (camera (0,312)) and compute moves/attacks.

Unit icons: hero 1, friend 49, leader 109, whiteblue 361, soldier 1153.
Positions are tile-aligned; the idle bob shifts the sprite by -1/0/+1 px,
so matching tries the base icon and phase neighbours at dy -1/0/+1.
"""
import sys
sys.path.insert(0, 'verification/opening-script')
sys.path.insert(0, 'verification/f4-map')
sys.path.insert(0, 'verification/f2-render')
import numpy as np
from PIL import Image

CAMX, CAMY = 0, 312
ICONS = None

def load_icons():
    global ICONS
    if ICONS is None:
        from guard_probe import load_icons_all
        ICONS = load_icons_all()
    return ICONS

def tile_to_screen(tx, ty):
    return (4 + tx*24 - CAMX, 4 + (ty-1)*24 - CAMY + 18)

def match_unit(fr, base):
    """Best (score, n, icon_idx, tx, ty) for one unit icon (base +-1)."""
    icons = load_icons()
    best = (0, 1, -1, -1, -1)
    for icon_idx in [base-1, base, base+1]:
        if icon_idx < 0 or icon_idx >= len(icons):
            continue
        rgb, mask = icons[icon_idx]
        rgb = np.asarray(rgb).astype(int)
        mask = np.asarray(mask)
        n = int(mask.sum())
        if n == 0:
            continue
        for ty in range(0, 24):
            for tx in range(0, 24):
                sx, sy = tile_to_screen(tx, ty)
                if sx < 0 or sx+24 > 320:
                    continue
                for dy in (-1, 0, 1):
                    iy = sy + dy
                    if iy < 0 or iy+24 > 200:
                        continue
                    crop = fr[iy:iy+24, sx:sx+24]
                    if crop.shape != (24, 24, 3):
                        continue
                    eq = np.all(crop == rgb, axis=2)
                    score = int((eq & mask).sum())
                    if score > best[0]:
                        best = (score, n, icon_idx, tx, ty)
    return best

UNITS = [
    ('hero', 1, False),
    ('friend', 49, False),
    ('whiteblue', 361, False),
    ('leader', 109, True),
    ('soldier1', 1153, True),
    ('soldier2', 1153, True),
    ('soldier3', 1153, True),
]

def match_all_tiles(fr, base, thresh=0.9):
    """All (tx, ty, frac) where icon base+-1 matches at >= thresh."""
    icons = load_icons()
    hits = []
    for icon_idx in [base-1, base, base+1]:
        if icon_idx < 0 or icon_idx >= len(icons):
            continue
        rgb, mask = icons[icon_idx]
        rgb = np.asarray(rgb).astype(int)
        mask = np.asarray(mask)
        n = int(mask.sum())
        if n == 0:
            continue
        for ty in range(0, 24):
            for tx in range(0, 24):
                sx, sy = tile_to_screen(tx, ty)
                if sx < 0 or sx+24 > 320:
                    continue
                for dy in (-1, 0, 1):
                    iy = sy + dy
                    if iy < 0 or iy+24 > 200:
                        continue
                    crop = fr[iy:iy+24, sx:sx+24]
                    if crop.shape != (24, 24, 3):
                        continue
                    eq = np.all(crop == rgb, axis=2)
                    score = int((eq & mask).sum())
                    if score / n >= thresh:
                        hits.append((tx, ty, round(score / n, 3)))
    # dedupe by tile, keep best frac
    best = {}
    for tx, ty, f in hits:
        if (tx, ty) not in best or f > best[(tx, ty)]:
            best[(tx, ty)] = f
    return sorted([(tx, ty, f) for (tx, ty), f in best.items()])

def read_units(frame_path):
    """Return {name: (tx, ty, score_frac)} for units found at >=0.9.
    Soldiers share icon 1153, so they are matched as a set."""
    fr = np.asarray(Image.open(frame_path).convert('RGB')).astype(int)
    out = {}
    for name, base, enemy in UNITS:
        if name.startswith('soldier'):
            continue
        score, n, icon_idx, tx, ty = match_unit(fr, base)
        frac = score / n if n else 0
        out[name] = (tx, ty, round(frac, 3)) if frac >= 0.9 else None
    for i, (tx, ty, f) in enumerate(match_all_tiles(fr, 1153)):
        out[f'soldier{i+1}'] = (tx, ty, f)
    for i in range(1, 4):
        out.setdefault(f'soldier{i}', None)
    return out

if __name__ == '__main__':
    import json
    print(json.dumps(read_units(sys.argv[1]), indent=1))


def find_cursor_bracket(fr):
    """Find the battle cursor bracket (tile-aligned 24x24 outline).
    The bracket is drawn in a bright colour; score each tile by the
    number of very bright pixels on its border. Returns (tx, ty) or None.
    """
    best = (0, -1, -1)
    for ty in range(0, 24):
        for tx in range(0, 24):
            sx, sy = tile_to_screen(tx, ty)
            if sx < 0 or sx+24 > 320 or sy < 0 or sy+24 > 200:
                continue
            # border pixels of the 24x24 tile
            tile = fr[sy:sy+24, sx:sx+24]
            if tile.shape != (24, 24, 3):
                continue
            border = np.concatenate([
                tile[0, :].reshape(-1, 3), tile[-1, :].reshape(-1, 3),
                tile[:, 0].reshape(-1, 3), tile[:, -1].reshape(-1, 3)])
            bright = np.all(border > 200, axis=1).sum()
            if bright > best[0]:
                best = (bright, tx, ty)
    if best[0] >= 20:
        return (best[1], best[2])
    return None
