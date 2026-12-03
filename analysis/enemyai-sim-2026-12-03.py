#!/usr/bin/env python3
"""FD2 F7 enemy-AI fit simulator — 2026-12-03.

Literal transliteration of the original enemy-turn engine, for fitting the
verified turn-3 distribution (IMPLEMENT-2026-12-03 §3: 16 in-view enemies).

Function map (FD2.EXE code addresses; decompiles under analysis/):
  1d8ba  enemy-phase driver: pass 1 (1598a+1567e, act if 3c23>5 or 3c33>5),
         pass 2 (13a9f for every remaining enemy), array order u7..u23.
  13a9f  per-unit AI dispatcher, mode = unit[0x34] & 0xf.
         Mode 0: 14ef0 -> 14121 -> 13e9c -> 13fd4 (regen). All ch3 enemies mode 0.
  14ef0  act in place if a good attack exists: 14237 (physical) + 1598a (spell)
         + 1567e (item); branch tree over 3c4f/3c23/3c33.
  14237  physical scoring: flood MV, 14b16 row-major tiles, 14818 per tile,
         class 0/8/18, counter penalty via 1debe, strict-> best keeping.
  1598a  spell scoring: 1c269 spell list, flood budget rec[3], 14818 range
         rec[4], 15b77 per-target score, ties by strictly greater power.
  1567e  item scoring: gated by item record byte 0xd != 0. All ch3 enemy
         item records have byte 0xd == 0, so 3c33 is always 0 here.
  1548e  attack executor: 14b78 to best tile (3c43,3c47), then 2e2b0 physical
         combat (3af9 == 0 in ch3, verified from save[0xa07]).
  15311  cast best spell from best tile (3c27,3c2b); caster does NOT move.
  14b78  movement: stage A DFS mode 0 (budget MV) to target; stage B if
         unreachable: DFS mode 1 budget 28, farthest MV-reachable tile along
         that path becomes the new target; stage C: flood MV, 146d1, 14b16,
         pick reachable tile minimising Manhattan distance to target,
         tie-break minimise ||dx|-|dy||, first in row-major wins; DFS mode 0
         to the chosen tile and walk (13488).
  14121  move toward nearest opposing unit: DFS mode 2 budget 28; the LAST
         0x40 tile recorded (4e703) in DFS order wins; 14b78 to it.
  13e9c  fallback: strictly smallest Manhattan distance to an opposing unit
         (ties keep lowest array index), 14b78 to it.
  4e390/4e42c/4e4be  flood: max-remaining, signed-byte compare, 0x40 blocked,
         0x80 enterable-not-passable (remaining := 0).
  4e4f6/4e5cc/4e680  DFS: direction order EAST(3), WEST(1), SOUTH(0), NORTH(2);
         strictly-greater remaining acceptance (mode 1 also accepts equal
         remaining with strictly greater direction-change count, 4e71f);
         mode 2 records 0x40 tiles via 4e703 and recurses through them;
         mode 0/1 records the path via 4e751 when the target is reached
         with depth <= best (equal depth replaces), depth != 0.
  14818  target count: flood moveRec 0 budget rng (rng < 0x10), minR
         exclusion (Manhattan < minR -> remaining := -1), faction filter,
         array order, alive only (byte5 & 1 == 0).
  14b16  row-major enumeration of flood tiles with remaining != -1.
  145cd  mark opposing tiles 0x40 + neighbours 0x80 (bounds-checked).
  146d1  blank remaining at other same-side alive units' tiles.
  1f183  terrain AP/DP adjustment gate: returns 0 for ALL 24 live units
         (byte+0x1f is 1, or 6 for u3; moveRec != 0x13; cls != 0x1c), so
         14237 scoring has NO terrain adjustment. (2f7b6 damage DOES apply
         terrain, per the port's calcDamage — separate function.)
  2f7b6/2e2b0  combat (port's calcDamage/resolveCombat): hit iff
         rng%100 < HIT-EV; crit iff rng%100 < kCritTable[moveRec-1] halves DP;
         dmg = ((AP'-DP')*9/10) + rng%(dmg/9); double attack 3% while the
         target survives; counter iff target alive, dist == 1, target weapon
         minR == 1. RNG: state = ROL16(state - 0x6fec, 3).
  2ff01  spell 0 damage: NOT fully decompiled; approximated as hit iff
         rng%100 < 90, damage = power (50). Sensitivity variants below.

Assumptions / open items (see report F7-ENEMY-AI-2026-12-03.md):
  * 14b78's return value is the free() leftover EAX; treated as nonzero
    (empirically no double-move is observed). Unobservable in turns 1-2.
  * Scene hooks table[0x1b19][3c03] / table[0x1b91][1a8f] are no-ops in
    turns 1-2 (not verified).
  * Combat RNG initial state is unknown (DOS runtime seeded); the sim sweeps
    seeds 1..N and reports position stability.
  * Friendly moves are the X3/X4 inputs: T1 L (9,17)->(8,12); T2 L (8,12)->(8,10).
"""
import struct
import sys

FD2 = '/home/hatch/workspace/fd2'
W = 20
H = 20

# ---------------------------------------------------------------- data ----
EXE = open(FD2 + '/FD2.EXE', 'rb').read()


def dat_entry(path, e):
    d = open(path, 'rb').read()
    def off(i):
        return struct.unpack_from('<I', d, 6 + 4 * i)[0]
    return d[off(e):off(e + 1)]


def decrypt_save(path):
    data = bytearray(open(path, 'rb').read())
    def rol16(v, n):
        return ((v << n) | (v >> (16 - n))) & 0xFFFF
    dx = 0x00a5
    for i in range(len(data)):
        dx = (dx + 0x9014) & 0xFFFF
        dx = rol16(dx, 3)
        data[i] ^= dx & 0xFF
    return bytes(data)


