#!/usr/bin/env python3
"""Sticky-overlap HUD model check (2026-12-02).

Model: the HUD side is a state variable (init L). After every cursor
move, if the cursor tile (screen rect) overlaps the rect where the HUD
currently is, the side flips to the other side; otherwise it stays.
Cursor tile: x=4+vcol*24 .. +23, y=4+vrow*24 .. +23.
HUD rects: left x5-73, right x246-314, both y161-194.
Overlap-left  <=> vrow in {6,7} and vcol <= 2.
Overlap-right <=> vrow in {6,7} and vcol >= 10.
(Equivalently: R iff overlap-left, L iff overlap-right, else keep.)

Checks the model by replaying key sequences and comparing the
predicted side with the measured side at every shot:
  * Phase A snake (seqA.txt) and Phase B probes (seqB.txt)
  * F5 probe runs P1/P4 (run_hud_probe.sh) and Q1/Q2/S5/S9
    (run_hud_probe2.sh), reconstructed from the scripts
  * F4 acceptance sequences, chained as the original ran them
    (seq1 -> edge -> edge2) and separately as the port runs them
    (fresh L at each sequence start), to check the port's
    initialisation is safe.
"""
import sys
sys.path.insert(0, "/tmp/hudfix")
from analyze import step

LEFT = (5, 161, 73, 194)
RIGHT = (246, 161, 314, 194)


def overlaps(state, rect):
    cx, cy, ox, oy = state
    vr, vc = cy - oy // 24, cx - ox // 24
    tx0, ty0 = 4 + vc * 24, 4 + vr * 24
    tx1, ty1 = tx0 + 23, ty0 + 23
    x0, y0, x1, y1 = rect
    return tx0 <= x1 and tx1 >= x0 and ty0 <= y1 and ty1 >= y0


def update_side(state, right):
    """Flip iff the cursor tile overlaps the current HUD rect."""
    if overlaps(state, RIGHT if right else LEFT):
        return not right
    return right


def simulate(keys, start=(10, 15, 96, 240), right=False):
    """Yield (state, side) after each key."""
    state, r = start, right
    for k in keys:
        state = step(state, k)
        r = update_side(state, r)
        yield state, r


def replay_file(seqfile, expected):
    """expected: label -> measured side. Returns mismatches."""
    state = (10, 15, 96, 240)
    right = False
    bad = []
    n = 0
    for line in open(seqfile):
        kind, arg = line.split()
        if kind == "K":
            state = step(state, arg)
            right = update_side(state, right)
        else:
            n += 1
            pred = "R" if right else "L"
            if expected.get(arg, pred) != pred:
                bad.append((arg, state, pred, expected[arg]))
    return n, bad


if __name__ == "__main__":
    import csv
    rows = list(csv.DictReader(open("/tmp/hudfix/probe-table.csv")))
    exp = {r["label"]: r["side"] for r in rows}
    for f in ("/tmp/hudfix/seqA.txt", "/tmp/hudfix/seqB.txt"):
        n, bad = replay_file(f, exp)
        print("%s: %d shots, %d mismatches" % (f, n, len(bad)))
        for b in bad[:10]:
            print("   ", b)
    # F5 probe runs (paths from run_hud_probe.sh / run_hud_probe2.sh)
    # probe1: start L; Left x6, Down -> P1; Up, Left x3, Right x8, Down -> P4
    p1 = (["Left"] * 6 + ["Down"], "P1", "R")
    p4 = (["Left"] * 6 + ["Down", "Up"] + ["Left"] * 3 + ["Right"] * 8
          + ["Down"], "P4", "R")
    # probe2: Left x5, Down -> Q2; Up, Right x8, Down -> Q1;
    #         Up, Left x9, Right x4, Down -> S5; Up, Right x4, Down -> S9
    q2 = (["Left"] * 5 + ["Down"], "Q2", "R")
    q1 = (["Left"] * 5 + ["Down", "Up"] + ["Right"] * 8 + ["Down"], "Q1", "R")
    s5 = (["Left"] * 5 + ["Down", "Up"] + ["Right"] * 8 + ["Down", "Up"]
          + ["Left"] * 9 + ["Right"] * 4 + ["Down"], "S5", "R")
    s9 = (["Left"] * 5 + ["Down", "Up"] + ["Right"] * 8 + ["Down", "Up"]
          + ["Left"] * 9 + ["Right"] * 4 + ["Down", "Up"] + ["Right"] * 4
          + ["Down"], "S9", "R")
    for keys, label, want in (p1, p4, q2, q1, s5, s9):
        got = None
        for state, r in simulate(keys):
            got = "R" if r else "L"
        print("F5 probe %-3s predicted %s, measured %s %s"
              % (label, got, want, "OK" if got == want else "MISMATCH"))
    # F4 sequences, chained as the original ran them in Run B:
    # seq1 from (10,15); Escape (no-op); edge from there; edge2 from there.
    SEQ1 = ["Up", "Up", "Left", "Left", "Down", "Right", "Right",
            "Down", "Up", "Left"]
    EDGE = ["Up"] * 6 + ["Left"] * 8
    EDGE2 = ["Down"] * 8 + ["Right"] * 14 + ["Up"] * 8 + ["Left"] * 2
    print("== F4 chained simulation (side at each step):")
    state, right = (10, 15, 96, 240), False
    trace = {}
    for name, keys in (("seq1", SEQ1), ("edge", EDGE), ("edge2", EDGE2)):
        print(" -- %s starts at %s side=%s" % (name, state, "R" if right else "L"))
        for i, k in enumerate(keys, 1):
            state = step(state, k)
            right = update_side(state, right)
            trace[(name, i)] = (state, "R" if right else "L")
        print("    ends at %s side=%s" % (state, "R" if right else "L"))
    # F4 rule predictions for comparison (R iff vrow==6 and vcol<=9)
    disagree = []
    for (name, i), (st, side) in trace.items():
        cx, cy, ox, oy = st
        vr, vc = cy - oy // 24, cx - ox // 24
        f4 = "R" if (vr == 6 and vc <= 9) else "L"
        if f4 != side:
            disagree.append((name, i, st, vr, vc, side, f4))
    print("sticky vs F4-rule disagreements over chained F4 steps: %d"
          % len(disagree))
    for d in disagree:
        print("   ", d)
    # Port's separate runs: edge starts fresh at (9,14) default cam;
    # edge2 starts fresh at (1,8) cam (0,168). What does the port's
    # default camera for --cursor 9 14 come out as? (checked via the
    # port trace in accept_f4; here assume (96,240) as in the chained run)
    print("== F4 separate-run simulation (fresh L at each start):")
    for name, keys, start in (("seq1", SEQ1, (10, 15, 96, 240)),
                              ("edge", EDGE, (9, 14, 96, 240)),
                              ("edge2", EDGE2, (1, 8, 0, 168))):
        sides = []
        for state, r in simulate(keys, start=start):
            sides.append("R" if r else "L")
        print("  %s: %s" % (name, "".join(sides)))
    print("== F4 chained sides per sequence:")
    for name in ("seq1", "edge", "edge2"):
        s = "".join(trace[(name, i)][1] for i in range(1, len(
            {"seq1": SEQ1, "edge": EDGE, "edge2": EDGE2}[name]) + 1))
        print("  %s: %s" % (name, s))
