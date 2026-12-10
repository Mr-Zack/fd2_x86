#!/usr/bin/env python3
"""fd2-4 task 13 verification: s5 boss appearance + s6 kingdom team.

Two runs (both drive the real opening chain to the battle):
  A (positive): --battle-scenario opening-s3. END T3 -> s11+s3 play,
     T4 hero attacks a reinforcement soldier -> T4 enemy phase: s4
     plays after the banner (task 20, 2 blocks) -> T5 enemy phase:
     ENEMY PHASE banner, ~4 s, boss cut-in (FDOTHER entry 100), s5
     b0-b10 (11 pages). T6 END -> s6 b0-b5 (6 blocks, 7 pages, b2
     spans 2 pages) in the pre-banner slot.
  B (negative): no scenario; END T1-T4 with NO attack on a
     reinforcement soldier. No s5 at T5, no s6 at T6. (s4 still plays
     at T4 -- fixed schedule, task 20.)

Checks: trigger log lines, cut-in frame vs the FDOTHER-100 decode,
dialogue block log lines (DATO per block), portrait-region match vs
the original battle-58 frames (s5 dlg-147..157, s6 dlg-173..179),
and the phase sequence (s5 after the banner, s6 before the banner).

Outputs: t13-port-s5s6/{runA,runB}/ + t13-port-s5s6-run.log
"""
import json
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
OUT = VS / "t13-port-s5s6"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t13-port-s5s6-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()

# original battle-58 frames for the s5/s6 pages (portrait check)
ORIG_S5 = {  # block -> frame (battle 58 dlg-147..157)
    0: "s1-battle58/dlg-147-dialogue_top.png",
    1: "s1-battle58/dlg-148-dialogue_bottom.png",
    2: "s1-battle58/dlg-149-dialogue_bottom.png",
    3: "s1-battle58/dlg-150-dialogue_bottom.png",
    4: "s1-battle58/dlg-151-dialogue_bottom.png",
    5: "s1-battle58/dlg-152-dialogue_bottom.png",
    6: "s1-battle58/dlg-153-dialogue_top.png",
    7: "s1-battle58/dlg-154-dialogue_bottom.png",
    8: "s1-battle58/dlg-155-dialogue_bottom.png",
    9: "s1-battle58/dlg-156-dialogue_bottom.png",
    10: "s1-battle58/dlg-157-dialogue_top.png",
}
ORIG_S6 = {  # block -> (page, frame); b2 spans dlg-175 + dlg-176
    0: [(1, "s1-battle58/dlg-173-dialogue_top.png")],
    1: [(1, "s1-battle58/dlg-174-dialogue_bottom.png")],
    2: [(1, "s1-battle58/dlg-175-dialogue_top.png"),
        (2, "s1-battle58/dlg-176-dialogue_top.png")],
    3: [(1, "s1-battle58/dlg-177-dialogue_bottom.png")],
    4: [(1, "s1-battle58/dlg-178-dialogue_bottom.png")],
    5: [(1, "s1-battle58/dlg-179-dialogue_top.png")],
}
S6_SIDE = {0: "top", 1: "bottom", 2: "top", 3: "bottom", 4: "bottom",
           5: "top"}
