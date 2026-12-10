#!/usr/bin/env python3
"""fd2-4 task 12 verification: s3 reinforcement event in the port.

Two runs (both drive the real opening chain to the battle):
  A (positive): --battle-scenario opening-s3 (turn 3, 3 original
     soldiers dead). END turn 3 -> s11 b0 + s3 b0-b11 must play, then
     4 new soldiers + father/son NPCs spawn at the original's tiles.
  B (negative): no scenario; END turns 1-3 with the soldiers alive.
     No s3 dialogue must play at the T3 END.

Checks per run: trigger log line, dialogue block log lines (DATO per
block), portrait-region match vs the original battle-11 frames, spawn
unit dump vs the original's T4-start events.log, and post-dialogue
map screenshots at the spawn tiles.

Outputs: t12-port-s3/{runA,runB}/ + t12-port-s3-run.log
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
OUT = VS / "t12-port-s3"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t12-port-s3-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()

# original battle-11 frames for the s11/s3 pages (portrait + text check)
ORIG_S11 = "s1-battle11/dlg-126-dialogue_top.png"
ORIG_S3 = {  # block -> original frame (battle 11 dlg-127..139)
    0: "s1-battle11/dlg-127-dialogue_top.png",
    1: "s1-battle11/dlg-128-dialogue_top.png",
    2: "s1-battle11/dlg-129-dialogue_top.png",
    3: "s1-battle11/dlg-131-dialogue_top.png",
    4: "s1-battle11/dlg-132-dialogue_top.png",
    5: "s1-battle11/dlg-133-dialogue_bottom.png",
    6: "s1-battle11/dlg-134-dialogue_top.png",
    7: "s1-battle11/dlg-135-dialogue_bottom.png",
    8: "s1-battle11/dlg-136-dialogue_bottom.png",
    9: "s1-battle11/dlg-137-dialogue_bottom.png",
    10: "s1-battle11/dlg-138-dialogue_bottom.png",
    11: "s1-battle11/dlg-139-dialogue_top.png",
}
REGIONS = {"top": (232, 5, 312, 85), "bottom": (8, 115, 88, 195)}
# expected spawn state (original T4 start, battle 11 events.log)
EXPECT_UNITS = {(6, 10), (6, 11), (7, 11), (8, 11)}
EXPECT_NPC = {"father": (11, 12), "son": (11, 13)}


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
        """Press Return until 'block target/' appears in the log.
        1.0 s between presses (t8 lesson: a block can need 2 presses
        -- one to finish typing, one to advance -- and a faster
        cadence sends the finishing Return before the typewriter is
        done)."""
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(rf"dialogue entry {entry} sub {sub} block "
                         rf"{target}/", self.text()):
                return True
            key("Return")
            time.sleep(1.0)
        return False

    def finish_sub(self, next_pat, timeout=40):
        """Press Return until next_pat appears in the log (the last
        block can need several Returns: pause resume + finish typing
        + advance). Returns True on success."""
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
        time.sleep(1.0)  # let the typewriter finish the last block
        assert self.finish_sub(next_pat), \
            f"{self.name}: no next after e{entry} s{sub}"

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
        # hall e33 s0 (port 6 blocks), stairs, e33 s1 (13), fade,
        # wild e33 s2-s5, forest A e32 s0-s2, forest C s3, forest B s4-s9,
        # night walk, e1 s0-s2 -> battle.
        assert self.waitfor(r"dialogue entry 33 sub 0 block 1/6", 20)
        # t8 pattern: reach the last block WITHOUT the trailing Return
        # (a Return during the stairs walk SKIPS it).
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
        # night walk runs scripted (~7.5 s) between s9 and e1 s0;
        # Returns during it are ignored, so finish_sub is safe.
        self.advance_sub(32, 9, r"dialogue entry 1 sub 0 block 1/")
        for sub in [0, 1]:
            self.advance_sub(
                1, sub, rf"dialogue entry 1 sub {sub + 1} block 1/")
        self.advance_sub(1, 2, r"opening battle loaded")
        log(f"{self.name}: battle loaded")
        time.sleep(2.5)  # HUD cut-in delay

    def cursor_pos(self):
        m = None
        for mm in re.finditer(r"cursor=\((\d+),(\d+)\)", self.text()):
            m = mm
        return (int(m.group(1)), int(m.group(2))) if m else (7, 14)

    def walk_cursor_to(self, tx, ty):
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

    def end_turn(self):
        """END the current turn from the map. Task 18: the soldiers
        act from T1 now, so (7,13) can be occupied by a soldier
        that closed in to attack the hero -- try several candidate
        tiles and verify MenuA really opened (a status window
        means the tile is occupied)."""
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


def run_positive():
    r = Run("runA", "opening-s3")
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"scenario opening-s3", 10), "no scenario line"
    assert r.waitfor(r"battle HUD shown", 10), "no HUD"
    log("runA: END turn 3")
    r.end_turn()
    # s11 b0 (1 page, top) then s3 b0-b11 (12 blocks)
    assert r.waitfor(r"s3 story event triggered", 10), \
        "runA: trigger did not fire"
    assert r.waitfor(r"dialogue entry 1 sub 11 block 1/1", 15), \
        "runA: no s11"
    time.sleep(1.0)
    nat = shot(r.dir / "port-s11-b0.png")
    m = portrait_match(nat, ORIG_S11, "top")
    log(f"runA: s11 b0 portrait match vs orig dlg-126 = {m:.3f}")
    # Finish s11 b0 (one Return to advance past the last block),
    # looping until s3 block 1 appears -- s11 sits on its only block
    # until a Return advances it.
    t0 = time.time()
    while time.time() - t0 < 15:
        if re.search(r"dialogue entry 1 sub 3 block 1/12", r.text()):
            break
        key("Return")
        time.sleep(0.6)
    assert r.waitfor(r"dialogue entry 1 sub 3 block 1/12", 15), \
        "runA: no s3"
    matches = {"s11": m}
    for blk in range(12):
        assert r.waitfor(
            rf"dialogue entry 1 sub 3 block {blk + 1}/12", 20), \
            f"runA: no s3 b{blk}"
        time.sleep(1.0)  # let the typewriter settle
        nat = shot(r.dir / f"port-s3-b{blk}.png")
        side = "bottom" if blk in (5, 7, 8, 9, 10) else "top"
        m = portrait_match(nat, ORIG_S3[blk], side)
        log(f"runA: s3 b{blk} portrait match vs orig = {m:.3f}")
        matches[f"s3b{blk}"] = m
        if blk < 11:
            assert r.advance_to(1, 3, blk + 2), f"runA: no s3 b{blk + 1}"
    # finish the last block -> spawn
    t0 = time.time()
    while time.time() - t0 < 30:
        if "s3 story event played" in r.text():
            break
        key("Return")
        time.sleep(0.35)
    assert "s3 story event played" in r.text(), "runA: no event-played"
    assert "s3 reinforcements spawned" in r.text(), "runA: no spawn"
    # spawn unit dump vs the original's T4-start tiles
    dump = re.findall(
        r"s3 spawn unit: saveIdx=(\d+) enemy=(\d+) \((\d+),(\d+)\) "
        r"hp=(\d+) icon=(\d+) acted=(\d+)", r.text())
    log(f"runA: spawn dump rows: {len(dump)}")
    enemies = {(int(x), int(y)) for _, e, x, y, _, _, _ in dump
               if e == "1"}
    assert EXPECT_UNITS <= enemies, \
        f"runA: new-soldier tiles missing: {EXPECT_UNITS - enemies}"
    # new soldiers must be acted=true (they skip the T3 enemy phase)
    new_s = [(int(x), int(y), int(a)) for _, e, x, y, _, _, a in dump
             if e == "1" and (int(x), int(y)) in EXPECT_UNITS]
    assert all(a == 1 for _, _, a in new_s), f"runA: new soldiers acted!=1: {new_s}"
    log(f"runA: new soldiers at {sorted(EXPECT_UNITS)}, acted=1: OK")
    # advance through the enemy phase to T4, then screenshot the
    # spawn tiles (cursor moves; camera follows). Two keypresses:
    # EnemyPhase -> PlayerPhase -> Map (turn 4).
    r.advance_phase()  # EnemyPhase -> PlayerPhase (enemies move)
    r.advance_phase()  # PlayerPhase -> Map (turn 4)
    assert r.waitfor(r"player-phase -> map \(turn 4\)", 15), \
        "runA: no T4"
    log("runA: T4 reached")
    # verify the new soldiers did not move during the T3 enemy phase:
    # move the cursor to each spawn tile and screenshot.
    # cursor is on the hero (7,14) after the T4 reset.
    for (tx, ty) in [(6, 10), (11, 12), (11, 13)]:
        # walk the cursor: Up/Down/Left/Right from (7,14)
        cx, cy = 7, 14
        while cy > ty:
            key("Up"); cy -= 1; time.sleep(0.25)
        while cy < ty:
            key("Down"); cy += 1; time.sleep(0.25)
        while cx > tx:
            key("Left"); cx -= 1; time.sleep(0.25)
        while cx < tx:
            key("Right"); cx += 1; time.sleep(0.25)
        time.sleep(0.8)
        shot(r.dir / f"port-t4-tile-{tx}-{ty}.png")
        log(f"runA: shot T4 tile ({tx},{ty})")
    # portrait matches must all clear 0.9
    bad = {k: v for k, v in matches.items() if v < 0.9}
    assert not bad, f"runA: portrait matches below 0.9: {bad}"
    log(f"runA: ALL portrait matches >= 0.9: {matches}")
    r.stop()
    return True


def run_negative():
    r = Run("runB", None)
    r.start()
    r.drive_opening_chain()
    assert r.waitfor(r"battle HUD shown", 10), "runB: no HUD"
    # END turns 1, 2, 3 with the soldiers alive; no s3 must fire.
    for turn in (1, 2, 3):
        log(f"runB: END turn {turn}")
        r.end_turn()
        assert "s3 story event triggered" not in r.text(), \
            f"runB: s3 fired on turn {turn} with soldiers alive!"
        r.advance_phase()  # EnemyPhase -> PlayerPhase
        r.advance_phase()  # PlayerPhase -> Map (next turn)
        assert r.waitfor(rf"player-phase -> map \(turn {turn + 1}\)", 15), \
            f"runB: no turn {turn + 1}"
    assert "s3 story event triggered" not in r.text(), \
        "runB: s3 fired with soldiers alive!"
    assert "s3 reinforcements spawned" not in r.text(), \
        "runB: spawn happened with soldiers alive!"
    log("runB: no s3 trigger with soldiers alive: OK")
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
