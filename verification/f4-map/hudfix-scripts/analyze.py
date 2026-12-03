#!/usr/bin/env python3
"""HUD-fix probe analysis (2026-12-02).

For every probe screenshot (root 1024x768 PNG):
  * native frame = im[201:601:2, 192:832:2] (320x200), RGB -> palette-0
    index via FDOTHER entry 0 LUT;
  * HUD side from index-73 counts in the left/right HUD rects
    (left73>400 -> L, right73>400 -> R, else AMBIG);
  * cursor: bright bracket pixels (195,211,211), y<160 -> bbox;
  * camera: map-area template match vs pure FDFIELD map-3 render
    (allmaps/map03.png); expected camera (planner replay) tried first,
    full 24px search only on mismatch.
Builds the (cell, camera) -> side table, checks measured vs expected
cursor/camera, and scores candidate HUD-side rules.
Writes the probe table CSV + a summary; saves native 320x200 PNGs as
durable evidence under verification/f4-map/hudfix-probe/.
"""
import os, struct, sys
import numpy as np
from PIL import Image

ROOT = "/home/hatch/workspace/fd2_x86"
sys.path.insert(0, os.path.join(ROOT, "verification", "f2-render"))
from f2_decode import dat_entries

_b, _e = dat_entries("/home/hatch/workspace/fd2/FDOTHER.DAT")
_o, _l = _e[0]
_d = _b[_o:_o + _l]
PAL = np.array([[((_d[j * 3 + k] << 2) | (_d[j * 3 + k] >> 4))
                 for k in range(3)] for j in range(256)], dtype=np.uint8)
LUT = np.full(1 << 24, -1, dtype=np.int32)
for i, c in enumerate(PAL):
    LUT[(int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2])] = i

PURE = np.asarray(Image.open(os.path.join(
    ROOT, "verification", "f4-map", "allmaps", "map03.png")).convert("RGB")).astype(int)
VIEW_W, VIEW_H, OX0, OY0 = 312, 192, 4, 4
BRIGHT = np.array([195, 211, 211])

# map 3 cells + terrain class (FDSHAP odd entry 7, b1)
_bf, _ef = dat_entries("/home/hatch/workspace/fd2/FDFIELD.DAT")
_o, _l = _ef[9]
_fd = _bf[_o:_o + _l]
W, H = struct.unpack_from("<HH", _fd, 0)
CELLS = struct.unpack_from("<%dI" % (W * H), _fd, 4)
_bs, _es = dat_entries("/home/hatch/workspace/fd2/FDSHAP.DAT")
_o, _l = _es[7]
_SH = _bs[_o:_o + _l]
UNITS = {(10, 15): "HERO", (9, 16): "memL", (10, 16): "memC",
         (11, 16): "memR", (9, 17): "enL", (10, 17): "enC", (11, 17): "enR"}


def terrain_b1(tile):
    return _SH[tile * 4 + 1]


def load_native(p):
    im = np.asarray(Image.open(p).convert("RGB"))
    nat = im[201:601:2, 192:832:2]
    packed = (nat[:, :, 0].astype(np.int32) << 16) | \
             (nat[:, :, 1].astype(np.int32) << 8) | nat[:, :, 2].astype(np.int32)
    return nat, LUT[packed]


def hud_side(idx):
    l = int(((idx[164:192, 8:71] == 73)).sum())
    r = int(((idx[164:192, 249:312] == 73)).sum())
    side = "L" if l > 400 else ("R" if r > 400 else "?")
    return side, l, r


def hud_rects():
    return [(5, 161, 73, 194), (246, 161, 314, 194)]


def cam_diff(ref, cam):
    ox, oy = cam
    area = ref[OY0:OY0 + VIEW_H, OX0:OX0 + VIEW_W]
    cand = PURE[oy:oy + VIEW_H, ox:ox + VIEW_W]
    d = np.any(area != cand, axis=2)
    for (x0, y0, x1, y1) in hud_rects():
        d[max(0, y0 - OY0):min(VIEW_H, y1 - OY0 + 1),
          max(0, x0 - OX0):min(VIEW_W, x1 - OX0 + 1)] = False
    sx0, sy0 = 215 - ox, 350 - oy
    sx1, sy1 = 300 - ox, 445 - oy
    d[max(0, sy0):min(VIEW_H, sy1 + 1), max(0, sx0):min(VIEW_W, sx1 + 1)] = False
    return int(d.sum())