# Map frames: FDFIELD entry 9 (u16 w, u16 h, 400 x u32 frame).
_f9 = dat_entry(FD2 + '/FDFIELD.DAT', 9)
assert len(_f9) == 1604, len(_f9)
mw, mh = struct.unpack_from('<HH', _f9, 0)
assert (mw, mh) == (20, 20), (mw, mh)
FRAMES = [struct.unpack_from('<I', _f9, 4 + 4 * i)[0] for i in range(400)]
# Terrain categories: FDSHAP entry 7 (300 x 4 bytes, byte1 = category).
_s7 = dat_entry(FD2 + '/FDSHAP.DAT', 7)
assert len(_s7) == 1200, len(_s7)


def cat(x, y):
    frame = FRAMES[y * W + x]
    return _s7[(frame & 0x3FF) * 4 + 1]


CATS = [[cat(x, y) for x in range(W)] for y in range(H)]

# moveRec table: FD2.EXE file 0x7a65a, 20 bytes/record.
MOVEREC = {i: list(EXE[0x7a65a + i * 20: 0x7a65a + (i + 1) * 20])
           for i in range(20)}
assert MOVEREC[0] == [1] * 20, MOVEREC[0]
assert MOVEREC[5] == MOVEREC[6] == MOVEREC[7] == \
    [1, 20, 1, 2, 2, 20] + [1] * 14

# Weapon/item record table: file 0x792c1, 23 bytes/record (4e8bc).
def wrec(i):
    return EXE[0x792c1 + i * 23: 0x792c1 + (i + 1) * 23]


# Spell records: file 0x79014 + 0x19fd = 0x7aa11, 7 bytes/record (4e866).
def srec(i):
    r = EXE[0x7aa11 + i * 7: 0x7aa11 + (i + 1) * 7]
    return {'power': struct.unpack_from('<H', r, 0)[0], 'hit': r[2],
            'budget': r[3], 'range': r[4], 'mp': r[5], 'faction': r[6]}


assert srec(0) == {'power': 50, 'hit': 90, 'budget': 5, 'range': 0,
                   'mp': 2, 'faction': 0}
assert srec(13) == {'power': 70, 'hit': 0, 'budget': 4, 'range': 0,
                    'mp': 3, 'faction': 1}

# Chapter-3 save: global 3af9 (physical vs magic attack path) == 0.
SAV = decrypt_save(FD2 + '/FD2.SAV')
assert SAV[0xa07] == 0, SAV[0xa07]
# Enemy item records byte 0xd == 0 (1567e gate) for every carried item id.
for _iid in (1, 0x84, 0x85, 0x35, 0xa5):
    assert wrec(_iid)[0x0d] == 0, (_iid, wrec(_iid)[0x0d])

# Terrain AP/DP % tables (obj2 0x1a12 / 0x1a2a; port kTerrainAttPct/DefPct).
ATT_PCT = [5, 0, -5, -5, -5, 0]
DEF_PCT = [0, 0, 10, 10, -5, 0]
CRIT_TABLE = [5, 3, 3, 5, 3, 3, 0, 18, 5, 3, 3, 12,
              3, 3, 3, 5, 3, 3, 3, 3, 3, 3, 3, 3]

# Spell damage factor table (obj2:0x1f96 = file 0x76faa, 28 i32; 1c75e
# copies it to the stack and indexes by the TARGET's moveRec, off by one:
# factor = table[moveRec-1]. L moveRec 3 -> table[2] = 10.
SPELL_FACTOR = list(struct.unpack_from('<28i', EXE, 0x76faa))
assert SPELL_FACTOR == [10, 10, 10, 10, 7, 7, 10, 10, 10, 10, 9, 10,
                        5, 5, 8, 10, 6, 8, 10, 9, 5, 5, 10, 8, 8, 4,
                        10, 7], SPELL_FACTOR


def spell_nominal(power, target_mvrec):
    """1c75e nominal damage: (power * factor[moveRec]) / 10."""
    return (power * SPELL_FACTOR[target_mvrec - 1]) // 10


def spell_actual(rng, nominal):
    """1c81f applied damage: (D*9)/10 + ((rng%100) * D)/1000.
    Spell 0 on L (nominal 50): 45 + (rng%100)/20 = 45..49."""
    return (nominal * 9) // 10 + (rng.pct() * nominal) // 1000

# Verified turn-3 distribution (IMPLEMENT-2026-12-03 §3), 16 in-view enemies.
# (x, y, class, identity-if-verified-or-None)
TARGET16 = [
    (8, 5, 96, None), (9, 5, 96, None),
    (7, 6, 96, None), (8, 6, 96, None), (13, 6, 96, None),
    (7, 7, 90, None), (8, 7, 90, 23), (9, 7, 96, 18),
    (7, 8, 96, None), (8, 8, 96, 15), (9, 8, 96, None), (10, 8, 97, None),
    (7, 9, 96, None), (8, 9, 96, 11), (12, 9, 93, None),
    (12, 10, 96, None),
]

# ---------------------------------------------------------------- rng -----
class Rng:
    def __init__(self, seed=1):
        self.state = seed & 0xFFFF

    def next(self):
        v = (self.state - 0x6fec) & 0xFFFF
        v = ((v << 3) | (v >> 13)) & 0xFFFF
        self.state = v
        return v

    def pct(self):
        return self.next() % 100

    def below(self, n):
        return self.next() % n if n else 0