REGIONS = {"top": (232, 5, 312, 85), "bottom": (8, 115, 88, 195)}
CUTIN_REF = OUT / "cutin-ref.png"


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

    def text(self):
        return self.logpath.read_text(errors="replace")

    def waitfor(self, pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(pat, self.text()):
                return True
            time.sleep(0.5)
        return False

    def count(self, pat):
        return len(re.findall(pat, self.text()))

    def waitfor_new(self, pat, timeout=40, before=None):
        if before is None:
            before = self.count(pat)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.5)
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

    def advance_sub(self, entry, sub, next_pat):
        total = self.block_total(entry, sub)
        assert total, f"{self.name}: no block count e{entry} s{sub}"
        assert self.advance_to(entry, sub, total), \
            f"{self.name}: no e{entry} s{sub}b{total}"
        time.sleep(1.0)
        assert self.finish_sub(next_pat), \
            f"{self.name}: no next after e{entry} s{sub}"

    def cursor_pos(self):
        """Last cursor=(x,y) from the port step log. Falls back to
        (7,14): the opening battle's initial cursor (loadOpeningBattle
        setCursor) and the phase-reset cursor, so the first END (before
        any battle key has been pressed, hence no step line yet) still
        has a known starting tile."""
        m = None
        for mm in re.finditer(r"cursor=\((\d+),(\d+)\)", self.text()):
            m = mm
        return (int(m.group(1)), int(m.group(2))) if m else (7, 14)

    def walk_cursor_to(self, tx, ty):
        """Walk the cursor from its logged position to (tx,ty)."""
        pos = self.cursor_pos()
        assert pos, f"{self.name}: no cursor in log"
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

    def start(self):
        sh("pkill -9 -x fd2x86; sleep 1")
        env = dict(os.environ, DISPLAY=":99",
                   PATH="/home/hatch/workspace/tools/xdotool:"
                        "/home/hatch/workspace/tools/imagemagick/bin:"
                        "/home/hatch/workspace/tools/uv/python/"
                        "cpython-3.12-linux-x86_64-gnu/bin:" +
                        os.environ.get("PATH", ""))
        args = ["stdbuf", "-oL", "-eL", "./build/fd2x86",
                "--quit-after-ms", "900000"]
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

    def end_turn(self):
        """END from the map. Task 18: the soldiers act from T1 now,
        so (7,13) can be occupied by a soldier that closed in to
        attack the hero -- try several candidate tiles and verify
        MenuA really opened (a status window means the tile is
        occupied)."""
        for tile in [(7, 13), (6, 13), (9, 13), (7, 12), (6, 12),
                     (9, 12), (8, 13), (10, 13), (7, 15), (8, 15),
                     (6, 15), (9, 15)]:
            self.walk_cursor_to(*tile)
            menu_before = self.count(r"menu A \(empty tile\)")
            st_before = self.count(r"status window \(unit \d+\)")
            key("Return")
            time.sleep(0.5)
            if self.waitfor_new(r"menu A \(empty tile\)", 3, menu_before):
                break
            if self.waitfor_new(r"status window \(unit \d+\)", 2,
                                st_before):
                key("Escape")
                time.sleep(0.5)
                continue
            if self.waitfor_new(r"menu A \(empty tile\)", 2, menu_before):
                break
        else:
            raise AssertionError(f"{self.name}: MenuA never opened")
        key("Down")
        time.sleep(0.3)
        key("Return")  # END confirm
        time.sleep(0.3)
        key("Return")  # YES
        time.sleep(0.5)

    def advance_phase(self):
        """One keypress advances a phase banner (EnemyPhase ->
        PlayerPhase -> Map)."""
        key("Return")
        time.sleep(0.8)

    def hero_attack(self, dest, target):
        """Hero (cursor on hero tile) walks to dest and attacks the
        soldier on target. T17: Return opens UnitTurn (peek); a
        second Return in place opens p2 Case A, while Up enters p1
        (cursor moves up) for a walk to dest, then Return opens
        p2 Case C. Then Up (attack) -> Return (target select) ->
        Return (combat)."""
        hx, hy = self.cursor_pos()  # cursor sits on the hero tile
        key("Return")  # status window (hero)
        assert self.waitfor(r"status window \(unit 0\)", 10), \
            f"{self.name}: no hero status"
        if dest == (hx, hy):
            key("Return")  # UnitTurn peek -> p1 -> p2 case A
            assert self.waitfor(r"p1 Return -> p2", 10), \
                f"{self.name}: no p2 (case A)"
        else:
            key("Up")  # p1 (cursor moves up; walk corrects below)
            assert self.waitfor(r"status Up -> p1", 10), \
                f"{self.name}: no p1"
            self.walk_cursor_to(*dest)
            key("Return")  # walk -> p2
            assert self.waitfor(r"p1 Return -> walk -> p2", 10), \
                f"{self.name}: no p2"
        key("Up")  # attack slot
        time.sleep(0.3)
        key("Return")  # target select
        assert self.waitfor(r"p2 attack -> target select", 10), \
            f"{self.name}: no target select"
        # cursor auto-jumps to targets_[0]; confirm it is on target
        time.sleep(0.5)
        pos = self.cursor_pos()
        assert pos == target, \
            f"{self.name}: target-select cursor {pos} != {target}"
        key("Return")  # combat
        assert self.waitfor(r"combat: unit 0 -> unit", 10), \
            f"{self.name}: no combat"

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        sh("pkill -9 -x fd2x86; sleep 1")


