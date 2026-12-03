#!/usr/bin/env python3
"""HUD-fix probe planner (2026-12-02).

Simulates the port's camera rule (verified vs original, F4 §4.2) and
plans key sequences:
  Phase A: snake over all 400 map-3 cells (row-major, alternating
    direction), shooting after every key.
  Phase B: targeted discriminating probes, each approached from a
    controlled direction (default: from above, i.e. final key Down),
    chained with BFS shortest paths between (cursor, camera) states.
Writes /tmp/hudfix/seqA.txt and /tmp/hudfix/seqB.txt:
  lines: "K <Key>" or "S <label>" (take a screenshot labelled <label>).
Also prints the predicted (cursor, camera, vrow, vcol) at every shot.
"""
from collections import deque

W, H = 20, 20
VIEW_W, VIEW_H = 312, 192
MAX_OX, MAX_OY = W * 24 - VIEW_W, H * 24 - VIEW_H  # 168, 288
START = (10, 15, 96, 240)

MOVES = {"Up": (0, -1), "Down": (0, 1), "Left": (-1, 0), "Right": (1, 0)}


def step(state, key):
    cx, cy, ox, oy = state
    dx, dy = MOVES[key]
    nx = max(0, min(cx + dx, W - 1))
    ny = max(0, min(cy + dy, H - 1))
    cx, cy = nx, ny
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


def vrow_vcol(state):
    cx, cy, ox, oy = state
    return cy - oy // 24, cx - ox // 24


def bfs(start, goal):
    """Shortest key list from start state to goal state (or None)."""
    if start == goal:
        return []
    prev = {start: None}
    q = deque([start])
    while q:
        s = q.popleft()
        for k in ("Up", "Down", "Left", "Right"):
            ns = step(s, k)
            if ns == s or ns in prev:
                continue
            prev[ns] = (s, k)
            if ns == goal:
                path = []
                cur = ns
                while prev[cur] is not None:
                    ps, pk = prev[cur]
                    path.append(pk)
                    cur = ps
                return path[::-1]
            q.append(ns)
    return None


def emit(out, keys, state):
    for k in keys:
        state = step(state, k)
        out.append(("K", k))
    return state


def phase_a():
    out = [("S", "A-start-10-15")]
    state = START
    # go to (0,0): Up x15, Left x10
    for k in ["Up"] * 15 + ["Left"] * 10:
        state = step(state, k)
        out.append(("K", k))
        out.append(("S", "A-%d-%d" % (state[0], state[1])))
    # snake rows 0..19; row y even: L->R, odd: R->L
    for y in range(20):
        direction = "Right" if y % 2 == 0 else "Left"
        for _ in range(19):
            state = step(state, direction)
            out.append(("K", direction))
            out.append(("S", "A-%d-%d" % (state[0], state[1])))
        if y < 19:
            state = step(state, "Down")
            out.append(("K", "Down"))
            out.append(("S", "A-%d-%d" % (state[0], state[1])))
    return out, state


def phase_b():
    out = [("S", "B-start-10-15")]
    state = START
    # (label, waypoint state or None, final keys, target state)
    probes = [
        ("B-D0-10-16-from-above", (10, 15, 96, 240), ["Down"]),
        ("B-D6-10-16-from-below", (10, 17, 96, 264), ["Up"]),
        # NOTE: (10,17,96,240) is unreachable: at row 17 the camera must
        # scroll oy to 264 (vrow 6). So from-below lands at
        # (10,16,96,264), vrow 5 -- a different camera state than D0.
        ("B-D5-10-16-from-right", (15, 16, 96, 240),
         ["Left"] * 5),
        ("B-D1-6-16-vcol6", (6, 15, 0, 240), ["Down"]),
        ("B-D4-11-16-vcol6", (11, 15, 120, 240), ["Down"]),
        ("B-D2-10-16-vcol9", (10, 15, 24, 240), ["Down"]),
        ("B-D9-10-17-vcol9", (10, 16, 24, 240), ["Down"]),
        ("B-D3-10-16-vcol3", (10, 15, 168, 240), ["Down"]),
        ("B-D7a-5-17-vrow7", (5, 16, 96, 240), ["Down"]),
        ("B-D7b-13-17-vrow7", (13, 16, 96, 240), ["Down"]),
        ("B-D8-0-16-vcol0", (0, 15, 0, 240), ["Down"]),
        ("B-D9b-19-16-vcol12", (19, 15, 168, 240), ["Down"]),
    ]
    for label, waypoint, final_keys in probes:
        path = bfs(state, waypoint)
        assert path is not None, (label, state, waypoint)
        state = emit(out, path, state)
        assert state == waypoint, (label, state, waypoint)
        state = emit(out, final_keys, state)
        out.append(("S", label))
        cx, cy, ox, oy = state
        vr, vc = vrow_vcol(state)
        print("%s -> cursor=(%d,%d) cam=(%d,%d) vrow=%d vcol=%d"
              % (label, cx, cy, ox, oy, vr, vc))
    return out, state


if __name__ == "__main__":
    import os
    os.makedirs("/tmp/hudfix", exist_ok=True)
    seqA, endA = phase_a()
    with open("/tmp/hudfix/seqA.txt", "w") as f:
        for kind, arg in seqA:
            f.write("%s %s\n" % (kind, arg))
    shotsA = [a for k, a in seqA if k == "S"]
    keysA = [a for k, a in seqA if k == "K"]
    print("Phase A: %d keys, %d shots, end state %s" % (len(keysA), len(shotsA), endA))
    cells = set()
    for s in shotsA:
        if s.startswith("A-") and s != "A-start-10-15":
            cells.add(s[2:])
    print("Phase A distinct cells shot: %d (expect 400)" % len(cells))
    seqB, endB = phase_b()
    with open("/tmp/hudfix/seqB.txt", "w") as f:
        for kind, arg in seqB:
            f.write("%s %s\n" % (kind, arg))
    print("Phase B: %d actions, end state %s"
          % (len(seqB), endB))