# -------------------------------------------------------------- units ----
class Unit:
    __slots__ = ('idx', 'x', 'y', 'fac', 'cls', 'ai', 'hp', 'maxhp', 'mp',
                 'ap', 'dp', 'hit', 'ev', 'mv', 'mvrec', 'b1f', 'b25',
                 'b26', 'b27', 'weapon', 'wmin', 'wmax', 'spells',
                 'acted', 'dead', 'b5')

    def __init__(self, idx, rec):
        self.idx = idx
        self.x, self.y = rec[0], rec[1]
        self.fac = rec[6]
        self.cls = rec[8]
        self.ai = rec[0x34]
        self.hp = struct.unpack_from('<H', rec, 0x40)[0]
        self.maxhp = struct.unpack_from('<H', rec, 0x42)[0]
        self.mp = struct.unpack_from('<H', rec, 0x44)[0]
        self.ap = struct.unpack_from('<H', rec, 0x48)[0]
        self.dp = struct.unpack_from('<H', rec, 0x4a)[0]
        self.hit = struct.unpack_from('<H', rec, 0x4c)[0]
        self.ev = struct.unpack_from('<H', rec, 0x4e)[0]
        self.mv = rec[0x3b]
        self.mvrec = rec[0x20]
        self.b1f = rec[0x1f]
        self.b25, self.b26, self.b27 = rec[0x25], rec[0x26], rec[0x27]
        self.b5 = rec[5]
        # Equipped weapon: 1b83d(0) = first slot with flag & 0x40, id < 0x80.
        self.weapon = -1
        for s in range(8):
            fl, iid = rec[0x0a + 2 * s], rec[0x0b + 2 * s]
            if (fl & 0x40) and iid < 0x80:
                self.weapon = iid
                break
        if self.weapon >= 0:
            r = wrec(self.weapon)
            self.wmin, self.wmax = r[0xb], r[0xc]
        else:
            self.wmin, self.wmax = 0, 0
        # Spells: 1c269 — byte order 0..4, bit order 0..7, id = byte*8+bit.
        self.spells = []
        for b in range(5):
            for bit in range(8):
                if (rec[0x1a + b] >> bit) & 1:
                    self.spells.append(b * 8 + bit)
        self.acted = False
        self.dead = False

    def alive(self):
        return not self.dead and (self.b5 & 1) == 0 and self.hp > 0

    def __repr__(self):
        return 'u%d(%d,%d,f%d,c%d,hp%d)' % (self.idx, self.x, self.y,
                                            self.fac, self.cls, self.hp)


def load_units():
    base = 0x12a3
    return [Unit(i, SAV[base + i * 0x50: base + (i + 1) * 0x50])
            for i in range(24)]


def f1f183(u):
    """FUN_0001f183: 1 iff cls != 0x1c and (mvrec == 0x13 or b1f in (4,5)).
    Returns 0 for all 24 live units (verified from the save bytes)."""
    if u.cls == 0x1c:
        return 0
    if u.mvrec == 0x13 or u.b1f in (4, 5):
        return 1
    return 0

# ------------------------------------------------------------- buffer ----
class Buf:
    """Range/path buffer (buf51): per tile remaining (signed byte, -1 = unvisited),
    flags (0x40 occupied by opposing unit, 0x80 adjacent to one), and the
    direction-change count stored in byte+1 high bits (mode-1 DFS only)."""

    def __init__(self):
        self.rem = [[-1] * W for _ in range(H)]
        self.flg = [[0] * W for _ in range(H)]
        self.dirc = [[0] * W for _ in range(H)]

    def reset(self):
        """FUN_0004df4c: remaining := -1, flags &= 0x1f, byte+1 &= 0x03."""
        for y in range(H):
            for x in range(W):
                self.rem[y][x] = -1
                self.flg[y][x] = 0
                self.dirc[y][x] = 0

    def assert_clean(self):
        for y in range(H):
            for x in range(W):
                assert self.rem[y][x] == -1 and self.flg[y][x] == 0, \
                    ('dirty buffer at', x, y)

    def mark_opposing(self, units, param):
        """FUN_000145cd: alive opposing units' tiles 0x40, neighbours 0x80.
        param == 0 -> units with fac != 0; param != 0 -> fac == 0."""
        for u in units:
            if not u.alive():
                continue
            if (param == 0 and u.fac != 0) or (param != 0 and u.fac == 0):
                self._mark14625(u.x, u.y)

    def _mark14625(self, x, y):
        if x != 0:
            self.flg[y][x - 1] |= 0x80
        if y != 0:
            self.flg[y - 1][x] |= 0x80
        if x < W - 1:
            self.flg[y][x + 1] |= 0x80
        if y < H - 1:
            self.flg[y + 1][x] |= 0x80
        self.flg[y][x] |= 0x40

    def exclude_same(self, units, mover, param):
        """FUN_000146d1: remaining := -1 at other alive same-side units' tiles.
        param == 0 -> fac == 0; param != 0 -> fac != 0."""
        for u in units:
            if u.idx == mover.idx or not u.alive():
                continue
            if (param == 0 and u.fac == 0) or (param != 0 and u.fac != 0):
                self.rem[u.y][u.x] = -1


DIRS4 = [(1, 0, 3), (-1, 0, 1), (0, 1, 0), (0, -1, 2)]  # E,W,S,N + codes


def flood(buf, mvrec_idx, sx, sy, budget):
    """FUN_0004e390/4e42c/4e4be: max-remaining flood. Order-independent
    fixpoint: new remaining must be strictly greater (signed) than stored;
    0x40 tiles blocked; 0x80 tiles get remaining 0 (enterable, not passable)."""
    mr = MOVEREC[mvrec_idx]
    buf.rem[sy][sx] = budget
    work = [(sx, sy)]
    while work:
        x, y = work.pop()
        r = buf.rem[y][x]
        if r < 0:
            continue
        for dx, dy, _ in DIRS4:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < W and 0 <= ny < H):
                continue
            if buf.flg[ny][nx] & 0x40:
                continue
            cost = mr[CATS[ny][nx]]
            if r < cost:
                continue
            new = r - cost
            if buf.flg[ny][nx] & 0x80:
                new = 0
            if new > buf.rem[ny][nx]:
                buf.rem[ny][nx] = new
                work.append((nx, ny))