def portrait_match(port_nat, orig_rel, side):
    x0, y0, x1, y1 = REGIONS[side]
    pc = port_nat[y0:y1, x0:x1].astype(int)
    orig = np.asarray(Image.open(VS / orig_rel).convert("RGB"))
    if orig.shape[1] == 1024:
        orig = orig[184:584, 192:832][::2, ::2]
    oc = orig[y0:y1, x0:x1].astype(int)
    return float((pc == oc).all(axis=2).mean())


def frame_match(port_nat, orig_rel):
    """Full-frame match (for the cut-in, which is a full-screen
    image)."""
    ref = np.asarray(Image.open(orig_rel).convert("RGB"))
    return float((port_nat.astype(int) == ref.astype(int)).all(axis=2).mean())


def play_sub_pages(r, entry, sub, total_blocks, orig_map, side_map,
                   prefix):
    """Play one sub to the end, screenshotting + portrait-matching
    every block. For s6 b2 (two pages) the caller handles the extra
    page separately; here one shot per block."""
    matches = {}
    for blk in range(total_blocks):
        assert r.waitfor(
            rf"dialogue entry {entry} sub {sub} block {blk + 1}/"
            rf"{total_blocks}", 20), \
            f"{r.name}: no {prefix} b{blk}"
        time.sleep(1.0)
        nat = shot(r.dir / f"port-{prefix}-b{blk}.png")
        m = portrait_match(nat, orig_map[blk], side_map[blk])
        log(f"{r.name}: {prefix} b{blk} portrait match vs orig = {m:.3f}")
        matches[f"{prefix}b{blk}"] = m
        if blk < total_blocks - 1:
            assert r.advance_to(entry, sub, blk + 2), \
                f"{r.name}: no {prefix} b{blk + 1}"
    return matches


def play_s4_dialogue(r, label):
    """Task 20: play the s4 dialogue (entry 1 sub 4, 2 blocks) in the
    T4 enemy phase, after the ENEMY PHASE banner. Call after the T4
    END confirm; the caller advances the phase afterwards. The s4
    block lives in the keypress handler (like s5): it only fires when
    a key is pressed, so send Return until b0 appears (advance_to
    retries) instead of a bare waitfor."""
    assert r.waitfor(r"s4 story event triggered", 10), \
        f"{label}: no s4 trigger"
    assert r.advance_to(1, 4, 1), f"{label}: no s4 b0"
    assert r.advance_to(1, 4, 2), f"{label}: no s4 b1"
    t0 = time.time()
    while time.time() - t0 < 30:
        if "s4 story event played" in r.text():
            break
        key("Return")
        time.sleep(0.35)
    assert "s4 story event played" in r.text(), f"{label}: no s4 played"
    log(f"{label}: s4 played")


