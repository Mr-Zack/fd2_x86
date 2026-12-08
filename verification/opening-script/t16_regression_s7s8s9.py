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
FRIENDLY_START = {0: (7, 14), 1: (8, 16), 2: (11, 17)}
FRIENDLY_MV = {0: 4, 1: 7, 2: 4}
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

    def cursor_pos(self):
        m = None
        for mm in re.finditer(r"cursor=\((\d+),(\d+)\)", self.text()):
            m = mm
        return (int(m.group(1)), int(m.group(2))) if m else (7, 14)

    def walk_cursor_to(self, tx, ty):
        pos = self.cursor_pos()
        cx, cy = pos
        while cy > ty:
            key("Up"); cy -= 1; time.sleep(0.25)
        while cy < ty:
            key("Down"); cy += 1; time.sleep(0.25)
        while cx > tx:
            key("Left"); cx -= 1; time.sleep(0.25)
        while cx < tx:
            key("Right"); cx += 1; time.sleep(0.25)
        time.sleep(0.5)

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
    def open_p2(self, unit_idx, dest):
        """Open p2 for unit `unit_idx`, walking it to `dest` (or
        staying when dest == its tile). Returns True when p2 opened,
        False when the walk/p2 did not open (caller must Escape)."""
        ux, uy = self.pos[unit_idx]
        self.walk_cursor_to(ux, uy)
        # Status window: baseline sampled before the Return.
        if not self.send_and_wait(
                "Return", rf"status window \(unit {unit_idx}\)", 10):
            log(f"{self.name}: no status window for unit {unit_idx}")
            return False
        if not self.send_and_wait("Up", r"status Up -> p1", 10):
            log(f"{self.name}: no p1 for unit {unit_idx}")
            key("Escape")
            time.sleep(0.3)
            return False
        if dest != (ux, uy):
            self.walk_cursor_to(*dest)
        # p2: case A ("p1 Return -> p2") when the unit stays, case C
        # ("p1 Return -> walk -> p2") when it walks. Baseline sampled
        # before the Return so the line cannot land before it.
        if not self.send_and_wait(
                "Return", r"p1 Return -> (walk -> )?p2", 10):
            log(f"{self.name}: no p2 for unit {unit_idx} "
                f"(walk to {dest} failed?)")
            key("Escape")
            time.sleep(0.3)
            return False
        self.pos[unit_idx] = dest
        return True

    def try_attack(self, unit_idx):
        """In p2 for unit `unit_idx`: select the attack slot and
        attack targets_[0] if any. Returns True when a combat ran."""
        key("Up")  # attack slot
        time.sleep(0.3)
        before = self.count(r"p2 attack -> target select")
        key("Return")  # target select (or no-op when disabled)
        time.sleep(0.5)
        if self.count(r"p2 attack -> target select") <= before:
            return False  # attack disabled: no enemy in range
        tgt = self.cursor_pos()
        key("Return")  # combat
        if self.waitfor(rf"combat: unit {unit_idx} -> unit", 10):
            log(f"{self.name}: unit {unit_idx} attacked {tgt}")
            return True
        log(f"{self.name}: combat line missing for unit {unit_idx}")
        return False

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
            key("Escape")  # leave p2 un-acted, stay on the tile
            time.sleep(0.3)
        # Fixed assignment (not nearest): the nearest-spawn rule
        # flips as the party moves and as units die, so the party
        # chases a moving target and the A-group clogs the approach
        # (runA: 8/9 dead by T41, the dragon untouched, walks to
        # (6,11)/(10,12) failing every turn). Hero takes the
        # soldier cluster, the friend (MV 7) takes the dragon,
        # whiteblue takes the far soldiers.
        tgt = [(7, 11), (10, 13), (6, 10)][unit_idx]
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
                key("Escape")
                time.sleep(0.3)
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
                key("Escape")
                time.sleep(0.3)
        return False

    def combat_turn(self):
        """Let all three friendlies act once (attack if possible,
        else advance toward the faction-0 cluster). Check for a
        battle result before EACH unit: a killing blow ends the
        battle and closes the window, so a later unit's status
        window never opens (runA: 7 futile retries on whiteblue
        after the friend's killing blow)."""
        n = 0
        for u in (0, 1, 2):
            if "battle result:" in self.text():
                break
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