def enum_tiles(buf):
    """FUN_00014b16: row-major (y outer, x inner) tiles with remaining != -1."""
    out = []
    for y in range(H):
        for x in range(W):
            if buf.rem[y][x] != -1:
                out.append((x, y))
    return out


class Dfs:
    """FUN_0004e4f6/4e5cc/4e680/4e703/4e751 — literal recursive DFS.

    Stack entries are (x, y, dir, rem); dir is the direction code of the step
    taken FROM that tile (3=E, 1=W, 0=S, 2=N). Direction try order E,W,S,N.
    buf.rem / buf.dirc are mutated exactly as 4e680 does. Results:
      best_len: shortest path length found (0xFF = none; 0 if start==target),
      path: direction bytes of the best path (last one wins on equal depth),
      last40: last 0x40 tile recorded in DFS order (mode 2 only)."""

    def __init__(self, buf, mvrec_idx, sx, sy, budget, tx, ty, mode):
        self.buf = buf
        self.mr = MOVEREC[mvrec_idx]
        self.sx, self.sy = sx, sy
        self.budget = budget
        self.tx, self.ty = tx, ty
        self.mode = mode
        self.best_len = 0xFF
        self.path = []
        self.last40 = None
        self.stack = []  # list of [x, y, dir, rem]

    def _dircount(self):
        """FUN_0004e71f: count of direction changes along the stack,
        first entry compared against 0xFF. Returns count << 2."""
        prev = 0xFF
        n = 0
        for e in self.stack:
            if e[2] != prev:
                n += 1
            prev = e[2]
        return n << 2

    def _step_ok(self, nx, ny, cur_rem):
        """FUN_0004e680. Returns (accept, new_rem). Mutates buf.rem/dirc,
        records last40 (mode 2) and path (mode 0/1 via 4e751)."""
        buf = self.buf
        cost = self.mr[CATS[ny][nx]]
        if cur_rem < cost:
            return False, cur_rem
        new = cur_rem - cost
        stored = buf.rem[ny][nx]
        if new < stored:
            return False, cur_rem
        if new == stored:
            if self.mode != 1:
                return False, cur_rem
            cnt = self._dircount()
            if cnt <= buf.dirc[ny][nx]:
                return False, cur_rem
            buf.dirc[ny][nx] = cnt
        else:
            buf.dirc[ny][nx] = self._dircount()
        if self.mode == 2:
            buf.rem[ny][nx] = new
            if buf.flg[ny][nx] & 0x40:
                self.last40 = (nx, ny)
                self.best_len = 1
            return True, new
        if buf.flg[ny][nx] & 0x40:
            return False, cur_rem
        if buf.flg[ny][nx] & 0x80:
            new = 0
        buf.rem[ny][nx] = new
        # 4e751: target reached with depth <= best and depth != 0.
        depth = len(self.stack)
        if (nx, ny) == (self.tx, self.ty) and depth <= self.best_len \
                and depth != 0:
            self.best_len = depth
            self.path = [e[2] for e in self.stack]
        return True, new

    def _recurse(self):
        x, y, _d, rem = self.stack[-1]
        for dx, dy, code in DIRS4:
            nx, ny = x + dx, y + dy
            if not (0 <= nx < W and 0 <= ny < H):
                continue
            self.stack[-1][2] = code
            ok, new_rem = self._step_ok(nx, ny, rem)
            if not ok:
                continue
            self.stack.append([nx, ny, 3, new_rem])
            self._recurse()
            self.stack.pop()

    def run(self):
        if (self.sx, self.sy) == (self.tx, self.ty):
            # 4e751 comma quirk: DAT_78 = 0 even though depth == 0 blocks
            # the path copy, so 4e4f6 returns 0.
            return 0
        self.buf.rem[self.sy][self.sx] = self.budget
        self.stack = [[self.sx, self.sy, 3, self.budget]]
        self._recurse()
        return self.best_len


def dfs_path(buf, mvrec_idx, sx, sy, budget, tx, ty, mode):
    """FUN_0004e4f6 wrapper. Returns (best_len, path, last40)."""
    d = Dfs(buf, mvrec_idx, sx, sy, budget, tx, ty, mode)
    return d.run(), d.path, d.last40


def count_targets(buf, units, x, y, rng, minR, fac_flag):
    """FUN_00014818 (rng < 0x10 only; the >= 0x10 cross branch is used
    solely by items, which are gated off for ch3 enemies). Caller must
    have reset the buffer. Returns the list of matching unit indices,
    in array order."""
    assert rng < 0x10, rng
    buf.assert_clean()
    flood(buf, 0, x, y, rng)
    if minR != 0:
        for yy in range(H):
            for xx in range(W):
                if abs(xx - x) + abs(yy - y) < minR:
                    buf.rem[yy][xx] = -1
    out = []
    for u in units:
        if not u.alive():
            continue
        if buf.rem[u.y][u.x] == -1:
            continue
        if fac_flag == 0 and u.fac == 0:
            out.append(u.idx)
        elif fac_flag == 1 and u.fac != 0:
            out.append(u.idx)
        elif fac_flag == 2 and u.fac == 1:
            out.append(u.idx)
        elif fac_flag == 3 and u.fac == 2:
            out.append(u.idx)
    return out