def run_positive():
    r = Run("runA", "opening-s3")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-s3", 10), "no scenario line"
    assert r.waitfor(r"battle HUD shown", 10), "no HUD"
    log("runA: END turn 3 (s3 setup)")
    r.end_turn()
    assert r.waitfor(r"s3 story event triggered", 10), "runA: no s3"
    # advance through s11 b0 + s3 b0-b11 (already verified in task 12;
    # here it is only the setup for the T4 attack).
    assert r.waitfor(r"dialogue entry 1 sub 11 block 1/1", 15), \
        "runA: no s11"
    time.sleep(1.0)
    t0 = time.time()
    while time.time() - t0 < 15:
        if re.search(r"dialogue entry 1 sub 3 block 1/12", r.text()):
            break
        key("Return")
        time.sleep(0.6)
    assert r.waitfor(r"dialogue entry 1 sub 3 block 1/12", 15), \
        "runA: no s3"
    for blk in range(12):
        assert r.waitfor(
            rf"dialogue entry 1 sub 3 block {blk + 1}/12", 20), \
            f"runA: no s3 b{blk}"
        if blk < 11:
            assert r.advance_to(1, 3, blk + 2), f"runA: no s3 b{blk + 1}"
    t0 = time.time()
    while time.time() - t0 < 30:
        if "s3 story event played" in r.text():
            break
        key("Return")
        time.sleep(0.35)
    assert "s3 story event played" in r.text(), "runA: no s3 played"
    log("runA: s3 played, reinforcements spawned")
    r.advance_phase()  # EnemyPhase -> PlayerPhase
    r.advance_phase()  # PlayerPhase -> Map (turn 4)
    assert r.waitfor(r"player-phase -> map \(turn 4\)", 15), "runA: no T4"
    log("runA: T4 reached; hero attacks the (7,11) soldier")
    # hero (7,14) walks to (7,12) and attacks (7,11)
    r.hero_attack((7, 12), (7, 11))
    assert r.waitfor(r"s5 story event triggered", 10), \
        "runA: s5 did not trigger on the T4 attack"
    log("runA: s5 triggered")
    # END T4 (cursor is on the target tile (7,11) after combat)
    r.end_turn()
    assert r.waitfor(r"END YES -> enemy phase", 10), "runA: no T4 END"
    # T4 enemy phase (task 20): s4 plays after the ENEMY PHASE banner
    # (fixed schedule, 2 blocks). Play it through, then advance.
    play_s4_dialogue(r, "runA")
    r.advance_phase()  # EnemyPhase -> PlayerPhase (enemies act)
    r.advance_phase()  # PlayerPhase -> Map (turn 5)
    assert r.waitfor(r"player-phase -> map \(turn 5\)", 20), "runA: no T5"
    log("runA: T5 reached; END T5, s5 must play after the banner")
    r.end_turn()
    assert r.waitfor(r"END YES -> enemy phase", 10), "runA: no T5 END"
    # original: s5 ~4 s after the ENEMY PHASE banner
    time.sleep(4.0)
    key("Return")  # triggers the s5 pending check (no phase advance)
    assert r.waitfor(r"boss cut-in: FDOTHER entry 100", 15), \
        "runA: no boss cut-in"
    time.sleep(0.5)
    nat = shot(r.dir / "port-cutin.png")
    cm = frame_match(nat, CUTIN_REF)
    log(f"runA: cut-in full-frame match vs FDOTHER-100 decode = {cm:.3f}")
    key("space")  # advance the cut-in -> s5 dialogue (lowercase:
    # xdotool keysyms are case-sensitive; "Space" sends nothing)
    assert r.waitfor(r"dialogue entry 1 sub 5 block 1/11", 15), \
        "runA: no s5 dialogue"
    s5_side = {0: "top", 1: "bottom", 2: "bottom", 3: "bottom",
               4: "bottom", 5: "bottom", 6: "top", 7: "bottom",
               8: "bottom", 9: "bottom", 10: "top"}
    matches = play_sub_pages(r, 1, 5, 11, ORIG_S5, s5_side, "s5")
    # finish the last block -> s5 played + s6 armed
    t0 = time.time()
    while time.time() - t0 < 30:
        if "s5 story event played" in r.text():
            break
        key("Return")
        time.sleep(0.35)
    assert "s5 story event played" in r.text(), "runA: no s5 played"
    assert "s6 armed" in r.text(), "runA: s6 not armed"
    log("runA: s5 played, s6 armed")
    # banner again (still EnemyPhase) -> advance to T6
    r.advance_phase()  # EnemyPhase -> PlayerPhase (enemies act)
    r.advance_phase()  # PlayerPhase -> Map (turn 6)
    assert r.waitfor(r"player-phase -> map \(turn 6\)", 20), "runA: no T6"
    log("runA: T6 reached; END T6, s6 must play before the banner")
    r.end_turn()
    assert r.waitfor(r"s6 story event triggered", 10), \
        "runA: s6 did not trigger on the T6 END"
    assert r.waitfor(r"dialogue entry 1 sub 6 block 1/6", 15), \
        "runA: no s6 dialogue"
    # s6: 6 blocks, 7 pages (b2 spans 2 pages). Play block by block;
    # for b2 take a second shot mid-block for the continuation page.
    s6_matches = {}
    for blk in range(6):
        assert r.waitfor(
            rf"dialogue entry 1 sub 6 block {blk + 1}/6", 20), \
            f"runA: no s6 b{blk}"
        time.sleep(1.0)
        nat = shot(r.dir / f"port-s6-b{blk}.png")
        pages = ORIG_S6[blk]
        m = portrait_match(nat, pages[0][1], S6_SIDE[blk])
        log(f"runA: s6 b{blk} portrait match vs orig = {m:.3f}")
        s6_matches[f"s6b{blk}"] = m
        if blk == 2:
            # continuation page: one Return advances within the block
            key("Return")
            time.sleep(1.5)
            nat2 = shot(r.dir / "port-s6-b2-p2.png")
            m2 = portrait_match(nat2, pages[1][1], S6_SIDE[blk])
            log(f"runA: s6 b2 p2 portrait match vs orig = {m2:.3f}")
            s6_matches["s6b2p2"] = m2
        if blk < 5:
            assert r.advance_to(1, 6, blk + 2), f"runA: no s6 b{blk + 1}"
    t0 = time.time()
    while time.time() - t0 < 30:
        if "s6 story event played" in r.text():
            break
        key("Return")
        time.sleep(0.35)
    assert "s6 story event played" in r.text(), "runA: no s6 played"
    log("runA: s6 played")
    matches.update(s6_matches)
    matches["cutin"] = cm
    bad = {k: v for k, v in matches.items() if v < 0.9}
    assert not bad, f"runA: matches below 0.9: {bad}"
    log(f"runA: ALL matches >= 0.9: {matches}")
    r.stop()
    return True


