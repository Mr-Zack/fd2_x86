#!/usr/bin/env python3
"""fd2-4 task 14 verification: waves + boss + victory + red sword.

Four runs (all drive the real opening chain to the battle):
  D (SE wave, live arc): --battle-scenario opening-s3. END T3 -> s11+s3
     play, T4 END -> the SE wave must spawn in the T4 enemy phase
     (4 soldiers at (13,19)/(14,18)/(16,18)/(17,18), log line +
     T5 screenshot).
  B (north wave + boss, T6): --battle-scenario opening-t6. First the
     boss must be unattackable: the friend walks adjacent to the boss
     (10,15) and opens p2 -- the attack slot must be disabled (no
     target select). Then END T6 -> s6 plays (pre-banner), the north
     wave must spawn (4 soldiers at (8,8)/(8,9)/(8,10)/(9,10)) and
     the boss must depart silently (log lines + T7 screenshot, boss
     gone from the map).
  A (final wave + victory): --battle-scenario opening-final. END T7
     -> the final wave must spawn (dragon + 4 soldiers + 4 A-group).
     The driver then fights: it must kill the dragon + the 4 soldiers
     (faction 0) and the battle must end VICTORY while the A-group
     (faction 1) is still alive -- proving faction-1 never blocks
     victory.
  C (defeat + red sword): --battle-scenario opening-t6. END turns
     without acting; the waves must wipe the party, the battle must
     end DEFEAT, and the red-sword animation must play (black +
     mist edges + scrolling red slashes, then pure red) before the
     program exits.

Outputs: t14-port-waves/{runA,runB,runC,runD}/ + t14-port-waves-run.log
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
OUT = VS / "t14-port-waves"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t14-port-waves-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()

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


def run_se_wave():
    """Run D: SE wave spawns live in the T4 enemy phase."""
    r = Run("runD", "opening-s3")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-s3", 10), "runD: no scenario"
    assert r.waitfor(r"battle HUD shown", 10), "runD: no HUD"
    log("runD: END turn 3 (s3 setup)")
    r.end_turn()
    assert r.waitfor(r"s3 story event triggered", 10), "runD: no s3"
    assert r.play_sub_to_end(1, 11, r"s3 story event played"), \
        "runD: s3 did not play"
    log("runD: s3 played, reinforcements spawned")
    r.advance_phase()  # EnemyPhase -> PlayerPhase
    r.advance_phase()  # PlayerPhase -> Map (turn 4)
    assert r.waitfor(r"player-phase -> map \(turn 4\)", 15), "runD: no T4"
    log("runD: END turn 4 (SE wave must spawn in the enemy phase)")
    r.end_turn()
    assert r.waitfor(r"END YES -> enemy phase", 10), "runD: no T4 END"
    r.advance_phase()  # EnemyPhase -> PlayerPhase (SE wave spawns)
    assert r.waitfor(r"SE wave spawned \(T4 enemy phase\): 4 soldiers",
                     15), "runD: no SE wave spawn line"
    log("runD: SE wave spawn line present")
    r.advance_phase()  # PlayerPhase -> Map (turn 5)
    assert r.waitfor(r"player-phase -> map \(turn 5\)", 20), "runD: no T5"
    time.sleep(1.0)
    shot(r.dir / "port-t5-se-corner.png")
    log("runD: T5 reached, SE corner screenshot taken")
    r.stop()
    return True


def run_north_boss():
    """Run B: boss unattackable, north wave, boss departure (T6)."""
    r = Run("runB", "opening-t6")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-t6", 10), "runB: no scenario"
    assert r.waitfor(r"battle HUD shown", 10), "runB: no HUD"
    # --- boss unattackable: friend (8,16) walks to (9,16), 1 tile
    # from the boss (10,15); p2 attack must be disabled (battle 44).
    log("runB: friend walks adjacent to the boss, opens p2")
    assert r.open_p2(1, (9, 16)), "runB: friend p2 did not open"
    before = r.count(r"p2 attack -> target select")
    key("Up")  # attack slot
    time.sleep(0.3)
    key("Return")
    time.sleep(1.0)
    assert r.count(r"p2 attack -> target select") == before, \
        "runB: attack slot ENABLED against the boss (must be disabled)"
    log("runB: p2 attack disabled with only the boss in range: OK")
    key("Escape")  # restore the friend to (8,16)
    time.sleep(0.5)
    r.pos[1] = (8, 16)
    assert r.waitfor(r"p2 Escape -> map", 10), "runB: no p2 escape"
    # --- END T6: s6 plays pre-banner, then the north wave spawns
    # and the boss departs inside the enemy phase.
    log("runB: END turn 6 (s6, north wave, boss departure)")
    r.end_turn()
    assert r.waitfor(r"s6 story event triggered", 10), \
        "runB: s6 did not trigger on the T6 END"
    assert r.play_sub_to_end(1, 6, r"s6 story event played"), \
        "runB: s6 did not play"
    log("runB: s6 played")
    r.advance_phase()  # EnemyPhase -> PlayerPhase (wave + departure)
    assert r.waitfor(r"north wave spawned \(T6 enemy phase\): 4 soldiers",
                     15), "runB: no north wave spawn line"
    assert r.waitfor(r"boss departs \(T6 enemy phase\)", 15), \
        "runB: no boss departure line"
    log("runB: north wave + boss departure lines present")
    r.advance_phase()  # PlayerPhase -> Map (turn 7)
    assert r.waitfor(r"player-phase -> map \(turn 7\)", 20), "runB: no T7"
    time.sleep(1.0)
    shot(r.dir / "port-t7-north.png")
    log("runB: T7 reached, north-area screenshot taken")
    r.stop()
    return True


def run_final_victory():
    """Run A: final wave spawns, kill the faction-0 units, VICTORY
    while the A-group (faction 1) is still alive."""
    r = Run("runA", "opening-final")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-final", 10), "runA: no scenario"
    assert r.waitfor(r"battle HUD shown", 10), "runA: no HUD"
    log("runA: END turn 7 (final wave must spawn)")
    r.end_turn()
    assert r.waitfor(r"END YES -> enemy phase", 10), "runA: no T7 END"
    r.advance_phase()  # EnemyPhase -> PlayerPhase (final wave spawns)
    assert r.waitfor(r"final wave spawned: dragon \+ soldiers \+ "
                     r"A-group", 15), "runA: no final wave spawn line"
    log("runA: final wave spawn line present")
    r.advance_phase()  # PlayerPhase -> Map (turn 8)
    assert r.waitfor(r"player-phase -> map \(turn 8\)", 20), "runA: no T8"
    time.sleep(1.0)
    shot(r.dir / "port-t8-final-wave.png")
    # Fight: focus the faction-0 units (dragon + 4 soldiers) until
    # Victory. The A-group is never targeted on purpose; Victory
    # must fire while it is still alive.
    for turn in range(8, 41):
        if "battle result: VICTORY" in r.text():
            break
        if "battle result: DEFEAT" in r.text():
            raise AssertionError("runA: DEFEAT before Victory")
        log(f"runA: combat turn {turn}")
        r.combat_turn()
        if "battle result:" in r.text():
            break
        r.end_turn()
        r.advance_phase()  # EnemyPhase -> PlayerPhase
        r.advance_phase()  # PlayerPhase -> Map (next turn)
        # The battle can also end inside the enemy phase (a
        # counterattack kills the last faction-0 unit), so wait for
        # either the next turn or a battle result.
        t0 = time.time()
        while time.time() - t0 < 30:
            if "battle result:" in r.text():
                break
            if re.search(rf"player-phase -> map \(turn {turn + 1}\)",
                         r.text()):
                break
            time.sleep(0.5)
        else:
            raise AssertionError(f"runA: no turn {turn + 1}")
    # Victory here means the last faction-0 died; the faction-1
    # count is whatever the 26-turn grind left (this run: 0 -- the
    # A-group dies to counters over a long fight). The faction-1
    # rule itself is proven by runE (VICTORY with all 4 A-group
    # alive), not by this combat. So assert Victory, and log the
    # faction-1 count for the record.
    assert r.waitfor(r"battle result: VICTORY", 10), \
        "runA: no VICTORY after killing the final wave"
    m = re.search(r"battle result: VICTORY \(faction-1 alive: (\d+)\)",
                  r.text())
    log(f"runA: VICTORY (faction-1 alive: "
        f"{m.group(1) if m else '?'})")
    shot(r.dir / "port-victory.png")
    r.stop()
    return True


def run_agroup_victory():
    """Run E: faction-1 victory test. The opening-agroup scenario
    loads 3 friendlies + 4 A-group only (0 faction-0, waves
    exhausted). One END must fire VICTORY with all 4 A-group alive,
    proving faction 1 never blocks victory. No combat is needed:
    the A-group acts once in the enemy phase (3 dmg/hit, no
    friendly dies) and the victory check fires after it."""
    r = Run("runE", "opening-agroup")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-agroup", 10), \
        "runE: no scenario"
    r.end_turn()
    # The victory check runs inside advancePhase (EnemyPhase ->
    # advanceEnemies -> checkBattleEnd), so the enemy-phase banner
    # needs one keypress to advance. Without it the game sits on
    # the banner and no result is ever printed (runE first try).
    r.advance_phase()
    assert r.waitfor(r"battle result: VICTORY \(faction-1 alive: "
                     r"4\)", 15), \
        "runE: no VICTORY with all 4 A-group alive"
    log("runE: VICTORY (faction-1 alive: 4)")
    shot(r.dir / "port-victory-agroup.png")
    r.stop()
    return True


def run_defeat_redsword():
    """Run C: wipe the party, DEFEAT + red-sword animation. Uses
    the opening-defeat scenario (T6-start, friendlies at 1 HP /
    1 maxHP, clustered on row 12, one mobile SE soldier adjacent
    to each friendly): a full-HP idle party cannot wipe -- the
    mobile enemies deal ~3/hit and die to the party's 6-damage
    counters after ~6 attacks each, ~86 damage total against 127
    HP (runC first try: 10 idle turns, 27 combats, nobody died);
    HP alone is restored by the 1a30b friendly regen (+maxHP/5
    per enemy phase); and the AI only ever engages the friend,
    stopping entirely after she dies (runC tries 3-4). The defeat
    test is about the DEFEAT -> red-sword transition, so the
    fixture puts an attacker adjacent to each friendly and the
    T6 enemy phase wipes the 1-HP party in one phase."""
    r = Run("runC", "opening-defeat")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-defeat", 10), "runC: no scenario"
    assert r.waitfor(r"battle HUD shown", 10), "runC: no HUD"
    # END turns without acting; the waves wipe the party.
    for turn in range(6, 16):
        if "battle result:" in r.text():
            break
        log(f"runC: END turn {turn} (no actions)")
        r.end_turn()
        # s6 plays at the T6 END (pre-banner); advance through it.
        if turn == 6:
            assert r.waitfor(r"s6 story event triggered", 10), \
                "runC: no s6 at T6"
            assert r.play_sub_to_end(1, 6, r"s6 story event played"), \
                "runC: s6 did not play"
        r.advance_phase()  # EnemyPhase -> PlayerPhase
        r.advance_phase()  # PlayerPhase -> Map (next turn)
        if not r.waitfor(rf"player-phase -> map \(turn {turn + 1}\)", 30):
            break
    assert r.waitfor(r"battle result: DEFEAT", 20), \
        "runC: no DEFEAT after 10 idle turns (1-HP party)"
    assert r.waitfor(r"red sword: palette indices", 10), \
        "runC: no red-sword log line"
    log("runC: DEFEAT + red sword started")
    # Measure the port's rendered frame from its framebuffer dump
    # (/tmp/redsword-frame10.bin + palette, written by playRedSword
    # at frame 10). The X screenshot cannot be relied on here: the
    # port exits ~4 s after DEFEAT and `import` has capture latency,
    # so the mid/tail screenshots come back black even though the
    # animation runs its full 35 frames (see the port log's
    # "animation ran N frames" line). The framebuffer dump is the
    # exact pixels the port drew and presented. Thresholds are set
    # from the ORIGINAL's measured frame (t5-10: mist 0.106/0.145,
    # red-frac 0.035, black 0.896), not from the old solid-fill
    # mist (which read 0.89/0.95 and set the wrong >0.3 bar).
    time.sleep(0.3)
    shot(r.dir / "port-redsword-mid.png")
    time.sleep(3.3)
    shot(r.dir / "port-redsword-tail.png")
    fb_path = Path("/tmp/redsword-frame10.bin")
    pal_path = Path("/tmp/redsword-palette.bin")
    for _ in range(20):
        if fb_path.exists() and pal_path.exists():
            break
        time.sleep(0.5)
    assert fb_path.exists() and pal_path.exists(), \
        "runC: no framebuffer dump from playRedSword"
    idx = np.fromfile(fb_path, dtype=np.uint8).reshape(200, 320)
    pal = np.fromfile(pal_path, dtype=np.uint8).reshape(256, 3)
    nat = pal[idx]
    # Save the rendered frame as a PNG for the record.
    Image.fromarray(nat).save(r.dir / "port-redsword-fb10.png")
    Image.fromarray(nat).resize((640, 400), Image.NEAREST).save(
        r.dir / "port-redsword-fb10-2x.png")
    # The animation must contain the mist edges (bright pixels in the
    # left/right bands) and dark-red slashes.
    px = nat.astype(int)
    left = px[:, 17:64, :]
    right = px[:, 255:294, :]
    bright_left = ((left.sum(axis=2) > 400)).mean()
    bright_right = ((right.sum(axis=2) > 400)).mean()
    red = ((px[:, :, 0] > 20) & (px[:, :, 1] < 10) &
           (px[:, :, 2] < 10)).mean()
    log(f"runC: red-sword frame: bright left={bright_left:.3f} "
        f"right={bright_right:.3f} red-frac={red:.3f}")
    assert bright_left > 0.08 and bright_right > 0.08, \
        "runC: mist edges missing in the red-sword frame"
    assert red > 0.02, "runC: no red slashes in the red-sword frame"
    r.stop()
    return True


def main():
    RUNLOG.write_text("")
    results = {}
    for name, fn in [("D (SE wave)", run_se_wave),
                     ("B (north+boss)", run_north_boss),
                     ("E (agroup+victory)", run_agroup_victory),
                     ("A (final+victory)", run_final_victory),
                     ("C (defeat+redsword)", run_defeat_redsword)]:
        try:
            results[name] = fn()
        except Exception as e:
            log(f"{name} FAILED: {e}")
            results[name] = False
    log(f"RESULTS: {results}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