def measure_camera(ref, expected):
    if cam_diff(ref, expected) < 8000:
        return expected, cam_diff(ref, expected)
    best = None
    for oy in range(0, 480 - VIEW_H + 1, 24):
        for ox in range(0, 480 - VIEW_W + 1, 24):
            n = cam_diff(ref, (ox, oy))
            if best is None or n < best[0]:
                best = (n, (ox, oy))
    return best[1], best[0]


def measure_cursor(ref, cam):
    m = np.all(ref == BRIGHT, axis=2)
    m[160:, :] = False
    ys, xs = np.nonzero(m)
    if len(xs) == 0:
        return None
    x0 = int(xs.min()) - 7
    y0 = int(ys.min()) - 6
    ox, oy = cam
    cx = round((x0 - OX0 + ox) / 24.0)
    cy = round((y0 - OY0 + oy) / 24.0)
    return (cx, cy), (x0, y0)


# --- replay planner to get expected (cursor, camera) per shot ---
MOVES = {"Up": (0, -1), "Down": (0, 1), "Left": (-1, 0), "Right": (1, 0)}
MAX_OX, MAX_OY = 168, 288


def step(state, key):
    cx, cy, ox, oy = state
    dx, dy = MOVES[key]
    cx = max(0, min(cx + dx, 19))
    cy = max(0, min(cy + dy, 19))
    while cx - ox // 24 < 1:
        ox -= 24
    while cx - ox // 24 > 11:
        ox += 24
    while cy - oy // 24 < 1:
        oy -= 24
    while cy - oy // 24 > 6:
        oy += 24
    ox = max(0, min(ox, MAX_OX))
    oy = max(0, min(oy, MAX_OY))
    return (cx, cy, ox, oy)


def replay(seqfile):
    """label -> expected state at that shot."""
    state = (10, 15, 96, 240)
    out = {}
    for line in open(seqfile):
        kind, arg = line.split()
        if kind == "K":
            state = step(state, arg)
        else:
            out[arg] = state
    return out


def analyze(tag, seqfile, shotdir, evdir):
    exp = replay(seqfile)
    rows = []
    os.makedirs(evdir, exist_ok=True)
    for label in sorted(exp):
        p = os.path.join(shotdir, label + ".png")
        if not os.path.exists(p):
            print("  MISSING", p)
            continue
        nat, idx = load_native(p)
        Image.fromarray(nat.astype(np.uint8)).save(
            os.path.join(evdir, label + ".png"))
        side, l73, r73 = hud_side(idx)
        ecx, ecy, eox, eoy = exp[label]
        cam, ndiff = measure_camera(nat.astype(int), (eox, eoy))
        cur = measure_cursor(nat.astype(int), cam)
        mcx, mcy = cur[0] if cur else (ecx, ecy)
        ccx, ccy = (mcx, mcy) if cur else (ecx, ecy)
        cox, coy = cam
        vr, vc = ccy - coy // 24, ccx - cox // 24
        mvr, mvc = vr, vc
        cell = CELLS[ccy * W + ccx]
        ti, hi = cell & 0xFFFF, cell >> 16
        rows.append(dict(label=label, exp=(ecx, ecy), expcam=(eox, eoy),
                         meas=(mcx, mcy), meascam=cam, camdiff=ndiff,
                         ccx=ccx, ccy=ccy,
                         vrow=vr, vcol=vc, mvrow=mvr, mvcol=mvc,
                         side=side, l73=l73, r73=r73,
                         unit_above=(ccx, ccy - 1) in UNITS,
                         unit_here=UNITS.get((ccx, ccy), ""),
                         unit_above_name=UNITS.get((ccx, ccy - 1), ""),
                         tile=ti, terr=terrain_b1(ti), hi=hi))
    return rows


def rule_f4(r):
    return "R" if (r["vrow"] == 6 and r["vcol"] <= 9) else "L"


def rule_h1(r):
    return "R" if (r["vrow"] == 6 and r["vcol"] <= 9
                   and not r["unit_above"]) else "L"


def rule_h3(r):  # cursor tile occupied
    return "R" if (r["vrow"] == 6 and r["vcol"] <= 9
                   and not r["unit_here"]) else "L"


def rule_h2(r):  # map column 10
    return "R" if (r["vrow"] == 6 and r["vcol"] <= 9
                   and r["ccx"] != 10) else "L"


def rule_u(r):  # U-shape in vcol only (R at 1,5,9)
    return "R" if (r["vrow"] == 6 and r["vcol"] in (1, 5, 9)) else "L"