def run_negative():
    r = Run("runB", None)
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"battle HUD shown", 10), "runB: no HUD"
    # END T1-T4 with no attack on a reinforcement soldier (the
    # soldiers stay alive, so s3 never fires and s5 has no target).
    for turn in (1, 2, 3, 4):
        log(f"runB: END turn {turn}")
        r.end_turn()
        assert "s5 story event triggered" not in r.text(), \
            f"runB: s5 fired on turn {turn}!"
        # Task 20: the T4 enemy phase plays s4 (fixed schedule).
        if turn == 4:
            play_s4_dialogue(r, "runB")
        r.advance_phase()
        r.advance_phase()
        assert r.waitfor(rf"player-phase -> map \(turn {turn + 1}\)", 20), \
            f"runB: no turn {turn + 1}"
    # T5: END -> banner -> key must advance the phase directly, with
    # no cut-in and no s5 dialogue.
    log("runB: END turn 5 (no s5 expected)")
    r.end_turn()
    assert r.waitfor(r"END YES -> enemy phase", 10), "runB: no T5 END"
    time.sleep(2.0)
    key("Return")
    time.sleep(1.0)
    assert "boss cut-in" not in r.text(), "runB: cut-in fired!"
    assert "dialogue entry 1 sub 5" not in r.text(), "runB: s5 fired!"
    assert r.waitfor(r"enemy-phase -> player-phase", 10), \
        "runB: phase did not advance past the banner"
    log("runB: no s5 at T5: OK")
    r.advance_phase()  # PlayerPhase -> Map (turn 6)
    assert r.waitfor(r"player-phase -> map \(turn 6\)", 15), "runB: no T6"
    # T6: END -> no s6 must trigger.
    log("runB: END turn 6 (no s6 expected)")
    r.end_turn()
    time.sleep(2.0)
    assert "s6 story event triggered" not in r.text(), "runB: s6 fired!"
    assert "dialogue entry 1 sub 6" not in r.text(), \
        "runB: s6 dialogue fired!"
    log("runB: no s6 at T6: OK")
    r.stop()
    return True


def main():
    RUNLOG.write_text("")
    okA = okB = False
    try:
        okA = run_positive()
    except Exception as e:
        log(f"runA FAILED: {e}")
    try:
        okB = run_negative()
    except Exception as e:
        log(f"runB FAILED: {e}")
    log(f"RESULTS: positive={okA} negative={okB}")
    return 0 if (okA and okB) else 1


if __name__ == "__main__":
    sys.exit(main())
