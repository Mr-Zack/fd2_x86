#!/usr/bin/env python3
"""Task 18 investigation: measure the ORIGINAL opening-battle unit table
at turns 1/2/3 (MEMDUMP via the PTY watcher) and test whether the
(10,15) cls-9 friendly is player-controllable.

Questions (fd2 task 18, do not guess):
  1. Do the 4 north soldiers (1,4)/(2,2)/(4,2)/(6,1) act from T1?
     (T2/T3 dumps: did their tiles change? is the acted flag set?)
  2. (3,18) and (4,23): identity/action. (4,23) is disappeared=True
     at T1 -- does it appear later?
  3. Is (10,15) cls 9 player-controllable? (Space on it at the end:
     unit turn = status window + move-range blob; NPC = independent
     status window, no blob.)

Method: BattleBot.drive_to_battle() (proven), then no-move ENDs via
BattleBot.end_turn() (proven S1 code) + wait_enemy_phase, with one
watcher run per turn. The driver sends NO keys while a watcher is
freezing/dumping. Each dump is copied aside immediately (the watcher
overwrites ~/workspace/fd2_x86/MEMDUMP.BIN(.json) every run).

Usage:
  S1_DOSBOX_BIN=<debug dosbox-x> S1_DOSBOX_PTY=1 DISPLAY=:99 \
      python3 t18_measure_orig_north.py
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from s1_battle import BattleBot  # noqa: E402

OUT = HERE / "t18-orig-north"
DUMP = Path("/home/hatch/workspace/fd2_x86/MEMDUMP.BIN")
DUMP_JSON = Path(str(DUMP) + ".json")
PY = "/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3"
WATCHER = HERE / "memread_watch_pty.py"

# T1 tiles from T17-COMBAT-STATS.md (the measured turn-1 table).
T1_TILES = {
    (7, 14), (10, 15), (8, 16), (11, 17),
    (1, 4), (2, 2), (4, 2), (6, 1),
    (3, 18), (4, 23), (2, 18), (5, 19),
}

TOOL_PATH = ("/home/hatch/workspace/tools/xdotool:"
             "/home/hatch/workspace/tools/imagemagick/bin:"
             "/home/hatch/workspace/tools/uv/python/"
             "cpython-3.12-linux-x86_64-gnu/bin:" +
             os.environ.get("PATH", ""))


def log(msg):
    print(f"[t18] {msg}", flush=True)


def run_watcher(turn):
    """Start one watcher run; returns the Popen object. The caller
    writes the trigger, then waits for the dump json."""
    trig = f"t{turn}-ready.txt"
    tpath = OUT / trig
    if tpath.exists():
        tpath.unlink()
    if DUMP_JSON.exists():
        DUMP_JSON.unlink()
    env = dict(os.environ, DISPLAY=":99", PATH=TOOL_PATH)
    wlog = open(OUT / f"watcher-t{turn}.log", "w")
    proc = subprocess.Popen(
        [PY, str(WATCHER), "--battle-dir", "t18-orig-north",
         "--trigger", trig, "--wait-after-banner", "2"],
        stdout=wlog, stderr=subprocess.STDOUT, env=env)
    log(f"watcher t{turn} started pid={proc.pid}, trigger={trig}")
    time.sleep(2)  # let it start watching before the trigger appears
    return proc, tpath


def wait_dump(turn, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if DUMP_JSON.exists():
            log(f"t{turn} dump json seen after {time.time() - t0:.1f}s")
            return True
        time.sleep(2)
    log(f"t{turn} TIMEOUT waiting for MEMDUMP.BIN.json")
    return False


def archive_dump(turn):
    d = OUT / f"turn{turn}"
    d.mkdir(parents=True, exist_ok=True)
    for src in (DUMP, DUMP_JSON):
        if src.exists():
            shutil.copy2(src, d / src.name)
    data = json.loads((d / DUMP_JSON.name).read_text())
    log(f"t{turn} archived: count={data['count']} turn={data['turn']} "
        f"scene={data['scene']}")
    for u in data["units"]:
        log(f"  unit {u['i']:2d}: tile=({u['x']:2d},{u['y']:2d}) "
            f"disappeared={bool(u['flags'] & 1)} "
            f"acted={bool(u['flags'] & 0x80)} fac={u['faction']} "
            f"cls={u['cls']} HP={u['hp']}/{u['maxhp']}")
    return data


def dump_turn(bb, turn, occupied):
    """Freeze+dump at the current player phase. `occupied` is only
    used by the caller for the NEXT end_turn, not here."""
    proc, tpath = run_watcher(turn)
    tpath.write_text("ready\n")
    log(f"t{turn} trigger written")
    ok = wait_dump(turn)
    time.sleep(2)  # let the watcher finish writing/returning
    if not ok:
        proc.terminate()
        return None
    data = archive_dump(turn)
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
    log(f"watcher t{turn} exit={proc.returncode}")
    return data


def test_cls9_controllable(bb):
    """Move the map cursor to (10,15) and press Space. A
    player-controllable unit opens the unit turn (status window +
    move-range blob); an NPC opens the independent status window
    (no blob). Captures frames for offline analysis."""
    log("cls-9 controllability test: moving cursor to (10,15)")
    fr = bb.grab()
    cur = bb.cursor_tile(fr)
    log(f"  cursor starts at {cur}")
    if cur is None:
        cur = bb.recover_cursor()
        log(f"  cursor recovered at {cur}")
    if cur is None:
        log("  FAIL: no cursor for the cls-9 test")
        return False
    # Walk the cursor: Right/Left then Up/Down, one tile per key.
    for _ in range(10):
        if cur == (10, 15):
            break
        if cur[0] < 10:
            bb.bot.key("Right", 0.6)
        elif cur[0] > 10:
            bb.bot.key("Left", 0.6)
        elif cur[1] < 15:
            bb.bot.key("Down", 0.6)
        else:
            bb.bot.key("Up", 0.6)
        fr = bb.grab()
        ncur = bb.cursor_tile(fr)
        if ncur is not None:
            cur = ncur
    log(f"  cursor now at {cur}")
    bb.grab("cls9-before-space.png")
    bb.bot.key("space", 1.0)
    time.sleep(1.0)
    fr = bb.grab("cls9-after-space.png")
    st = bb.state(fr)
    log(f"  after Space on (10,15): state={st}")
    time.sleep(1.0)
    fr2 = bb.grab("cls9-after-space-2.png")
    log(f"  1s later: state={bb.state(fr2)}")
    bb.bot.key("Escape", 1.0)
    time.sleep(1.0)
    fr3 = bb.grab("cls9-after-escape.png")
    log(f"  after Escape: state={bb.state(fr3)}")
    return True


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bb = BattleBot(str(OUT))
    ok = bb.drive_to_battle()
    log(f"drive_to_battle -> {ok}")
    if not ok:
        bb.bot.stop()
        return 1
    # T1 dump (baseline for this run).
    data1 = dump_turn(bb, 1, T1_TILES)
    if data1 is None:
        bb.bot.stop()
        return 2
    # T1 END -> T2 player phase, then T2 dump.
    if not bb.end_turn(T1_TILES):
        log("T1 end_turn FAILED (enemy phase did not resume?)")
        bb.bot.stop()
        return 3
    bb.turn += 1
    log(f"now turn {bb.turn} (player phase)")
    data2 = dump_turn(bb, 2, None)
    if data2 is None:
        bb.bot.stop()
        return 4
    tiles2 = {(u["x"], u["y"]) for u in data2["units"]}
    # T2 END -> T3 player phase, then T3 dump.
    if not bb.end_turn(tiles2):
        log("T2 end_turn FAILED")
        bb.bot.stop()
        return 5
    bb.turn += 1
    log(f"now turn {bb.turn} (player phase)")
    data3 = dump_turn(bb, 3, None)
    if data3 is None:
        bb.bot.stop()
        return 6
    # Controllability test last (sends keys; table dumps are done).
    test_cls9_controllable(bb)
    bb.bot.stop()
    bridge = bb.bot.pty_bridge
    if bridge is not None and bridge.poll() is None:
        log(f"terminating pty bridge pid {bridge.pid}")
        bridge.terminate()
        try:
            bridge.wait(timeout=10)
        except Exception:
            bridge.kill()
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
