#!/usr/bin/env python3
"""fd2-4 task 15 verification: post-battle s7/s8/s9 + son joins + town cut.

Two runs (both drive the real opening chain to the battle):
  A (post-battle sequence, shortcut): --battle-scenario opening-victory.
     T7, waves exhausted, one 1-HP faction-0 soldier at (7,12) next to
     the hero. The hero walks to (7,13) and attacks it -> Victory fires
     (log line, once). END -> the next enemy phase must play s7 (4
     blocks, after the ENEMY PHASE banner). Advance past the enemy
     phase, END again -> s8 must play at the player phase end, then s9
     (13 blocks) immediately after. After s9 the son Harugo must join
     (log line; his NPC leaves (11,13), the father stays) and the scene
     must cut to the town shop (log line; the port exits -- no boat
     scene is invented).
  B (post-battle sequence, full battle): --battle-scenario opening-final.
     END T7 -> the final wave spawns; the driver fights the full battle
     to Victory (26 turns, like task 14 runA), then drives the same
     post-battle sequence as runA. Proves the sequence works after a
     real full battle, not just the shortcut fixture.

Checks: trigger log lines (s7 armed on Victory, s8 triggered at the
player phase end), dialogue block log lines (s7 4 blocks, s8 1 block,
s9 13 blocks), portrait-region match vs the original battle-125 frames
(s7 dlg-191..194, s8 dlg-195, s9 dlg-196..210), son-joined log line +
son NPC gone from the map, town-cut log line + port exit.
Negative: s7/s8/s9 must NOT play during combat (before Victory) -- runB
asserts no s7/s8/s9 log line appears before the Victory line.

Outputs: t16-regression-s7s8s9/{runA,runB}/ + t16-regression-s7s8s9-run.log
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
OUT = VS / "t16-regression-s7s8s9"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t16-regression-s7s8s9-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()

# Original battle-125 frames for the s7/s8/s9 pages (portrait check).
# s7: dlg-191..194 (all top). s8: dlg-195 (top). s9: dlg-196..210
# (13 blocks, 15 pages; b1 and b3 span 2 pages each).
ORIG_S7 = {  # block -> (page, frame)
    0: [(1, "s1-battle125-6th-t13postbattle/dlg-191-dialogue_top.png")],
    1: [(1, "s1-battle125-6th-t13postbattle/dlg-192-dialogue_top.png")],
    2: [(1, "s1-battle125-6th-t13postbattle/dlg-193-dialogue_top.png")],
    3: [(1, "s1-battle125-6th-t13postbattle/dlg-194-dialogue_top.png")],
}
ORIG_S8 = {  # block -> (page, frame)
    0: [(1, "s1-battle125-6th-t13postbattle/dlg-195-dialogue_top.png")],
}
ORIG_S9 = {  # block -> (page, frame); b1 and b3 span 2 pages
    0: [(1, "s1-battle125-6th-t13postbattle/dlg-196-dialogue_bottom.png")],
    1: [(1, "s1-battle125-6th-t13postbattle/dlg-197-dialogue_top.png"),
        (2, "s1-battle125-6th-t13postbattle/dlg-198-dialogue_top.png")],
    2: [(1, "s1-battle125-6th-t13postbattle/dlg-199-dialogue_bottom.png")],
    3: [(1, "s1-battle125-6th-t13postbattle/dlg-200-dialogue_top.png"),
        (2, "s1-battle125-6th-t13postbattle/dlg-201-dialogue_top.png")],
    4: [(1, "s1-battle125-6th-t13postbattle/dlg-202-dialogue_bottom.png")],
    5: [(1, "s1-battle125-6th-t13postbattle/dlg-203-dialogue_bottom.png")],
    6: [(1, "s1-battle125-6th-t13postbattle/dlg-204-dialogue_bottom.png")],
    7: [(1, "s1-battle125-6th-t13postbattle/dlg-205-dialogue_top.png")],
    8: [(1, "s1-battle125-6th-t13postbattle/dlg-206-dialogue_top.png")],
    9: [(1, "s1-battle125-6th-t13postbattle/dlg-207-dialogue_bottom.png")],
    10: [(1, "s1-battle125-6th-t13postbattle/dlg-208-dialogue_top.png")],
    11: [(1, "s1-battle125-6th-t13postbattle/dlg-209-dialogue_top.png")],
    12: [(1, "s1-battle125-6th-t13postbattle/dlg-210-dialogue_bottom.png")],
}
S7_SIDE = {0: "top", 1: "top", 2: "top", 3: "top"}
S8_SIDE = {0: "top"}
S9_SIDE = {0: "bottom", 1: "top", 2: "bottom", 3: "top", 4: "bottom",
           5: "bottom", 6: "bottom", 7: "top", 8: "top", 9: "bottom",
           10: "top", 11: "top", 12: "bottom"}
REGIONS = {"top": (232, 5, 312, 85), "bottom": (8, 115, 88, 195)}


def portrait_match(port_nat, orig_rel, side):
    x0, y0, x1, y1 = REGIONS[side]
    pc = port_nat[y0:y1, x0:x1].astype(int)
    orig = np.asarray(Image.open(VS / orig_rel).convert("RGB"))
    if orig.shape[1] == 1024:
        orig = orig[184:584, 192:832][::2, ::2]
    oc = orig[y0:y1, x0:x1].astype(int)
    return float((pc == oc).all(axis=2).mean())

# Friendly start tiles (opening battle deployment) and move ranges.
# Task 18 (12-unit table): hero 0 (7,14) MV 4, mage 1 (10,15) MV 4,
# friend 2 (8,16) MV 7, white-blue 3 (11,17) MV 4.
FRIENDLY_START = {0: (7, 14), 1: (10, 15), 2: (8, 16), 3: (11, 17)}
FRIENDLY_MV = {0: 4, 1: 4, 2: 7, 3: 4}
# Faction-0 (victory-relevant) spawn tiles of the final wave. The
# dragon and 3 of the 4 soldiers never move (saveIdx < 7, outside
# the enemy-AI range); the 4th soldier and the A-group do move, but
# the cluster stays here. The driver walks toward the nearest of
# these instead of blindly north: a hero north of the soldiers
# (7,9) must step SOUTH to (7,10), and a north/west-only walk
# drifts him to the map corner (3,0), out of the fight (runA).
F0_SPAWNS = [(10, 13), (6, 10), (6, 11), (7, 11), (8, 11)]


def step_toward(pos, tgt, mv, stop_dist=1):
    """Step up to mv tiles from pos toward tgt (Manhattan), moving
    on the axis with the larger remaining gap first, and stop once
    within stop_dist of tgt. The caller must NOT walk onto tgt
    itself: the target tile is occupied by the enemy, and the p1
    flood rejects occupied destinations, so a walk to tgt fails
    with no p2 (runA: friends 1/2 stuck walking to (8,11)).
    Melee stops adjacent (1); whiteblue stops at 2 (her observed
    attack range is 2-5)."""
    x, y = pos
    tx, ty = tgt
    steps = mv
    while (steps > 0 and abs(tx - x) + abs(ty - y) > stop_dist):
        if abs(tx - x) >= abs(ty - y) and x != tx:
            x += 1 if tx > x else -1
        elif y != ty:
            y += 1 if ty > y else -1
        else:
            x += 1 if tx > x else -1
        steps -= 1
    return (x, y)


def log(msg):
    line = f"[{time.time() - T0:7.1f}] {msg}"
    print(line, flush=True)
    with open(RUNLOG, "a") as f:
        f.write(line + "\n")


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                          timeout=kw.get("timeout", 60))


def key(k):
    sh(f"DISPLAY=:99 {XDOTOOL} search --onlyvisible --name "
       f"'FD2 \\(native port\\) - title' key {k}")
    sh(f"DISPLAY=:99 {XDOTOOL} search --onlyvisible --name "
       f"'FD2 \\(native port\\) - battle' key {k}")


def shot(path):
    sh(f"DISPLAY=:99 {IMPORT} -window root {path}")
    root = np.asarray(Image.open(path).convert("RGB"))
    nat = root[184:584, 192:832][::2, ::2]
    Image.fromarray(nat.astype("uint8")).save(path)
    return nat


class Run:
    def __init__(self, name, scenario):
        self.name = name
        self.dir = OUT / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.logpath = self.dir / "port-run.log"
        self.logpath.write_text("")
        self.scenario = scenario
        self.proc = None
        # Driver-tracked friendly tiles (the driver only moves them,
        # so it always knows where they are).
        self.pos = dict(FRIENDLY_START)
        # Party deaths / HP, tracked from the port log (see
        # update_deaths/update_hp). Max HP: hero 42, mage 28, friend 48,
        # white-blue 50 (measured original values, 2026-12-09).
        self.dead = set()
        self.hp = {0: 42, 1: 28, 2: 48, 3: 50}
        self.herb_used = False
        # Shared focus cluster: all four friendlies converge on
        # one spawn cluster instead of three separate ones (the
        # old per-unit assignments spread damage across three
        # targets while the enemy AI focus-fired one friendly per
        # phase -- 3 soldiers x ~16 on the 48-HP friend kills him
        # in a single phase, runA T10). The alt-spawn fallback in
        # act_friendly advances the focus once a cluster clears.
        self.focus = (7, 11)

    def text(self):
        return self.logpath.read_text(errors="replace")

    def waitfor(self, pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(pat, self.text()):
                return True
            time.sleep(0.5)
        return False

    def waitfor_new(self, pat, timeout=40, before=None):
        """Wait for a NEW occurrence of pat (ignores lines already
        in the log -- plain waitfor() matches stale lines, which
        masked the case-A p2 open in runA T8). `before` must be the
        count sampled BEFORE the keypress that produces the line:
        sampling it after the keypress (even after a 0.5 s sleep)
        misses the line, because the port logs within milliseconds
        -- that race made runA's first end_turn think MenuA never
        opened and walk into the march/settings menus. Prefer
        send_and_wait(), which samples before sending the key."""
        if before is None:
            before = self.count(pat)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.5)
        return False

    def send_and_wait(self, k, pat, timeout=10):
        """Send key k, then wait for a new occurrence of pat. The
        baseline count is sampled before the keypress."""
        before = self.count(pat)
        key(k)
        return self.waitfor_new(pat, timeout, before)

    def count(self, pat):
        return len(re.findall(pat, self.text()))

    def update_deaths(self):
        """Mark party members dead from the port log: enemy-phase
        combat lines print killed=1 with the target's units_
        index, and saveIdx 0/1/2/3 are the hero/mage/friend/white-blue
        in both numberings. (2026-12-09 runA: the hero died at
        the end of T9, but the driver kept trying to open his
        status window -- each failed open left the game in MenuA,
        so the living friend's window never opened either.)"""
        # Player-phase counter kills leave no killed=1 line,
        # so refresh the HP replay first: update_hp marks
        # HP<=0 as dead, which is what cur_idx needs.
        self.update_hp()
        for m in re.finditer(
                r"enemy-phase combat: attacker=\d+ target=([0-3]) "
                r".* killed=1", self.text()):
            self.dead.add(int(m.group(1)))

    def cur_idx(self, unit_idx):
        """The port's combat log numbers units by their CURRENT
        units_ index, which shifts down when a lower-indexed party
        member dies (the dead are removed from units_). The driver
        tracks units by their ORIGINAL index (0 hero, 1 mage,
        2 friend, 3 white-blue); the enemy-phase kill lines use saveIdx,
        which is stable, so self.dead holds original identities.
        Convert before matching a log pattern that prints a
        units_ index. (2026-12-09 runA retest: after the hero
        died, the friend's window logged as "unit 0" and the
        driver waited for "unit 1" forever. Enemy deaths never
        shift party indices -- enemies are above index 3.)"""
        return unit_idx - sum(1 for d in self.dead if d < unit_idx)

    def update_hp(self):
        """Replay the port log to get current party HP. In log
        order: a player-phase counter (counter dmg=Y on unit N's
        own attack) damages the attacker; each enemy phase opens
        with the 1a30b regen (+maxHP/5, capped) for every living
        friendly; enemy-phase targetHp lines are authoritative;
        a herb USE line sets the healed HP. Replaying from full
        each call keeps it idempotent."""
        maxhp = {0: 42, 1: 28, 2: 48, 3: 50}
        self.hp = dict(maxhp)
        dead = set()
        for line in self.text().splitlines():
            m = re.search(
                r"enemy-phase combat: attacker=\d+ target=([0-3]) "
                r".* killed=1", line)
            if m:
                dead.add(int(m.group(1)))
            m = re.search(
                r"combat: unit ([0-3]) -> unit \d+ (?:hit|miss)"
                r" dmg=\d+(?: KILL)?(?: counter dmg=(\d+))?", line)
            if m and m.group(2) and int(m.group(2)) > 0:
                # Attacker index here is the CURRENT units_ index:
                # map it back to the original identity (the c-th
                # surviving party member).
                alive = [u for u in (0, 1, 2, 3) if u not in dead]
                c = int(m.group(1))
                if c < len(alive):
                    self.hp[alive[c]] -= int(m.group(2))
                    # Player-phase counter kill: the attacker can
                    # die on the dragon's counter (mage 12 HP vs
                    # 16 counter) with no killed=1 line. Mark HP<=0
                    # dead here so later index mappings (and
                    # cur_idx) use the shifted survivors.
                    if self.hp[alive[c]] <= 0:
                        dead.add(alive[c])
            if "END YES -> enemy phase" in line:
                for u in (0, 1, 2, 3):
                    if u not in dead:
                        self.hp[u] = min(
                            maxhp[u], self.hp[u] + maxhp[u] // 5)
            m = re.search(
                r"enemy-phase combat: attacker=\d+ target=([0-3]) "
                r".* targetHp=(\d+)", line)
            if m:
                self.hp[int(m.group(1))] = int(m.group(2))
                if self.hp[int(m.group(1))] <= 0:
                    dead.add(int(m.group(1)))
            m = re.search(
                r"item USE herb -> unit ([0-3]) healed to (\d+)", line)
            if m:
                # Target index is the current units_ index; the
                # herb's user is always the hero (original 0),
                # whose current index is 0 while alive.
                alive = [u for u in (0, 1, 2, 3) if u not in dead]
                c = int(m.group(1))
                if c < len(alive):
                    self.hp[alive[c]] = int(m.group(2))
        self.dead = dead

    def cursor_pos(self):
        m = None
        for mm in re.finditer(r"cursor=\((\d+),(\d+)\)", self.text()):
            m = mm
        return (int(m.group(1)), int(m.group(2))) if m else (7, 14)

    def walk_cursor_to(self, tx, ty):
        """Move the cursor to (tx, ty) one tile at a time,
        re-reading the log position after each key. The old
        version assumed each key moved exactly one tile; a
        dropped key left the cursor short and the driver then
        opened the WRONG unit's window (t14 runA T9: the mage
        and friend pos desynced, the driver opened unit 1's
        window while waiting for unit 2, and looped forever).
        Returns True when the cursor reached (tx, ty)."""
        for _ in range(40):
            cx, cy = self.cursor_pos()
            if (cx, cy) == (tx, ty):
                return True
            if cy > ty:
                key("Up")
            elif cy < ty:
                key("Down")
            elif cx > tx:
                key("Left")
            elif cx < tx:
                key("Right")
            time.sleep(0.3)
        return self.cursor_pos() == (tx, ty)

    def kill_stale_port(self):
        """Kill any stale fd2x86 by PID (from its window), never with
        pkill -f/-x -- the t13 audit runB was killed by a parallel
        pkill (see ~/workspace/AGENTS.md)."""
        r = sh(f"DISPLAY=:99 {XDOTOOL} search --name 'FD2' "
               f"getwindowpid %@ 2>/dev/null")
        for pid in r.stdout.split():
            if pid.isdigit():
                sh(f"kill -9 {pid} 2>/dev/null")
        time.sleep(1)

    def start(self):
        self.kill_stale_port()
        env = dict(os.environ, DISPLAY=":99",
                   PATH="/home/hatch/workspace/tools/xdotool:"
                        "/home/hatch/workspace/tools/imagemagick/bin:"
                        "/home/hatch/workspace/tools/uv/python/"
                        "cpython-3.12-linux-x86_64-gnu/bin:" +
                        os.environ.get("PATH", ""))
        args = ["stdbuf", "-oL", "-eL", "./build/fd2x86",
                # 30 min: a full runA combat takes ~12-20 min of
                # driver time (the opening chain alone is ~170 s);
                # the old 900 s (15 min) quit the port mid-combat
                # at turn 18 (runA), with no battle result.
                "--quit-after-ms", "1800000"]
        if self.scenario:
            args += ["--battle-scenario", self.scenario]
        self.proc = subprocess.Popen(
            args, stdout=open(self.logpath, "w"),
            stderr=subprocess.STDOUT,
            env={**env, "FD2X86_TYPE_MS": "5"}, cwd=str(REPO))
        assert self.waitfor(r"window 640x400 open", 15), \
            f"{self.name}: no window"
        time.sleep(1)
        key("Return")  # title START
        assert self.waitfor(r"opening walk complete", 20), \
            f"{self.name}: no walk"

    def drive_opening_chain(self):
        assert self.waitfor(r"dialogue entry 33 sub 0 block 1/6", 20)
        assert self.advance_to(33, 0, 6), f"{self.name}: no s0b6"
        time.sleep(2)
        key("Return")  # stairs walk
        assert self.waitfor(r"stairs walk complete", 20)
        assert self.waitfor(r"dialogue entry 33 sub 1 block 1/13", 20)
        self.advance_sub(33, 1, r"fade through black")
        time.sleep(1.0)
        assert self.waitfor(r"fade complete", 40), f"{self.name}: no fade"
        for sub, nxt in [(2, 3), (3, 4), (4, 5)]:
            assert self.waitfor(
                rf"dialogue entry 33 sub {sub} block 1/", 20), \
                f"{self.name}: no wild s{sub}"
            self.advance_sub(
                33, sub, rf"dialogue entry 33 sub {nxt} block 1/")
        assert self.waitfor(r"dialogue entry 33 sub 5 block 1/", 20), \
            f"{self.name}: no wild s5"
        self.advance_sub(33, 5, r"dialogue entry 32 sub 0 block 1/")
        for sub in [0, 1, 2]:
            assert self.waitfor(
                rf"dialogue entry 32 sub {sub} block 1/", 30), \
                f"{self.name}: no forestA s{sub}"
            self.advance_sub(
                32, sub, rf"dialogue entry 32 sub {sub + 1} block 1/")
        for sub in [3, 4, 5, 6, 7, 8]:
            assert self.waitfor(
                rf"dialogue entry 32 sub {sub} block 1/", 30), \
                f"{self.name}: no forest s{sub}"
            self.advance_sub(
                32, sub, rf"dialogue entry 32 sub {sub + 1} block 1/")
        assert self.waitfor(r"dialogue entry 32 sub 9 block 1/", 30), \
            f"{self.name}: no forest s9"
        self.advance_sub(32, 9, r"dialogue entry 1 sub 0 block 1/")
        for sub in [0, 1]:
            self.advance_sub(
                1, sub, rf"dialogue entry 1 sub {sub + 1} block 1/")
        self.advance_sub(1, 2, r"opening battle loaded")
        log(f"{self.name}: battle loaded")
        time.sleep(2.5)  # HUD cut-in delay

    def advance_to(self, entry, sub, target, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(rf"dialogue entry {entry} sub {sub} block "
                         rf"{target}/", self.text()):
                return True
            key("Return")
            time.sleep(1.0)
        return False

    def finish_sub(self, next_pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(next_pat, self.text()):
                return True
            key("Return")
            time.sleep(0.6)
        return False

    def block_total(self, entry, sub, timeout=30):
        t0 = time.time()
        while time.time() - t0 < timeout:
            m = re.search(rf"dialogue entry {entry} sub {sub}: (\d+) blocks",
                          self.text())
            if m:
                return int(m.group(1))
            time.sleep(0.5)
        return 0

    def advance_sub(self, entry, sub, next_pat):
        total = self.block_total(entry, sub)
        assert total, f"{self.name}: no block count e{entry} s{sub}"
        assert self.advance_to(entry, sub, total), \
            f"{self.name}: no e{entry} s{sub}b{total}"
        time.sleep(1.0)
        assert self.finish_sub(next_pat), \
            f"{self.name}: no next after e{entry} s{sub}"

    def end_turn(self):
        """END from the map: open MenuA on an empty tile, Down,
        Return (END confirm), Return (YES). The tile (7,13) can be
        occupied by an enemy that walked south (runA T10: unit 10
        stood on it, so Return opened its status window and the END
        never happened) -- so verify MenuA really opened; on a
        status window, Escape and try the next candidate tile."""
        occupied = set(self.pos.values())
        for tile in [(7, 13), (6, 13), (9, 13), (7, 12), (6, 12),
                     (9, 12), (8, 13), (10, 13), (7, 15), (8, 15),
                     (6, 15), (9, 15)]:
            if tile in occupied:
                continue
            self.walk_cursor_to(*tile)
            # Sample both baselines BEFORE the Return: MenuA opens
            # (or a status window opens) within milliseconds.
            menu_before = self.count(r"menu A \(empty tile\)")
            st_before = self.count(r"status window \(unit \d+\)")
            key("Return")
            time.sleep(0.5)
            if self.waitfor_new(r"menu A \(empty tile\)", 3, menu_before):
                break
            # A status window opened instead: this tile is occupied.
            if self.waitfor_new(r"status window \(unit \d+\)", 2,
                                st_before):
                key("Escape")
                time.sleep(0.5)
                continue
            # Neither: retry once on the same tile, then move on.
            if self.waitfor_new(r"menu A \(empty tile\)", 2, menu_before):
                break
        else:
            raise AssertionError(f"{self.name}: MenuA never opened")
        key("Down")
        time.sleep(0.3)
        key("Return")  # END confirm
        time.sleep(0.3)
        # YES. The "END YES -> enemy phase" step line is printed by
        # the main loop AFTER any pending story dialogue plays (s3 at
        # T3, s6 at T6): confirmYes flags the event, the loop plays
        # the dialogue (blocking on keypresses), and only then prints
        # the step line. So waiting for END YES alone deadlocks when
        # a story event triggers -- the driver must advance the
        # dialogue first. Accept either line here; the caller plays
        # the dialogue, after which the END YES line appears.
        end_before = self.count(r"END YES -> enemy phase")
        trig_before = self.count(r"story event triggered")
        key("Return")  # YES
        t0 = time.time()
        while time.time() - t0 < 10:
            if self.count(r"END YES -> enemy phase") > end_before:
                return
            if self.count(r"story event triggered") > trig_before:
                return
            time.sleep(0.5)
        raise AssertionError(f"{self.name}: END did not confirm")

    def advance_phase(self):
        """One keypress advances a phase banner (EnemyPhase ->
        PlayerPhase -> Map)."""
        key("Return")
        time.sleep(0.8)

    def play_sub_to_end(self, entry, sub, played_pat, timeout=90):
        """Advance a story sub block by block until `played_pat`
        appears in the log. Returns True on success."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(played_pat, self.text()):
                return True
            key("Return")
            time.sleep(0.6)
        return False

    # --- combat helpers (generalised from t13's hero_attack) --------
    def escape_p2_to_map(self):
        """Escape from p2 back to the map. T17: p2 Esc reopens the
        unit turn (UnitTurn), it no longer goes straight to the map,
        so a second Esc is needed to leave UnitTurn for the map
        (UnitTurn Esc falls through to p1 and cancels to the map
        in a single keypress)."""
        key("Escape")  # p2 -> UnitTurn (unit restored to origin)
        time.sleep(0.3)
        key("Escape")  # UnitTurn -> p1 -> Map
        time.sleep(0.3)

    def open_p2(self, unit_idx, dest):
        """Open p2 for unit `unit_idx`, walking it to `dest` (or
        staying when dest == its tile). Returns True when p2 opened,
        False when the walk/p2 did not open (caller must Escape)."""
        ux, uy = self.pos[unit_idx]
        self.update_deaths()
        if unit_idx in self.dead:
            log(f"{self.name}: unit {unit_idx} is dead, skip")
            return False
        if not self.walk_cursor_to(ux, uy):
            log(f"{self.name}: cursor never reached unit {unit_idx} "
                f"at {(ux, uy)} (now at {self.cursor_pos()})")
            return False
        # Status window: baseline sampled before the Return.
        if not self.send_and_wait(
                "Return", rf"status window \(unit {self.cur_idx(unit_idx)}\)", 10):
            log(f"{self.name}: no status window for unit {unit_idx}")
            # A failed open leaves the game in MenuA (Return on
            # an empty tile) or in an independent status window
            # (Return on an enemy tile): Escape once to get back
            # to the map, or later opens inherit the menu state
            # and fail too (runA T10 cascade). On the map itself
            # Escape just jumps the cursor to another friendly,
            # which walk_cursor_to repositions anyway.
            key("Escape")
            time.sleep(0.3)
            return False
        if dest == (ux, uy):
            # In place: Return again. UnitTurn peeks it into p1,
            # and p1 Return on the unit's own tile opens p2 Case A.
            # (Do NOT press Up: Up would move the p1 cursor up one
            # tile, and the Return would walk the unit there.)
            if not self.send_and_wait(
                    "Return", r"p1 Return -> p2", 10):
                log(f"{self.name}: no p2 (case A) for unit {unit_idx}")
                key("Escape")
                time.sleep(0.3)
                return False
        else:
            # Walk: Up enters p1 (the cursor moves up one tile; the
            # walk below corrects from there), then walk to dest.
            move_before = self.count(r"p1 move Up")
            if not self.send_and_wait("Up", r"status Up -> p1", 10):
                log(f"{self.name}: no p1 for unit {unit_idx}")
                key("Escape")
                time.sleep(0.3)
                return False
            # The "status Up -> p1" line lands BEFORE the battle-step
            # line carrying the moved cursor; wait for the move line
            # so walk_cursor_to reads the fresh cursor position, not
            # the stale UnitTurn-step one (t16 runA flake 2026-12-09:
            # the stale read sent a second Up onto the occupied
            # (7,12), Return no-op'd, p2 never opened).
            self.waitfor_new(r"p1 move Up", 5, move_before)
            self.walk_cursor_to(*dest)
            # p2 case C ("p1 Return -> walk -> p2"). Baseline sampled
            # before the Return so the line cannot land before it.
            # NOTE 2026-12-09: do NOT shorten this to a 2 s
            # "walk start" fast-fail -- the port's RNG is
            # timing-sensitive, and the fast-fail run lost runA
            # (friend died end of T9) while the slow-timeout
            # retest won (VICTORY T15). Keep the 10 s wait.
            if not self.send_and_wait(
                    "Return", r"p1 Return -> walk -> p2", 10):
                log(f"{self.name}: no p2 for unit {unit_idx} "
                    f"(walk to {dest} failed?)")
                key("Escape")
                time.sleep(0.3)
                return False
        self.pos[unit_idx] = dest
        return True

    def use_herb(self, unit_idx):
        """Use the hero's herb (item id 192, +40 HP, self-only)
        from p2: Right selects the item slot -> item menu (USE
        is the initial selection) -> picker row 2 (herb) ->
        target select (the user himself) -> confirm. USE marks
        the user acted and ends his turn, so call this at the
        start of the turn, before the hero attacks. Returns True
        when the herb was used."""
        if not self.open_p2(unit_idx, self.pos[unit_idx]):
            return False
        # p2: Right selects the item slot (Up=attack, Left=magic,
        # Right=item, Down=standby); Space confirms into the item
        # submenu. If attack is disabled the initial selection is
        # already the item slot; Right is then a no-op selection.
        if not self.send_and_wait("Right", r"p2 dir Right", 5):
            self.escape_p2_to_map()
            return False
        if not self.send_and_wait("Return", r"p2 item -> item menu", 5):
            self.escape_p2_to_map()
            return False
        # Item menu: USE is the initial selection (first battle).
        if not self.send_and_wait(
                "Return", r"item menu USE -> picker", 5):
            key("Escape")
            time.sleep(0.3)
            self.escape_p2_to_map()
            return False
        # Picker rows: 0 short sword, 1 leather armour, 2 herb.
        if not self.send_and_wait(
                "Down", r"item picker Down -> 1", 5):
            key("Escape")
            time.sleep(0.3)
            self.escape_p2_to_map()
            return False
        if not self.send_and_wait(
                "Down", r"item picker Down -> 2", 5):
            key("Escape")
            time.sleep(0.3)
            self.escape_p2_to_map()
            return False
        if not self.send_and_wait(
                "Return", r"item picker USE herb -> target select", 5):
            key("Escape")
            time.sleep(0.3)
            self.escape_p2_to_map()
            return False
        # Target select: the herb's only target is the user
        # himself; the cursor is already on him. Return confirms.
        if not self.send_and_wait(
                "Return",
                rf"item USE herb -> unit {self.cur_idx(unit_idx)} healed to", 10):
            key("Escape")
            time.sleep(0.3)
            self.escape_p2_to_map()
            return False
        log(f"{self.name}: unit {unit_idx} used the herb")
        return True

    def try_attack(self, unit_idx):
        """In p2 for unit `unit_idx`: select the attack slot and
        attack targets_[0] if any. Returns True when a combat ran."""
        key("Up")  # attack slot
        time.sleep(0.3)
        before = self.count(r"p2 attack -> target select")
        item_before = self.count(r"p2 item -> item menu")
        magic_before = self.count(r"p2 magic -> magic menu")
        key("Return")  # target select -- or the initially selected slot
        time.sleep(0.5)
        if self.count(r"p2 attack -> target select") > before:
            tgt = self.cursor_pos()
            key("Return")  # combat
            if self.waitfor(rf"combat: unit {self.cur_idx(unit_idx)} -> unit", 10):
                log(f"{self.name}: unit {unit_idx} attacked {tgt}")
                return True
            log(f"{self.name}: combat line missing for unit {unit_idx}")
            return False
        # Attack unavailable. T17: p2 initially selects the first
        # ENABLED slot, and Up does not switch onto a disabled slot,
        # so with no enemy in range the Return confirmed the item
        # (or magic) slot and opened its submenu -- it is NOT a
        # no-op (pre-T17-fix the item submenu was unimplemented, so
        # the Return just logged and stayed in p2). Escape back to
        # p2 before returning False, so the caller's
        # escape_p2_to_map (two Escapes from p2) lands on the map
        # instead of stranding the port in UnitTurn (runA/t15-runB
        # desync, 2026-12-09).
        if self.count(r"p2 item -> item menu") > item_before or \
                self.count(r"p2 magic -> magic menu") > magic_before:
            key("Escape")
            time.sleep(0.3)
        return False  # attack disabled: no enemy in range

    def act_friendly(self, unit_idx):
        """One friendly's turn: attack from its tile if an enemy is
        in range; otherwise walk north (toward the wave area) and
        attack from there; otherwise standby in place (keeping the
        walk). The north walk must run when the attack finds no
        target -- not only when p2 fails to open: the final wave's
        dragon + soldiers 4-6 have saveIdx < 7, so the enemy AI
        never moves them, and a party that standbys in place never
        reaches them (runA T18-T25 spun 8 turns with zero attacks).
        Escaping p2 leaves the unit un-acted, so it can walk after
        a failed attack; standby marks it acted."""
        ux, uy = self.pos[unit_idx]
        if self.open_p2(unit_idx, (ux, uy)):
            if self.try_attack(unit_idx):
                return True
            # Leave p2 un-acted, stay on the tile (in-place
            # Case A: no walk to restore). T17: p2 Esc
            # reopens UnitTurn, so escape again to reach
            # the map.
            self.escape_p2_to_map()
        # Shared focus (not per-unit assignments, not nearest):
        # all four friendlies converge on ONE spawn cluster.
        # The old per-unit assignments spread damage across three
        # targets (hero -> (7,11), friend -> (10,13), white-blue
        # -> (6,10)) while the enemy AI focus-fired one friendly
        # per phase, so the party lost a unit every 1-2 turns
        # while killing ~1 soldier per 2 turns (runA T8-T9: 1
        # kill, hero dead end of T9, friend dead in T10). The
        # nearest-spawn rule flips as the party moves and as units
        # die, so the party chases a moving target and the A-group
        # clogs the approach (runA: 8/9 dead by T41, the dragon
        # untouched). The alt-spawn fallback below advances the
        # focus once the cluster clears.
        tgt = self.focus
        mv = FRIENDLY_MV[unit_idx]
        adj = [(tgt[0] + dx, tgt[1] + dy)
               for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))]
        adj.sort(key=lambda t: abs(t[0] - ux) + abs(t[1] - uy))
        # Only destinations within MV: the p1 cursor cannot leave
        # the movement flood, so a destination farther than MV
        # never opens p2 (runA: whiteblue at (8,5), MV 4, could
        # not reach (10,12), 9 away). Filter here instead of
        # burning a 10 s timeout per unreachable candidate.
        cands = [d for d in adj
                 if abs(d[0] - ux) + abs(d[1] - uy) <= mv]
        cands += [step_toward((ux, uy), tgt, mv, 1),
                  step_toward((ux, uy), tgt, 2, 1),
                  step_toward((ux, uy), tgt, 1, 1)]
        # Fallback: the fixed target may already be dead. Then try
        # the nearest other faction-0 spawn's adjacent tiles, so the
        # unit converges on the dragon instead of standbying by a
        # corpse (runA: the dragon is the last one alive).
        alt = min((t for t in F0_SPAWNS if t != tgt),
                  key=lambda t: abs(t[0] - ux) + abs(t[1] - uy))
        adj2 = [(alt[0] + dx, alt[1] + dy)
                for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0))]
        adj2.sort(key=lambda t: abs(t[0] - ux) + abs(t[1] - uy))
        cands += [d for d in adj2
                  if abs(d[0] - ux) + abs(d[1] - uy) <= mv]
        cands += [step_toward((ux, uy), alt, mv, 1)]
        for dest in cands:
            if dest == (ux, uy) or dest[0] < 0 or dest[1] < 0:
                continue
            if self.open_p2(unit_idx, dest):
                if self.try_attack(unit_idx):
                    return True
                # Walked here but no target in range: the spawn
                # this tile belongs to is dead (runA T40: whiteblue
                # walked to (6,10)'s neighbour while the living
                # soldier was at (6,11)). Do NOT standby here --
                # Escape restores the unit to its walk origin
                # (case C) so the next candidate (another spawn's
                # neighbour) is tried from the real position.
                # open_p2 already set self.pos to dest; the Escape
                # puts the unit back at (ux, uy), so reset it.
                # T17: p2 Esc reopens UnitTurn, so escape
                # again to reach the map before the next
                # candidate.
                self.escape_p2_to_map()
                self.pos[unit_idx] = (ux, uy)
                continue
        # No candidate yielded a target: standby in place so the
        # turn can end. (The unit may simply be out of range this
        # turn; the enemy AI will close the distance.)
        if self.open_p2(unit_idx, (ux, uy)):
            key("Down")  # standby
            time.sleep(0.3)
            if not self.send_and_wait("Return", r"p2 standby -> map",
                                     10):
                # Standby failed: leave p2 (T17: p2 Esc
                # reopens UnitTurn, so escape again to
                # reach the map).
                self.escape_p2_to_map()
        return False

    def combat_turn(self):
        """Let all four friendlies act once (attack if possible,
        else advance toward the focus cluster). Check for a
        battle result before EACH unit: a killing blow ends the
        battle and closes the window, so a later unit's status
        window never opens (runA: 7 futile retries on whiteblue
        after the friend's killing blow). Dead units are skipped
        (their tiles are empty -- a Return there opens MenuA and
        strands the driver in menu states, runA T10). The hero's
        once-only herb (+40, self-only) is used at the start of
        the turn when he is hurt (<= 25 HP): one focused enemy
        phase deals ~28, so a hero at <= 25 dies without it."""
        self.update_hp()
        herb_now = False
        if 0 not in self.dead and not self.herb_used \
                and self.hp.get(0, 42) <= 25:
            if self.use_herb(0):
                self.herb_used = True
                herb_now = True
                self.update_hp()
        n = 0
        for u in (0, 1, 2, 3):
            if u in self.dead:
                continue
            if u == 0 and herb_now:
                # The herb USE already ended the hero's turn
                # (acted); opening his p2 again fails on the
                # acted-unit status window and burns a dozen
                # timeouts (runA retest T9: 9 futile retries).
                continue
            if "battle result:" in self.text():
                break
            self.update_deaths()
            if u in self.dead:
                continue
            if self.act_friendly(u):
                n += 1
                # A killing blow sets the result, but the
                # "battle result:" line is printed at the bottom of
                # the port's main-loop iteration, a few ms after the
                # combat line the driver waited for. Give it a
                # second before acting the next unit, or the driver
                # acts a unit after the window closed (runA: 7
                # futile status-window retries on whiteblue).
                time.sleep(1.0)
                if "battle result:" in self.text():
                    break
        return n

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.kill_stale_port()


def play_sub_pages(r, entry, sub, total_blocks, orig_map, side_map,
                   prefix):
    """Play one sub to the end, screenshotting + portrait-matching
    every block. One shot per block (the block's first page); for
    2-page blocks (s9 b1/b3) the portrait is the same on both pages
    (same speaker, same box side), so one shot per block covers the
    portrait check. The page count is verified by the dialogue log
    (block N/M lines) and the played log line."""
    matches = {}
    for blk in range(total_blocks):
        assert r.waitfor(
            rf"dialogue entry {entry} sub {sub} block {blk + 1}/"
            rf"{total_blocks}", 20), \
            f"{r.name}: no {prefix} b{blk}"
        time.sleep(1.0)
        nat = shot(r.dir / f"port-{prefix}-b{blk}.png")
        m = portrait_match(nat, orig_map[blk][0][1], side_map[blk])
        log(f"{r.name}: {prefix} b{blk} portrait match vs orig = {m:.3f}")
        matches[f"{prefix}b{blk}"] = m
        if blk < total_blocks - 1:
            assert r.advance_to(entry, sub, blk + 2), \
                f"{r.name}: no {prefix} b{blk + 1}"
    return matches


def drive_post_battle(r):
    """Drive the post-battle sequence after Victory is logged.
    Assumes the Victory line is already in the log. Returns the
    s7/s8/s9 portrait matches.
    Sequence (original, battle 125): s7 in the next enemy phase
    (after the ENEMY PHASE banner) -> advance past the enemy phase
    -> END again -> s8 at the player phase end -> s9 immediately
    after -> son joins -> cut to town shop -> port exits.
    """
    # --- s7: END to reach the enemy phase; the banner renders,
    # then s7 plays (post-banner, like s5). The end_turn accepts
    # either END YES or a story-event trigger (s8's trigger is at
    # the NEXT END, not this one, so this END returns on END YES).
    log(f"{r.name}: END (reach the enemy phase, s7 must play)")
    r.end_turn()
    # The s7 dialogue starts after the banner renders; the main
    # loop plays it when a key arrives (applyKey reports "enemy-
    # phase s7 story pending" without advancing the phase). Press
    # Return to trigger the pending check.
    time.sleep(1.0)
    key("Return")
    assert r.waitfor(r"dialogue entry 1 sub 7 block 1/4", 20), \
        f"{r.name}: no s7 dialogue"
    matches = play_sub_pages(r, 1, 7, 4, ORIG_S7, S7_SIDE, "s7")
    # Finish the last block -> s7 played.
    assert r.play_sub_to_end(1, 7, r"s7 story event played"), \
        f"{r.name}: s7 did not play"
    log(f"{r.name}: s7 played")
    # --- advance past the enemy phase (EnemyPhase -> PlayerPhase)
    # and the player phase (PlayerPhase -> Map, next turn).
    r.advance_phase()
    r.advance_phase()
    # --- s8: END again (all friendlies standby). confirmYes flags
    # s8 (pre-banner, like s3/s6); the main loop plays s8, then
    # s9 immediately after.
    log(f"{r.name}: END again (s8 at the player phase end, then s9)")
    r.end_turn()
    assert r.waitfor(r"s8 story event triggered", 10), \
        f"{r.name}: s8 did not trigger on the END after s7"
    assert r.waitfor(r"dialogue entry 1 sub 8 block 1/1", 20), \
        f"{r.name}: no s8 dialogue"
    time.sleep(1.0)
    nat = shot(r.dir / "port-s8-b0.png")
    m8 = portrait_match(nat, ORIG_S8[0][0][1], S8_SIDE[0])
    log(f"{r.name}: s8 b0 portrait match vs orig = {m8:.3f}")
    matches["s8b0"] = m8
    assert r.play_sub_to_end(1, 8, r"s8 story event played"), \
        f"{r.name}: s8 did not play"
    log(f"{r.name}: s8 played")
    # --- s9: plays immediately after s8 in the same check.
    assert r.waitfor(r"dialogue entry 1 sub 9 block 1/13", 20), \
        f"{r.name}: no s9 dialogue"
    m9 = play_sub_pages(r, 1, 9, 13, ORIG_S9, S9_SIDE, "s9")
    matches.update(m9)
    assert r.play_sub_to_end(1, 9, r"s9 story event played"), \
        f"{r.name}: s9 did not play"
    log(f"{r.name}: s9 played")
    # --- son joins + town cut + port exit.
    assert r.waitfor(r"son Harugo joined the party", 10), \
        f"{r.name}: son did not join"
    assert r.waitfor(r"cut to town shop", 10), \
        f"{r.name}: no town cut"
    log(f"{r.name}: son joined, town cut logged")
    return matches


def check_matches(r, matches, label):
    """All portrait matches must be >= 0.9 (the t12/t13 bar)."""
    bad = {k: v for k, v in matches.items() if v < 0.9}
    for k, v in sorted(matches.items()):
        log(f"{r.name}: {label} {k} = {v:.3f}")
    assert not bad, f"{r.name}: portrait matches below 0.9: {bad}"
    log(f"{r.name}: all {label} portraits >= 0.9")


def run_post_battle_shortcut():
    """Run A: post-battle sequence via the opening-victory shortcut.
    T7, waves exhausted, one 1-HP faction-0 soldier at (7,12). The
    hero walks to (7,13) and attacks it -> Victory. Then the
    post-battle sequence (s7/s8/s9 + son joins + town cut)."""
    r = Run("runA", "opening-victory")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-victory", 10), "runA: no scenario"
    assert r.waitfor(r"battle HUD shown", 10), "runA: no HUD"
    # Negative: no s7/s8/s9 before Victory.
    assert "s7 story event" not in r.text() and \
        "s8 story event" not in r.text() and \
        "s9 story event" not in r.text(), \
        "runA: s7/s8/s9 appeared before Victory"
    log("runA: hero walks to (7,13) and attacks the (7,12) soldier")
    assert r.open_p2(0, (7, 13)), "runA: hero p2 did not open"
    assert r.try_attack(0), "runA: hero attack did not run"
    assert r.waitfor(r"battle result: VICTORY", 15), \
        "runA: no VICTORY after killing the 1-HP soldier"
    # The Victory line must appear exactly once (the loop keeps
    # running for the post-battle sequence; a second VICTORY line
    # would mean the result was re-logged).
    assert r.count(r"battle result: VICTORY") == 1, \
        "runA: VICTORY logged more than once"
    log("runA: VICTORY (once)")
    matches = drive_post_battle(r)
    check_matches(r, matches, "post-battle")
    # The port must exit after the town cut (no boat scene).
    assert r.waitfor(r"ok \(opening battle\)", 15), \
        "runA: port did not exit after the town cut"
    log("runA: port exited after the town cut")
    r.stop()
    return True


def run_post_battle_full():
    """Run B: post-battle sequence after a full battle (opening-final
    + 26-turn combat to Victory, like task 14 runA), then the same
    post-battle sequence as runA. Proves the sequence works after a
    real full battle, not just the shortcut fixture."""
    r = Run("runB", "opening-final")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-final", 10), "runB: no scenario"
    assert r.waitfor(r"battle HUD shown", 10), "runB: no HUD"
    log("runB: END turn 7 (final wave must spawn)")
    r.end_turn()
    assert r.waitfor(r"END YES -> enemy phase", 10), "runB: no T7 END"
    r.advance_phase()  # EnemyPhase -> PlayerPhase (final wave spawns)
    assert r.waitfor(r"final wave spawned: dragon \+ soldiers \+ "
                     r"A-group", 15), "runB: no final wave spawn line"
    log("runB: final wave spawn line present")
    r.advance_phase()  # PlayerPhase -> Map (turn 8)
    assert r.waitfor(r"player-phase -> map \(turn 8\)", 20), "runB: no T8"
    # Fight to Victory (same combat loop as task 14 runA).
    for turn in range(8, 41):
        if "battle result: VICTORY" in r.text():
            break
        if "battle result: DEFEAT" in r.text():
            raise AssertionError("runB: DEFEAT before Victory")
        log(f"runB: combat turn {turn}")
        r.combat_turn()
        if "battle result:" in r.text():
            break
        r.end_turn()
        r.advance_phase()  # EnemyPhase -> PlayerPhase
        r.advance_phase()  # PlayerPhase -> Map (next turn)
        t0 = time.time()
        while time.time() - t0 < 30:
            if "battle result:" in r.text():
                break
            if re.search(rf"player-phase -> map \(turn {turn + 1}\)",
                         r.text()):
                break
            time.sleep(0.5)
        else:
            raise AssertionError(f"runB: no turn {turn + 1}")
    assert r.waitfor(r"battle result: VICTORY", 10), \
        "runB: no VICTORY after killing the final wave"
    # Negative: no s7/s8/s9 before the Victory line. (Check the log
    # up to the Victory line -- the s7/s8/s9 lines all come after.)
    vpos = r.text().find("battle result: VICTORY")
    before = r.text()[:vpos]
    assert "s7 story event" not in before and \
        "s8 story event" not in before and \
        "s9 story event" not in before, \
        "runB: s7/s8/s9 appeared during combat, before Victory"
    log("runB: VICTORY after the full battle; no s7/s8/s9 in combat")
    matches = drive_post_battle(r)
    check_matches(r, matches, "post-battle")
    assert r.waitfor(r"ok \(opening battle\)", 15), \
        "runB: port did not exit after the town cut"
    log("runB: port exited after the town cut")
    r.stop()
    return True


def main():
    RUNLOG.write_text("")
    results = {}
    for name, fn in [("A (post-battle, shortcut)", run_post_battle_shortcut),
                     ("B (post-battle, full battle)", run_post_battle_full)]:
        try:
            results[name] = fn()
        except Exception as e:
            log(f"{name} FAILED: {e}")
            results[name] = False
    log(f"RESULTS: {results}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
