#!/usr/bin/env python3
"""Compare the original's DFS path order (0x4e4f6/0x4e5cc/0x4e751) with
the port's Dijkstra findPath for every reachable destination of the
hero in the first battle.

Original model (from decompile-f7d 0x4e5cc + decompile-t17b 0x4e680):
- DFS explores neighbours in order E(+x), W(-x), S(+y), N(-y).
- A step is allowed only if the path's remaining budget at the
  neighbour is >= the flood's recorded remaining there (0x4e680:
  new remaining < stored -> prune). I.e. the DFS only follows
  shortest-cost prefixes.
- 0x4e751 records the path at the target when the step count
  (depth) is <= the best depth seen, replacing on equal (so the
  LAST minimal-step path in DFS order wins).
- Enemy-occupied tiles are blocked; friendly tiles are passable.

Port model (Battle::findPath): Dijkstra, neighbours E,W,S,N,
priority queue ordered by (cost, tile); a tile's parent is set on
first discovery with a strictly lower cost (equal cost does not
replace), so the FIRST shortest path in (cost, tile) order wins.

If the two agree on every destination, the DFS/Dijkstra question is
settled for the first battle. Destinations where they differ are
listed with both paths.
"""
import heapq
import struct
import sys
from pathlib import Path

DATA = Path("/home/hatch/workspace/fd2_x86/data")


def parse_dat(path):
    d = open(path, "rb").read()
    assert d[:6] == b"LLLLLL"
    first = struct.unpack_from("<I", d, 6)[0]
    n = (first - 6) // 4
    offs = [struct.unpack_from("<I", d, 6 + 4 * i)[0] for i in range(n)]
    return [d[offs[i]:offs[i + 1]] for i in range(n - 1)]


def main():
    shap = parse_dat(DATA / "FDSHAP.DAT")
    field = parse_dat(DATA / "FDFIELD.DAT")
    cats = [shap[1][i * 4 + 1] for i in range(300)]
    m = field[0]
    w, h = struct.unpack_from("<HH", m, 0)
    cells = [struct.unpack_from("<I", m, 4 + 4 * i)[0] for i in range(w * h)]
    frames = [c & 0xFFFF for c in cells]
    rec = [1, 20, 1, 2, 2, 20]  # moveIdx 5
    MV = 4
    start = (7, 14)
    enemies = {(10, 15), (2, 18), (3, 18), (5, 19)}

    def step_cost(x, y):
        return rec[cats[frames[y * w + x]]]

    # Flood costs (Dijkstra) from the start.
    flood = {start: 0}
    pq = [(0, start)]
    while pq:
        c, t = heapq.heappop(pq)
        if flood.get(t) != c:
            continue
        if MV - c <= 0:
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = t[0] + dx, t[1] + dy
            if not (0 <= nx < w and 0 <= ny < h):
                continue
            if (nx, ny) in enemies:
                continue
            nc = c + step_cost(nx, ny)
            if nc > MV:
                continue
            if flood.get((nx, ny), 10 ** 9) <= nc:
                continue
            flood[(nx, ny)] = nc
            heapq.heappush(pq, (nc, (nx, ny)))
    print("reachable tiles:", len(flood))

    # Port Dijkstra findPath (replicates Battle::findPath).
    def port_path(dest):
        if dest == start:
            return []
        cost = {start: 0}
        parent = {}
        pq = [(0, start)]
        while pq:
            c, t = heapq.heappop(pq)
            if cost.get(t) != c:
                continue
            if t == dest:
                break
            if MV - c <= 0:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = t[0] + dx, t[1] + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                if (nx, ny) in enemies:
                    continue
                nc = c + step_cost(nx, ny)
                if nc > MV:
                    continue
                if cost.get((nx, ny), 10 ** 9) <= nc:
                    continue
                cost[(nx, ny)] = nc
                parent[(nx, ny)] = t
                heapq.heappush(pq, (nc, (nx, ny)))
        if dest not in cost:
            return None
        path, cur = [], dest
        while cur != start:
            path.append(cur)
            cur = parent[cur]
        return list(reversed(path))

    # Original DFS (0x4e5cc order E,W,S,N; shortest-cost prefixes
    # only; record on steps < best, FIRST minimal path wins).
    # Corrected 2026-12-09: the "last wins" reading of 0x4e751 was
    # refuted by the (4,15) measurement (original walks WEST first,
    # not south first). The (8,15) measurement (EAST first) rules
    # out the port's Dijkstra. First-minimal-wins is the model that
    # matches both measured destinations.
    sys.setrecursionlimit(10000)

    def orig_path(dest):
        if dest == start:
            return []
        best = [10 ** 9]
        best_path = [None]
        stack = [start]

        def dfs(t, cost):
            # 0x4e751: check the target at this tile.
            if t == dest:
                steps = len(stack) - 1
                if steps < best[0]:
                    best[0] = steps
                    best_path[0] = list(stack[1:])
            if MV - cost <= 0:
                return
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = t[0] + dx, t[1] + dy
                if not (0 <= nx < w and 0 <= ny < h):
                    continue
                if (nx, ny) in enemies:
                    continue
                if (nx, ny) in stack:
                    continue  # no cycles on the current path
                nc = cost + step_cost(nx, ny)
                if nc > MV:
                    continue
                # 0x4e680 prune: only follow a shortest-cost prefix.
                if flood.get((nx, ny), 10 ** 9) < nc:
                    continue
                stack.append((nx, ny))
                dfs((nx, ny), nc)
                stack.pop()

        dfs(start, 0)
        return best_path[0]

    diffs = 0
    for dest in sorted(flood):
        p = port_path(dest)
        o = orig_path(dest)
        if p != o:
            diffs += 1
            print(f"DIFF dest {dest}: port={p} orig={o}")
    print(f"destinations compared: {len(flood)}, differing: {diffs}")
    if diffs == 0:
        print("CONCLUSION: port Dijkstra and original DFS agree on "
              "every reachable destination for the hero (MV 4).")


if __name__ == "__main__":
    main()
