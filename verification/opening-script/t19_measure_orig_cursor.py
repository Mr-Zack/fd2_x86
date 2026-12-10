#!/usr/bin/env python3
"""Task 19: measure the ORIGINAL p1 cursor/camera move rules (MEMDUMP ground truth).

Questions (fd2 task 19, do not guess):
  1. Up from (4,14) with camera (0,312): does the cursor move to (4,13)?
     Does the camera stay at (0,312) or scroll to (0,288)?
     (Earlier note in t17_measure_orig_path.py says the ring stayed at
     (4,14) -- but REA's four step functions (0x11b48/9b/c59/bfa) have
     NO no-move path except the map edge, so re-measure with ground
     truth instead of trusting the ring template.)
  2. Same question at the other three edges (Down/Right/Left): where
     does the camera start scrolling, and where does it stop?
  3. Exact scroll band (screen row/col) in the original's terms.

Method: BattleBot.drive_to_battle() (proven), hero UnitTurn (Space),
cursor moves in p1 (unlimited range), one PTY watcher freeze per
checkpoint; read cursor/screen/camera globals from the dump
(DS offsets 0x3ab1/0x3ab5/0x3ab9/0x3abd/0x3aa9/0x3aad, u32 LE at
data_base+offset). The driver sends NO keys while a watcher is
freezing/dumping. Each dump is archived immediately.

Usage:
  S1_DOSBOX_BIN=<debug dosbox-x> S1_DOSBOX_PTY=1 DISPLAY=:99 \\
      python3 t19_measure_orig_cursor.py
"""
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from s1_battle import BattleBot  # noqa: E402

OUT = HERE / "t19-orig-cursor"
DUMP = Path("/home/hatch/workspace/fd2_x86/MEMDUMP.BIN")
DUMP_JSON = Path(str(DUMP) + ".json")
PY = "/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3"
WATCHER = HERE / "memread_watch_pty.py"

TOOL_PATH = ("/home/hatch/workspace/tools/xdotool:"
             "/home/hatch/workspace/tools/imagemagick/bin:"
             "/home/hatch/workspace/tools/uv/python/"
             "cpython-3.12-linux-x86_64-gnu/bin:" +
             os.environ.get("PATH", ""))

# DS offsets of the cursor/camera globals (from the step functions
# 0x11b48/0x11b9b/0x11c59/0x11bfa and the init at 0x103e8-0x10415).
OFF = {"cursorX": 0x3ab1, "cursorY": 0x3ab5,
       "screenCol": 0x3ab9, "screenRow": 0x3abd,
       "cameraX": 0x3aa9, "cameraY": 0x3aad}

RESULTS = []


def log(msg):
    print(f"[t19] {msg}", flush=True)


def read_globals(dump_bin, data_base):
    data = dump_bin.read_bytes()
    out = {}
    for name, off in OFF.items():
        out[name] = struct.unpack_from("<I", data, data_base + off)[0]
    return out


def run_watcher(step):
    """Start one watcher run; returns the Popen object. The caller
    writes the trigger, then waits for the dump json."""
    trig = f"s{step}-ready.txt"
    tpath = OUT / trig
    if tpath.exists():
        tpath.unlink()
    if DUMP_JSON.exists():
        DUMP_JSON.unlink()
    env = dict(os.environ, DISPLAY=":99", PATH=TOOL_PATH)
    wlog = open(OUT / f"watcher-s{step}.log", "w")
    proc = subprocess.Popen(
        [PY, str(WATCHER), "--battle-dir", "t19-orig-cursor",
         "--trigger", trig, "--wait-after-banner", "1"],
        stdout=wlog, stderr=subprocess.STDOUT, env=env)
    log(f"watcher s{step} started pid={proc.pid}, trigger={trig}")
    time.sleep(2)  # let it start watching before the trigger appears
    return proc, tpath


def wait_dump(step, timeout=240):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if DUMP_JSON.exists():
            log(f"s{step} dump json seen after {time.time() - t0:.1f}s")
            return True
        time.sleep(2)
    log(f"s{step} TIMEOUT waiting for MEMDUMP.BIN.json")
    return False


