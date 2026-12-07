"""S1 state-driven bot helpers: classify a native 320x200 original
battle frame and locate the cursor bracket.

State detectors (all on the 320x200 native frame):
  dialogue_top / dialogue_bottom : dialogue box fill (40,69,138) covers
    the box interior strip (top: rows 75-85, cols 10-220; bottom:
    rows 185-195, cols 100-300).
  status_full : full-screen status window, blue (56,85,154) covers
    most of the frame.
  banner : gold pixels (R>150, G 100-200, B<100) in rows 80-140 > 200.
  hud : HUD region (rows 161:195, cols 5:74) matches the step-140
    reference HUD region (>0.90) -- same method as the T5 probes.
  map : none of the above (bare map, cut-in or post-HUD).

Cursor bracket: the ring is the 24x24 kCursorRing pattern (indices
96-101 / 187-191 / 254, 255 = bare tile), drawn under the sprites.
Palette is FDOTHER entry 0 (DAC 6-bit -> RGB8). Score each visible
tile by the fraction of ring cells whose pixel exactly equals the
palette RGB; the cursor tile scores highest. Ring cells covered by
a sprite do not match, so the threshold is ~0.5, not 0.9.
"""
import struct
import numpy as np
from PIL import Image

REPO = "/home/hatch/workspace/fd2_x86"
DLG_BLUE = np.array([40, 69, 138])
STATUS_BLUE = np.array([56, 85, 154])

# kCursorRing from src/cursor_frame.inc (24x24, 255 = bare tile).
# Parsed from the C source at import time (no hand transcription).
def _load_ring():
    rows = []
    for line in open(REPO + "/src/cursor_frame.inc"):
        line = line.strip()
        if line.startswith("{") and line.endswith("},"):
            nums = line.strip("{} ,").split(",")
            vals = [int(x) for x in nums if x.strip() != ""]
            if len(vals) == 24:
                rows.append(vals)
    assert len(rows) == 24, len(rows)
    return np.array(rows, dtype=np.uint8)

RING = _load_ring()
RING_MASK = RING != 255

_PAL = None

def palette():
    global _PAL
    if _PAL is None:
        data = open(REPO + "/data/FDOTHER.DAT", "rb").read()
        off = struct.unpack_from("<I", data, 6)[0]
        pal = data[off:off + 768]
        def dac(v):
            return (v << 2) | (v >> 4)
        _PAL = np.array(
            [[dac(pal[i * 3]), dac(pal[i * 3 + 1]), dac(pal[i * 3 + 2])]
             for i in range(256)], dtype=np.uint8)
    return _PAL

def tile_to_screen(tx, ty, camx=0, camy=312):
    """Unit icon top-left (icon rows 0-5 sit in tile (x, y-1))."""
    return (4 + tx * 24 - camx, 4 + (ty - 1) * 24 - camy + 18)

def ring_to_screen(tx, ty, camx=0, camy=312):
    """Cursor-ring rect top-left (kOrigin + tile*24 - camera)."""
    return (4 + tx * 24 - camx, 4 + ty * 24 - camy)

def load_frame(path):
    return np.asarray(Image.open(path).convert("RGB")).astype(int)

def _frac_blue(fr, r0, r1, c0, c1, blue):
    reg = fr[r0:r1, c0:c1]
    eq = np.all(reg == blue, axis=2)
    return float(eq.mean())

def _gold_frac(fr, r0, r1, c0, c1):
    reg = fr[r0:r1, c0:c1]
    gold = ((reg[:, :, 0] > 150) & (reg[:, :, 1] >= 100) &
            (reg[:, :, 1] <= 200) & (reg[:, :, 2] < 100))
    return float(gold.mean())

# Banner text references (the exact gold glyphs at (97,87) 135x9).
# The p1 move-range blob is also gold and covers this rect, so a gold
# count alone misfires in p1; template-match the text instead.
_BANNER_REFS = None

def _gold_mask(rect):
    """Gold banner-text pixels: R>200, G>100, B<100. Catches both
    gold shades (255,170,24) and (255,207,77)."""
    return ((rect[:, :, 0] > 200) & (rect[:, :, 1] > 100) &
            (rect[:, :, 2] < 100))