# ------------------------------------------------------------ scoring ----
class Sim:
    def __init__(self, units, rng, spell_dmg=None, log=None):
        self.units = units
        self.rng = rng
        self.spell_dmg = spell_dmg
        self.log = log if log is not None else []
        self.buf = Buf()
        # 14237 globals
        self.c43 = self.c47 = self.c4b = 0
        self.c4f = 0
        self.bestdmg = 0
        # 1598a globals
        self.c23 = 0
        self.c27 = self.c2b = self.c2f = 0
        self.c23pow = 0
        # 1567e globals
        self.c33 = 0
        self.c37 = self.c3b = self.c3f = 0
        self.trace = []  # (unit, action, detail) per enemy action

    def trace_add(self, u, action, detail=''):
        self.trace.append((u.idx, action, detail))

    # ---- 1debe ----
    def debe(self, tgt, x, y):
        """FUN_0001debe: 1 iff target byte0x26 == 0, Manhattan distance == 1,
        target has a weapon with minR <= 1; else -1."""
        if tgt.b26 != 0:
            return -1
        if abs(x - tgt.x) + abs(y - tgt.y) != 1:
            return -1
        if tgt.weapon < 0:
            return -1
        if tgt.wmin > 1:
            return -1
        return 1

    # ---- 14237 ----
    def eval_physical(self, u, param2=0):
        self.c43 = self.c47 = self.c4b = 0
        self.c4f = 0
        self.bestdmg = 0
        if u.weapon < 0:
            return
        minR, maxR = u.wmin, u.wmax
        mvrec = 0x13 if f1f183(u) else u.mvrec
        if u.cls == 0x1c:
            mvrec = 1
        flag = 1 if param2 == 0 else param2
        self.buf.reset()
        self.buf.mark_opposing(self.units, param2)
        flood(self.buf, mvrec, u.x, u.y, u.mv)
        self.buf.exclude_same(self.units, u, param2)
        tiles = enum_tiles(self.buf)
        self.buf.reset()
        for (tx, ty) in tiles:
            lst = count_targets(self.buf, self.units, tx, ty, maxR, minR,
                                flag)
            self.buf.reset()
            for ti in lst:
                t = self.units[ti]
                d = u.ap - t.dp
                cls = 0 if d < 3 else 8
                if t.hp < d:
                    d = d * 2
                    cls = 0x12
                if self.debe(t, tx, ty) == 1:
                    d = d + (u.dp - t.ap)
                if t.cls == 0:
                    d = (d * 3) // 2
                if self.c4f < cls or (cls == self.c4f and
                                      self.bestdmg < d):
                    self.c43, self.c47 = tx, ty
                    self.c4b = ti
                    self.c4f = cls
                    self.bestdmg = d

    # ---- 15b77 ----
    def spell_score(self, sid, targets):
        rec = srec(sid)
        total = 0
        if sid < 0xd:
            for ti in targets:
                t = self.units[ti]
                if sid < 10 or f1f183(t) == 0:
                    s = 0x18 if t.hp < rec['power'] else 8
                    if t.cls == 0:
                        # Hero as spell target: score = ROUND(37af4()) — RNG.
                        # Never happens in turns 1-2 (hero out of range).
                        s = int(round(self.rng.next() / 65535.0 * 24))
                    total += s
        elif sid < 0x11:
            for ti in targets:
                t = self.units[ti]
                if t.hp < t.maxhp // 3:
                    s = 8
                elif t.hp < t.maxhp // 2:
                    s = 3
                else:
                    s = 0
                if t.ai & 1:
                    s = s << 1
                total += s
        elif sid == 0x14:
            for ti in targets:
                if self.units[ti].b25 != 0:
                    total += 6
        elif sid == 0x15:
            for ti in targets:
                if self.units[ti].b26 != 0:
                    total += 6
        return total

    # ---- 1598a ----
    def eval_spells(self, u, param2=0):
        self.c23 = 0
        self.c27 = self.c2b = self.c2f = 0
        self.c23pow = 0
        if not u.spells or u.b27 != 0:
            return
        for sid in u.spells:
            rec = srec(sid)
            if rec['mp'] > u.mp:
                continue
            self.buf.reset()
            flood(self.buf, 0, u.x, u.y, rec['budget'])
            tiles = enum_tiles(self.buf)
            self.buf.reset()
            for (tx, ty) in tiles:
                if param2 == 0:
                    fac = 1 if rec['faction'] == 0 else 0
                else:
                    fac = rec['faction']
                lst = count_targets(self.buf, self.units, tx, ty,
                                    rec['range'], 0, fac)
                self.buf.reset()
                if lst:
                    sc = self.spell_score(sid, lst)
                    if self.c23 < sc or (sc == self.c23 and
                                         self.c23pow < rec['power']):
                        self.c27, self.c2b = tx, ty
                        self.c2f = sid
                        self.c23pow = rec['power']
                        self.c23 = sc

    # ---- 1567e ----
    def eval_items(self, u, param2=0):
        # Gated by item record byte 0xd != 0; all ch3 enemy records are 0.
        self.c33 = 0
        self.c37 = self.c3b = self.c3f = 0

    # ---- 14ef0 ----
    def act_in_place(self, u, param2=0):
        self.eval_physical(u, param2)
        self.eval_spells(u, param2)
        self.eval_items(u, param2)
        c4f, c23, c33 = self.c4f, self.c23, self.c33
        if c4f < 6 and c23 < 6 and c33 < 6:
            return 0
        ai40 = u.ai & 0x40
        if c4f <= c23 or c4f <= c33:
            if c4f == c23 and c33 < c4f:
                rec = srec(self.c2f)
                if self.c2f < 0xb:
                    tgt_dp = self.units[self.c4b].dp
                    if (u.ap - tgt_dp) <= rec['power']:
                        self.exec_cast(u, param2)
                        return 1
                elif ai40 == 0:
                    self.exec_cast(u, param2)
                    return 1
            else:
                if c4f != c33 or c4f <= c23:
                    if c23 <= c4f or c23 < c33:
                        if c33 <= c4f:
                            return 1  # act, no visible action
                        if c23 < c33:
                            return 1  # item (never: c33 == 0)
                        return 1
                    self.exec_cast(u, param2)
                    return 1
                if ai40 == 0:
                    return 1  # item (never: c33 == 0)
        self.exec_attack(u, param2)
        return 1

    # ---- 1548e ----
    def exec_attack(self, u, param2=0):
        tx, ty, tgt = self.c43, self.c47, self.c4b
        self.move_to(u, tx, ty, param2)
        self.trace_add(u, 'attack', 'to (%d,%d) tgt u%d' % (tx, ty, tgt))
        self.resolve_combat(u.idx, tgt)

    # ---- 15311 ----
    def exec_cast(self, u, param2=0):
        sid = self.c2f
        rec = srec(sid)
        if self.c23 < 6:
            return 0
        if param2 == 0:
            fac = 1 if rec['faction'] == 0 else 0
        else:
            fac = rec['faction']
        self.buf.reset()
        lst = count_targets(self.buf, self.units, self.c27, self.c2b,
                            rec['range'], 0, fac)
        self.buf.reset()
        self.trace_add(u, 'cast', 'spell %d from (%d,%d) targets %s' %
                       (sid, self.c27, self.c2b, lst))
        if sid < 10:
            # 2ff01 -> 1c75e -> 1c81f (real formula, 2026-12-03):
            # hit iff rng%100 < hit%; nominal D0 = (power*factor[mvrec])/10;
            # applied = (D0*9)/10 + ((rng%100)*D0)/1000 (second RNG draw).
            # spell_dmg != None overrides with a flat value (sensitivity).
            for ti in lst:
                t = self.units[ti]
                if self.rng.pct() < rec['hit']:
                    if self.spell_dmg is not None:
                        dmg = self.spell_dmg
                    else:
                        d0 = spell_nominal(rec['power'], t.mvrec)
                        dmg = spell_actual(self.rng, d0)
                    t.hp = max(0, t.hp - dmg)
                    if t.hp == 0:
                        t.dead = True
                        t.b5 |= 1
            u.mp -= rec['mp']
        return 1

    # ---- 14b78 ----
    def move_to(self, u, tx, ty, param4=0):
        mvrec = 0x13 if f1f183(u) else u.mvrec
        if u.cls == 0x1c:
            mvrec = 1
        self.buf.reset()
        self.buf.mark_opposing(self.units, param4)
        ln, path, _ = dfs_path(self.buf, mvrec, u.x, u.y, u.mv,
                               tx, ty, 0)
        if ln == 0xFF:
            # Stage B: DFS mode 1, budget 28; farthest MV-reachable tile
            # along that path becomes the new target.
            self.buf.reset()
            ln2, path2, _ = dfs_path(self.buf, mvrec, u.x, u.y, 0x1c,
                                     tx, ty, 1)
            if ln2 != 0xFF:
                self.buf.reset()
                self.buf.mark_opposing(self.units, param4)
                flood(self.buf, mvrec, u.x, u.y, u.mv)
                nx, ny = tx, ty
                cx, cy = u.x, u.y
                for d in path2:
                    if d == 0:
                        cy += 1
                    elif d == 1:
                        cx -= 1
                    elif d == 2:
                        cy -= 1
                    else:
                        cx += 1
                    if self.buf.rem[cy][cx] != -1:
                        nx, ny = cx, cy
                tx, ty = nx, ny
        # Stage C: flood MV, exclude same-side, pick the reachable tile
        # minimising Manhattan distance to the target, tie-break
        # minimise ||dx|-|dy||, first in row-major order wins.
        self.buf.reset()
        self.buf.mark_opposing(self.units, param4)
        flood(self.buf, mvrec, u.x, u.y, u.mv)
        self.buf.exclude_same(self.units, u, param4)
        tiles = enum_tiles(self.buf)
        best = (tx, ty)
        best_m = 0xFF
        best_t = 0xFF
        for (cx, cy) in tiles:
            m = abs(cx - tx) + abs(cy - ty)
            t = abs(abs(cx - tx) - abs(cy - ty))
            if m < best_m or (m == best_m and t < best_t):
                best_m, best_t = m, t
                best = (cx, cy)
        self.buf.reset()
        self.buf.mark_opposing(self.units, param4)
        ln3, path3, _ = dfs_path(self.buf, mvrec, u.x, u.y, u.mv,
                                 best[0], best[1], 0)
        self.buf.reset()
        if ln3 != 0 and ln3 != 0xFF:
            # 13488 walks the path; the unit ends at the chosen tile.
            u.x, u.y = best
        elif ln3 == 0xFF:
            self.log.append('WARN 14b78: DFS to chosen tile %s failed '
                            'for u%d' % (best, u.idx))
        return True  # 14b78 return value is the free() leftover EAX;
        # empirically nonzero; unobservable in turns 1-2.

    # ---- 14121 ----
    def move_nearest_dfs(self, u, param2=0):
        mvrec = 0x13 if f1f183(u) else u.mvrec
        if u.cls == 0x1c:
            mvrec = 1
        self.buf.reset()
        self.buf.mark_opposing(self.units, param2)
        ln, _path, last40 = dfs_path(self.buf, mvrec, u.x, u.y, 0x1c,
                                     0, 0, 2)
        self.buf.reset()
        if ln == 0xFF:
            return False
        fx, fy = last40
        if (fx, fy) == (u.x, u.y):
            return False
        return self.move_to(u, fx, fy, param2)

    # ---- 13e9c ----
    def move_nearest_manhattan(self, u, param2=0):
        best = None
        best_d = 0xFFFF
        for t in self.units:
            if (param2 == 0 and t.fac != 0) or \
               (param2 != 0 and t.fac == 0):
                d = abs(u.x - t.x) + abs(u.y - t.y)
                if d < best_d:
                    best_d = d
                    best = (t.x, t.y)
        if best is None:
            return False
        if best == (u.x, u.y):
            return False
        return self.move_to(u, best[0], best[1], param2)

    # ---- 13fd4 ----
    def regen(self, u):
        if u.hp < u.maxhp and u.b25 == 0 and u.b26 == 0:
            u.hp = min(u.maxhp, u.hp + u.maxhp // 5)
            return 1
        return 0

    # ---- 13a9f (mode 0 only; all ch3 enemies are mode 0) ----
    def ai_dispatch(self, u, param2=0):
        if (u.b5 & 5) != 0:
            return
        mode = u.ai & 0xF
        assert mode == 0, ('non-mode-0 enemy in ch3 turns 1-2', u, mode)
        if self.act_in_place(u, param2):
            pass
        elif self.move_nearest_dfs(u, param2):
            pass
        elif self.move_nearest_manhattan(u, param2):
            pass
        else:
            self.regen(u)
        # Tail: 13a44, 13512 (mark acted: byte5 |= 0x80), 134e4, 11cac.
        u.acted = True
        u.b5 |= 0x80

    # ---- 1d8ba ----
    def enemy_phase(self):
        # Pass 1: evaluate spells/items; act now if 3c23 > 5 or 3c33 > 5.
        for u in self.units:
            if u.fac == 0 and (u.b5 & 0x81) == 0 and u.b26 == 0:
                self.eval_spells(u, 0)
                self.eval_items(u, 0)
                if self.c23 > 5 or self.c33 > 5:
                    self.ai_dispatch(u, 0)
        # Pass 2: every remaining enemy acts.
        for u in self.units:
            if u.fac == 0 and (u.b5 & 0x81) == 0 and u.b26 == 0:
                self.ai_dispatch(u, 0)
        # Clear acted flags for the next turn (13512 marks are per-turn;
        # the original clears them in 1a30b/13565 handling — here we reset
        # the bit so the next enemy phase can act again).
        for u in self.units:
            u.acted = False
            u.b5 &= ~0x80

    # ---- combat (2f7b6 / 2e2b0 via the port's calcDamage/resolveCombat) ----
    def calc_damage(self, att, tgt):
        att_cat = CATS[att.y][att.x]
        def_cat = CATS[tgt.y][tgt.x]
        ap = att.ap + att.ap * ATT_PCT[att_cat] // 100
        dp = tgt.dp + tgt.dp * DEF_PCT[def_cat] // 100
        crit_chance = 0
        if 1 <= att.mvrec <= 24:
            crit_chance = CRIT_TABLE[att.mvrec - 1]
        if self.rng.pct() >= (att.hit - tgt.ev):
            return {'hit': False, 'damage': 0}
        crit = False
        if self.rng.pct() < crit_chance:
            crit = True
            dp //= 2
        dmg = (ap - dp) * 9 // 10
        if dmg < 0:
            dmg = 0
        spread = dmg // 9
        if spread != 0:
            dmg += self.rng.below(spread)
        return {'hit': True, 'crit': crit, 'damage': dmg}

    def resolve_combat(self, att_idx, tgt_idx):
        att, tgt = self.units[att_idx], self.units[tgt_idx]
        d = self.calc_damage(att, tgt)
        if d['hit']:
            tgt.hp = max(0, tgt.hp - d['damage'])
            if tgt.hp == 0:
                tgt.dead = True
                tgt.b5 |= 1
        if d['hit'] and not tgt.dead and self.rng.pct() < 3:
            d2 = self.calc_damage(att, tgt)
            if d2['hit']:
                tgt.hp = max(0, tgt.hp - d2['damage'])
                if tgt.hp == 0:
                    tgt.dead = True
                    tgt.b5 |= 1
        if not tgt.dead:
            dist = abs(att.x - tgt.x) + abs(att.y - tgt.y)
            if dist == 1 and tgt.weapon >= 0 and tgt.wmin == 1:
                c = self.calc_damage(tgt, att)
                if c['hit']:
                    att.hp = max(0, att.hp - c['damage'])
                    if att.hp == 0:
                        att.dead = True
                        att.b5 |= 1

# ------------------------------------------------------------- driver ----
# Friendly moves (X3/X4 inputs): T1 L (9,17)->(8,12); T2 L (8,12)->(8,10).
FRIENDLY_MOVES = {1: [(2, 8, 12)], 2: [(2, 8, 10)]}


def score_positions(units):
    """Score the 24 units against the verified turn-3 distribution.
    Returns (tiles_matched_16, verified_identities_matched_4, detail)."""
    pos = {}
    for u in units:
        if u.fac == 0 and u.alive():
            pos.setdefault((u.x, u.y), []).append(u.idx)
    # Tiles: multiset of (x, y, class) over the 16 in-view targets.
    got = sorted((u.x, u.y, u.cls) for u in units
                 if u.fac == 0 and u.alive())
    want = sorted((x, y, c) for (x, y, c, _i) in TARGET16)
    tiles = len(set(got) & set(want))
    ids = 0
    id_detail = []
    for (x, y, c, ident) in TARGET16:
        if ident is None:
            continue
        u = units[ident]
        ok = (u.x, u.y) == (x, y) and u.alive()
        ids += 1 if ok else 0
        id_detail.append((ident, (u.x, u.y), (x, y), ok))
    return tiles, ids, id_detail


def run(seed=1, policy='full', spell_dmg=None, verbose=False):
    """Run enemy turns 1-2. policy: 'full' (transliteration), 'greedy'
    (port's advanceEnemies: Manhattan-nearest, cap MV, moveRec idx 0,
    no attacks), 'dfs14121' (14121 only, no 14ef0), 'manhattan13e9c'
    (13e9c only), 'random' (uniform random reachable tile)."""
    rng = Rng(seed)
    units = load_units()
    sim = Sim(units, rng, spell_dmg=spell_dmg)
    for turn in (1, 2):
        # Player turn: the scripted friendly moves (L only).
        for (idx, x, y) in FRIENDLY_MOVES[turn]:
            units[idx].x, units[idx].y = x, y
        # 1a30b step 1: friendly regen (all at full HP in T1/T2 -> no-op).
        for u in units:
            if u.fac == 2 and u.hp < u.maxhp and u.b25 == 0 and u.b26 == 0:
                u.hp = min(u.maxhp, u.hp + u.maxhp // 5)
        # Enemy phase.
        if policy == 'full':
            sim.enemy_phase()
        else:
            run_policy(sim, policy, rng)
        if verbose:
            print('--- after enemy turn %d (policy %s, seed %d) ---' %
                  (turn, policy, seed))
            for u in units:
                if u.fac == 0:
                    print('  u%-2d (%2d,%2d) cls %d hp %d%s' %
                          (u.idx, u.x, u.y, u.cls, u.hp,
                           ' DEAD' if u.dead else ''))
    tiles, ids, id_detail = score_positions(units)
    return {'seed': seed, 'policy': policy, 'tiles': tiles, 'ids': ids,
            'id_detail': id_detail, 'units': units, 'trace': sim.trace}


def run_policy(sim, policy, rng):
    """Variant movement policies (replacing 13a9f mode 0), for the
    candidate-mechanism score table."""
    units = sim.units
    for u in units:
        if u.fac != 0 or (u.b5 & 0x81) != 0 or u.b26 != 0:
            continue
        if policy == 'greedy':
            # Port's advanceEnemies: Manhattan-nearest friendly, flood with
            # moveRec idx 0, cap MV, pick reachable tile minimising
            # Manhattan distance (no ||dx|-|dy|| tie-break), no attacks.
            best = None
            best_d = 0xFFFF
            for t in units:
                if t.fac == 2 and t.alive():
                    d = abs(u.x - t.x) + abs(u.y - t.y)
                    if d < best_d:
                        best_d, best = d, (t.x, t.y)
            if best is None:
                continue
            sim.buf.reset()
            flood(sim.buf, 0, u.x, u.y, u.mv)
            sim.buf.exclude_same(units, u, 0)
            tiles = enum_tiles(sim.buf)
            sim.buf.reset()
            bx, by, bm = u.x, u.y, 0xFFFF
            for (cx, cy) in tiles:
                m = abs(cx - best[0]) + abs(cy - best[1])
                if m < bm:
                    bm, bx, by = m, cx, cy
            u.x, u.y = bx, by
        elif policy == 'dfs14121':
            sim.move_nearest_dfs(u, 0)
        elif policy == 'manhattan13e9c':
            sim.move_nearest_manhattan(u, 0)
        elif policy == 'random':
            sim.buf.reset()
            flood(sim.buf, u.mvrec, u.x, u.y, u.mv)
            sim.buf.exclude_same(units, u, 0)
            tiles = enum_tiles(sim.buf)
            sim.buf.reset()
            if tiles:
                u.x, u.y = tiles[rng.below(len(tiles))]
        else:
            raise ValueError(policy)
        u.acted = True
        u.b5 |= 0x80
    for u in units:
        u.acted = False
        u.b5 &= ~0x80


def main():
    print('== FD2 F7 enemy-AI fit simulator (2026-12-03) ==')
    print('target: 16 in-view enemies, turn-3 start; 4 verified identities '
          '(u11,u15,u18,u23)')
    print()
    # Full transliterated engine, seed sweep (combat RNG only affects
    # damage/deaths; positions should be seed-invariant if L survives).
    for seed in (1, 2, 3, 4, 5, 6, 7, 8):
        r = run(seed=seed, policy='full')
        l = r['units'][2]
        print('full   seed %-2d: tiles %2d/16  identities %d/4  L hp %d%s' %
              (seed, r['tiles'], r['ids'], l.hp,
               ' DEAD' if l.dead else ''))
    print()
    # Candidate mechanisms (seed 1; greedy/random use the same data).
    for policy in ('greedy', 'dfs14121', 'manhattan13e9c', 'random'):
        r = run(seed=1, policy=policy)
        print('%-14s seed 1 : tiles %2d/16  identities %d/4' %
              (policy, r['tiles'], r['ids']))
    print()
    # Detail: full engine, seed 1 — per-unit end positions vs target.
    r = run(seed=1, policy='full', verbose=False)
    want = {(x, y): c for (x, y, c, _i) in TARGET16}
    print('== full engine, seed 1: end positions ==')
    for u in r['units']:
        if u.fac != 0:
            continue
        mark = ''
        if (u.x, u.y) in want and want[(u.x, u.y)] == u.cls:
            mark = 'MATCH'
        print('  u%-2d (%2d,%2d) cls %d hp %3d  %s' %
              (u.idx, u.x, u.y, u.cls, u.hp, mark))
    print('  identities:', r['id_detail'])
    print()
    print('== action trace (full, seed 1) ==')
    for (idx, action, detail) in r['trace']:
        print('  u%-2d %-7s %s' % (idx, action, detail))
    # Spell-damage sensitivity (spell 0 damage 40/50/60, and no spell).
    print()
    for sd in (40, 50, 60, 0):
        r = run(seed=1, policy='full', spell_dmg=sd)
        print('full seed 1 spell_dmg=%-3d: tiles %2d/16 ids %d/4 L hp %d' %
              (sd, r['tiles'], r['ids'], r['units'][2].hp))


if __name__ == '__main__':
    main()