def checkpoint(bb, step, note):
    """Freeze+dump now; read the cursor/camera globals; archive."""
    fr = bb.grab(f"step{step}.png")
    cur = bb.cursor_tile(fr)
    log(f"s{step} [{note}]: frame cursor={cur}")
    proc, tpath = run_watcher(step)
    tpath.write_text("ready\n")
    log(f"s{step} trigger written")
    ok = wait_dump(step)
    time.sleep(2)  # let the watcher finish writing/returning
    if not ok:
        proc.terminate()
        return None
    d = OUT / f"step{step}"
    d.mkdir(parents=True, exist_ok=True)
    for src in (DUMP, DUMP_JSON):
        if src.exists():
            shutil.copy2(src, d / src.name)
    info = json.loads((d / DUMP_JSON.name).read_text())
    g = read_globals(d / DUMP.name, info["data_base"])
    g["camera_px"] = (g["cameraX"] * 24, g["cameraY"] * 24)
    rec = {"step": step, "note": note, "frame_cursor": cur,
           "globals": g, "validation_problems": info.get("validation_problems")}
    RESULTS.append(rec)
    log(f"s{step} [{note}]: cursor=({g['cursorX']},{g['cursorY']}) "
        f"screen=({g['screenCol']},{g['screenRow']}) "
        f"camera_tiles=({g['cameraX']},{g['cameraY']}) "
        f"camera_px={g['camera_px']} "
        f"problems={info.get('validation_problems')}")
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
    log(f"watcher s{step} exit={proc.returncode}")
    return g


def keys(bb, key, n=1, wait=0.6):
    for _ in range(n):
        bb.bot.key(key, wait)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bb = BattleBot(str(OUT))
    ok = bb.drive_to_battle()
    log(f"drive_to_battle -> {ok}")
    if not ok:
        bb.bot.stop()
        return 1
    # S0: baseline, T1 player phase, cursor should be on the hero.
    g0 = checkpoint(bb, 0, "T1 baseline (map state)")
    if g0 is None:
        bb.bot.stop()
        return 2
    # Open the hero UnitTurn (Space on the hero at (7,14)).
    bb.bot.key("space", 1.0)
    time.sleep(1.0)
    fr = bb.grab("after-space.png")
    log(f"after Space on hero: state={bb.state(fr)}")
    # S1: Left x3 -> (4,14).
    keys(bb, "Left", 3)
    g1 = checkpoint(bb, 1, "Left x3 -> (4,14)")
    if g1 is None:
        bb.bot.stop()
        return 3
    # S2: Up once -- THE reported anomaly.
    keys(bb, "Up", 1)
    g2 = checkpoint(bb, 2, "Up x1 from (4,14)")
    if g2 is None:
        bb.bot.stop()
        return 4
    # S3: Up again.
    keys(bb, "Up", 1)
    g3 = checkpoint(bb, 3, "Up x2 from (4,14)")
    if g3 is None:
        bb.bot.stop()
        return 5
    # S4: Down x2 -- back toward (4,14).
    keys(bb, "Down", 2)
    g4 = checkpoint(bb, 4, "Down x2 (back)")
    if g4 is None:
        bb.bot.stop()
        return 6
    # S5: Right x7 -> (11,14) (right band edge).
    keys(bb, "Right", 7)
    g5 = checkpoint(bb, 5, "Right x7 -> (11,14)")
    if g5 is None:
        bb.bot.stop()
        return 7
    # S6: Right x2 -> (13,14).
    keys(bb, "Right", 2)
    g6 = checkpoint(bb, 6, "Right x2 -> (13,14)")
    if g6 is None:
        bb.bot.stop()
        return 8
    # S7: Left x13 -> (0,14) (left band edge + camera return).
    keys(bb, "Left", 13)
    g7 = checkpoint(bb, 7, "Left x13 -> (0,14)")
    if g7 is None:
        bb.bot.stop()
        return 9
    # S8: Down x9 -> (0,23) (bottom edge).
    keys(bb, "Down", 9)
    g8 = checkpoint(bb, 8, "Down x9 -> (0,23)")
    if g8 is None:
        bb.bot.stop()
        return 10
    # S9: Up x23 -> (0,0) (top edge).
    keys(bb, "Up", 23)
    g9 = checkpoint(bb, 9, "Up x23 -> (0,0)")
    if g9 is None:
        bb.bot.stop()
        return 11
    (OUT / "steps.json").write_text(json.dumps(RESULTS, indent=1))
    log("steps.json written")
    for r in RESULTS:
        g = r["globals"]
        log(f"  s{r['step']} {r['note']}: cursor=({g['cursorX']},{g['cursorY']}) "
            f"screen=({g['screenCol']},{g['screenRow']}) "
            f"camera_px={g['camera_px']}")
    bb.bot.key("Escape", 1.0)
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