def _banner_refs():
    global _BANNER_REFS
    if _BANNER_REFS is None:
        _BANNER_REFS = []
        for name in ("enemy-phase-banner.png", "player-phase-banner.png"):
            try:
                fr = load_frame(REPO + "/verification/opening-script/t5-r2r3/" + name)
                _BANNER_REFS.append(_gold_mask(fr[87:96, 97:232]))
            except FileNotFoundError:
                pass
    return _BANNER_REFS

_TITLE_REF = None

def is_title(fr):
    """True when the frame is the FD2 title screen (START/LOAD/
    CONTINUE). The party wiped in run 30 turn 2's enemy phase
    returned the game to the title, and wait_enemy_phase waited
    the full 150 s for a PLAYER PHASE banner that never comes.
    The title is static (consecutive captures identical), so a
    near-exact pixel match against the saved reference works."""
    global _TITLE_REF
    if _TITLE_REF is None:
        # Load with PIL (RGB), NOT cv2: cv2.imread returns BGR,
        # and the live frames are RGB, so a cv2-loaded reference
        # never matches (run 29/31/35: the game WAS on the title
        # for 75 s and is_title still returned False because the
        # R and B channels were swapped).
        from PIL import Image
        _TITLE_REF = np.asarray(
            Image.open(REPO +
                       "/verification/opening-script/title-ref.png")
            .convert("RGB")).astype(int)
    if _TITLE_REF is None or _TITLE_REF.shape != fr.shape:
        return False
    return float(np.mean(np.all(fr == _TITLE_REF, axis=2))) > 0.98

def banner_kind(fr):
    """'enemy' / 'player' if that phase banner is showing, else None.
    Compares only the gold-text mask (IoU) so the map background
    behind the text does not matter. A whole-rect exact match fails
    whenever the background differs (the opening battle's banner
    scored <0.90 that way although the text was plainly visible).
    The p1 move-range gold blob does not match either letter shape
    (IoU 0.000 on p1 frames), so no false positives there."""
    m = _gold_mask(fr[87:96, 97:232])
    if int(m.sum()) < 100:
        return None
    best = (None, 0.0)
    for kind, ref in zip(("enemy", "player"), _banner_refs()):
        union = int((m | ref).sum())
        iou = float((m & ref).sum()) / union if union else 0.0
        if iou > best[1]:
            best = (kind, iou)
    return best[0] if best[1] > 0.5 else None

def is_banner(fr):
    """True if the banner text (ENEMY/PLAYER PHASE) is showing."""
    return banner_kind(fr) is not None

def classify(fr, hud_ref=None):
    """Return a state string for a 320x200 frame."""
    # Dialogue boxes first (they cover the map).
    if _frac_blue(fr, 75, 86, 10, 220, DLG_BLUE) > 0.5:
        return "dialogue_top"
    if _frac_blue(fr, 185, 196, 100, 300, DLG_BLUE) > 0.5:
        return "dialogue_bottom"
    # Full-screen status window.
    if _frac_blue(fr, 0, 200, 0, 320, STATUS_BLUE) > 0.4:
        return "status_full"
    # Small status window (Return on a unit): blue (56,85,154) panel
    # at the top-left (or top-right). The cursor ring stays visible
    # under it, so ring presence does NOT rule it out.
    if (_frac_blue(fr, 8, 35, 10, 95, STATUS_BLUE) > 0.3 or
            _frac_blue(fr, 8, 35, 225, 310, STATUS_BLUE) > 0.3):
        return "status_small"
    # Banner: template-match the gold text at (97,87) 135x9.
    # (A gold count alone misfires on the p1 move-range blob.)
    if is_banner(fr):
        return "banner"
    # HUD region vs step-140.
    if hud_ref is not None:
        a = fr[161:195, 5:74]
        b = hud_ref[161:195, 5:74]
        if float(np.mean(np.all(a == b, axis=2))) > 0.90:
            return "map_hud"
    return "map"

_REF140 = None