RULES = [("F4: vrow==6 & vcol<=9", rule_f4),
         ("H1: F4 & no unit above", rule_h1),
         ("H3: F4 & cursor tile empty", rule_h3),
         ("H2: F4 & map col != 10", rule_h2),
         ("U: vrow==6 & vcol in {1,5,9}", rule_u)]


if __name__ == "__main__":
    all_rows = []
    for tag, seq, shots in [("A", "/tmp/hudfix/seqA.txt", "/tmp/hudfix/shotsA"),
                            ("B", "/tmp/hudfix/seqB.txt", "/tmp/hudfix/shotsB")]:
        if not os.path.isdir(shots):
            print("== phase %s: no shots dir yet" % tag)
            continue
        print("== phase %s" % tag)
        rows = analyze(tag, seq, shots,
                       os.path.join(ROOT, "verification", "f4-map",
                                    "hudfix-probe"))
        print("  shots analysed: %d" % len(rows))
        bad = [r for r in rows if r["meas"] != r["exp"] or r["meascam"] != r["expcam"]]
        print("  cursor/camera mismatches vs planner: %d" % len(bad))
        for r in bad[:20]:
            print("   %s exp=%s cam=%s meas=%s cam=%s (diff %d)"
                  % (r["label"], r["exp"], r["expcam"], r["meas"],
                     r["meascam"], r["camdiff"]))
        amb = [r for r in rows if r["side"] == "?"]
        print("  ambiguous HUD side: %d" % len(amb))
        for r in amb[:10]:
            print("   %s l73=%d r73=%d" % (r["label"], r["l73"], r["r73"]))
        all_rows.extend(rows)
    if not all_rows:
        sys.exit(0)
    # --- rule scoring over all measured rows (use MEASURED vrow/vcol) ---
    print("== rule scores (measured vrow/vcol, %d rows)" % len(all_rows))
    for name, fn in RULES:
        bad = [r for r in all_rows if fn(r) != r["side"]]
        print("  %-32s mismatches %d" % (name, len(bad)))
        for r in bad[:12]:
            print("     %s cursor=%s vrow=%d vcol=%d unit_above=%s tile=%d terr=%d side=%s pred=%s"
                  % (r["label"], r["exp"], r["mvrow"], r["mvcol"],
                     r["unit_above"], r["tile"], r["terr"], r["side"], fn(r)))
    # --- consistency: same (vrow,vcol) -> same side? ---
    from collections import defaultdict
    by_vc = defaultdict(set)
    for r in all_rows:
        by_vc[(r["mvrow"], r["mvcol"])].add(r["side"])
    mixed = {k: v for k, v in by_vc.items() if len(v) > 1}
    print("== (vrow,vcol) groups with mixed sides: %d" % len(mixed))
    for k, v in sorted(mixed.items()):
        print("   vrow=%d vcol=%d -> %s" % (k[0], k[1], sorted(v)))
    by_cell = defaultdict(set)
    for r in all_rows:
        by_cell[r["exp"]].add(r["side"])
    mixed_c = {k: v for k, v in by_cell.items() if len(v) > 1}
    print("== map-cell groups with mixed sides: %d" % len(mixed_c))
    for k, v in sorted(mixed_c.items()):
        print("   cell=%s -> %s" % (k, sorted(v)))
    # --- write table CSV ---
    out_csv = "/tmp/hudfix/probe-table.csv"
    with open(out_csv, "w") as f:
        f.write("label,cx,cy,ox,oy,vrow,vcol,side,left73,right73,"
                "unit_above,unit_above_name,unit_here,tile,terr_b1,hi16,"
                "meas_cx,meas_cy,meas_ox,meas_oy,camdiff\n")
        for r in all_rows:
            f.write("%s,%d,%d,%d,%d,%d,%d,%s,%d,%d,%d,%s,%s,%d,%d,%d,%d,%d,%d,%d,%d\n"
                    % (r["label"], r["exp"][0], r["exp"][1],
                       r["expcam"][0], r["expcam"][1], r["mvrow"], r["mvcol"],
                       r["side"], r["l73"], r["r73"],
                       int(r["unit_above"]), r["unit_above_name"],
                       r["unit_here"], r["tile"], r["terr"], r["hi"],
                       r["meas"][0], r["meas"][1], r["meascam"][0],
                       r["meascam"][1], r["camdiff"]))
    print("table:", out_csv)