def ref140():
    global _REF140
    if _REF140 is None:
        _REF140 = load_frame(REPO + "/verification/opening-script/run2/native/step-140-native.png")
    return _REF140

def measure_camera(fr):
    """Camera (camx, camy) of a battle frame, by matching the dirt-patch
    terrain (rows 60-120, cols 100-200) against the step-140 reference
    (camera (0,312)). Returns whole-tile offsets; (0,312) when the
    match is poor. Only reliable in Map/p2 states (the p1 move-range
    blob corrupts the template region). NOTE: the template matches
    battle frames poorly (mean sq-diff 4000-7000 vs a 1000 cut-off),
    so this often falls back to (0,312); the units-based
    camera_from_units (with current friendly positions) is the real
    correction and runs inside Bot.units()."""
    ref = ref140()
    tmpl = ref[60:120, 100:200]
    best = (1e18, 0, 0)
    for dy in range(-48, 49):
        for dx in range(-48, 49):
            y0, y1 = 60 + dy, 120 + dy
            x0, x1 = 100 + dx, 200 + dx
            if y0 < 0 or y1 > 200 or x0 < 0 or x1 > 320:
                continue
            cand = fr[y0:y1, x0:x1]
            d = float(np.mean(np.sum((cand.astype(int) - tmpl.astype(int)) ** 2, axis=2)))
            if d < best[0]:
                best = (d, dx, dy)
    if best[0] > 1000:
        return (0, 312)
    # snap to whole tiles
    dx = round(best[1] / 24) * 24
    dy = round(best[2] / 24) * 24
    return (-dx, 312 - dy)

def camera_from_units(reported, true_pos, assumed=(0, 312)):
    """True camera from read_units output and the units' known true
    tiles. `reported` was computed with camera `assumed`; a unit's
    reported tile = true tile + (assumed - true)/24, so
    true = assumed - 24*(reported - true). Only the three FRIENDLIES
    vote: the leader and the soldiers move on their own (the leader
    walks east in the enemy phase), so their true tiles go stale and
    their votes corrupt the camera (run 10 turn 3). The caller must
    keep true_pos current for the friendlies (the BattleBot syncs it
    from its tracked fpos after every action)."""
    votes = []
    for name in ("hero", "friend", "whiteblue"):
        r = reported.get(name)
        t = true_pos.get(name)
        if r is None or t is None:
            continue
        dx = (r[0] - t[0]) * 24
        dy = (r[1] - t[1]) * 24
        votes.append((assumed[0] - dx, assumed[1] - dy))
    if not votes:
        return assumed
    # consensus (most common vote)
    from collections import Counter
    return Counter(votes).most_common(1)[0][0]

def find_cursor(fr, camx=0, camy=312):
    """Best (score, tx, ty) for the cursor ring; None if < 0.45.
    The ring under a sprite scores lower (a greyed-out unit's tile
    scored 0.471; a live unit's 0.55-0.77), while frames with the ring
    hidden score at most 0.255 (dialogue) / 0.13 (p2, banner), so
    0.45 separates the real ring from noise. (Was 0.35; in the
    northern map area a tree/rock can score 0.35-0.45 and be read as
    a stuck ring -- run 25 turn 7: the ring 'stuck' on (10,13), the
    hero's vacated tile, while the whiteblue at (10,14) could never
    be reached. 0.5 missed the ring on a greyed unit's tile, so
    0.45 is the compromise: above the noise, below the 0.471
    greyed-ring floor.)"""
    pal = palette()
    ring_rgb = pal[RING]  # 24x24x3
    best = (0.0, -1, -1)
    for ty in range(0, 24):
        for tx in range(0, 24):
            sx, sy = ring_to_screen(tx, ty, camx, camy)
            if sx < 0 or sx + 24 > 320 or sy < 0 or sy + 24 > 200:
                continue
            tile = fr[sy:sy + 24, sx:sx + 24]
            if tile.shape != (24, 24, 3):
                continue
            eq = np.all(tile == ring_rgb, axis=2)
            score = float((eq & RING_MASK).sum() / RING_MASK.sum())
            if score > best[0]:
                best = (score, tx, ty)
    if best[0] < 0.45:
        return None
    return best
