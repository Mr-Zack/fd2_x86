#!/usr/bin/env python3
"""Task 20: measure the ORIGINAL tile event table (MEMDUMP ground truth).

Questions (fd2 task 20, do not guess):
  1. What is in the tile event table ([0x3a55], 0x8a3 bytes) at battle
     start? Header bytes (esp. +3/+6, the wave schedule written by
     event 30/0x34dd0), and the 2-byte entries at +0x33+2k
     (event_no, unit) per the step handlers 0x190ac/0x13a44.
  2. Which entries map to the dialogue-4 events (ev 1/6/9/23/61/68),
     esp. ev 23 (0x34b9a, plays ID 4 = e1 s4)? Which tile-event-index
     k+1 points at them?
  3. Which map tiles carry a tile-event-index? (0x12e38: index =
     cell byte 2 & 0x1f; only (3,12)->1 and (0,10)->2 are nonzero
     in FDFIELD entry 0.)
  4. Is the loaded table FDFIELD entry 1 (937 bytes) verbatim, or
     something else (buffer is 0x8a3 = 2211 bytes)?

Method: BattleBot.drive_to_battle() (proven), one PTY watcher freeze
at T1; read the table pointer + table + turn/1a8f/unit-table globals
from the dump (DS offsets, u32 LE at data_base+offset). The driver
sends NO keys while a watcher is freezing/dumping. Each dump is
archived immediately.

Usage:
  S1_DOSBOX_BIN=<debug dosbox-x> S1_DOSBOX_PTY=1 DISPLAY=:99 \\
      python3 t20_measure_orig_s4.py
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

OUT = HERE / "t20-orig-s4"
DUMP = Path("/home/hatch/workspace/fd2_x86/MEMDUMP.BIN")
DUMP_JSON = Path(str(DUMP) + ".json")
PY = "/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3"
WATCHER = HERE / "memread_watch_pty.py"

TOOL_PATH = ("/home/hatch/workspace/tools/xdotool:"
             "/home/hatch/workspace/tools/imagemagick/bin:"
             "/home/hatch/workspace/tools/uv/python/"
             "cpython-3.12-linux-x86_64-gnu/bin:" +
             os.environ.get("PATH", ""))

# DS offsets (u32 LE at data_base+offset unless noted).
OFF = {"tileEventTable": 0x3a55, "turn": 0x3bef, "pendingEvent": 0x1a8f,
       "unitTable": 0x3a45, "unitCount": 0x3beb, "mapPtr": 0x3a51,
       "mapW": 0x3ac1, "mapH": 0x3ac5, "battleEnd": 0x3ecc}

TABLE_LEN = 0x8A3  # malloc size at 0x10186
ID4_EVENTS = {1, 6, 9, 23, 61, 68}   # events playing dialogue ID 4
KEY_EVENTS = {22: "0x34b6f (ID 3)", 23: "0x34b9a (ID 4+5)",
              30: "0x34dd0 (sched+ID 2,3)"}


def log(msg):
    print(f"[t20] {msg}", flush=True)


def u32(data, base, off):
    return struct.unpack_from("<I", data, base + off)[0]


def decode_table(data, data_base):
    p55 = u32(data, data_base, OFF["tileEventTable"])
    table = data[p55:p55 + TABLE_LEN]
    log(f"tileEventTable ptr=0x{p55:x} len={len(table)}")
    log(f"header[0:0x33] = {table[:0x33].hex()}")
    log(f"header bytes: [3]={table[3]} [6]={table[6]} "
        f"[0]={table[0]} [1]={table[1]} [2]={table[2]}")
    nentries = (len(table) - 0x33) // 2
    log(f"entries (2-byte) from +0x33: {nentries}")
    hits = []
    for k in range(nentries):
        ev, un = table[0x33 + 2 * k], table[0x33 + 2 * k + 1]
        if ev == 0xff:
            continue
        rec = {"tile_event_idx": k + 1, "event_no": ev, "unit": un}
        hits.append(rec)
        tag = ""
        if ev in ID4_EVENTS:
            tag = " <-- PLAYS DIALOGUE 4"
        if ev in KEY_EVENTS:
            tag += f" <-- {KEY_EVENTS[ev]}"
        log(f"  idx {k+1}: event_no={ev} unit={un}{tag}")
    return {"ptr": p55, "header": table[:0x33].hex(),
            "nonempty_entries": hits}


def decode_grid(data, data_base):
    pmap = u32(data, data_base, OFF["mapPtr"])
    w = u32(data, data_base, OFF["mapW"])
    h = u32(data, data_base, OFF["mapH"])
    log(f"mapPtr=0x{pmap:x} w={w} h={h}")
    tiles = []
    for i in range(w * h):
        cell = struct.unpack_from("<I", data, pmap + 4 + 4 * i)[0]
        evidx = (cell >> 16) & 0x1f
        if evidx:
            x, y = i % w, i // w
            tiles.append({"tile": (x, y), "cell": f"0x{cell:08x}",
                          "event_idx": evidx})
            log(f"  tile ({x},{y}): cell=0x{cell:08x} event_idx={evidx}")
    return {"ptr": pmap, "w": w, "h": h, "event_tiles": tiles}


def run_watcher(step):
    trig = f"s{step}-ready.txt"
    tpath = OUT / trig
    if tpath.exists():
        tpath.unlink()
    if DUMP_JSON.exists():
        DUMP_JSON.unlink()
    env = dict(os.environ, DISPLAY=":99", PATH=TOOL_PATH)
    wlog = open(OUT / f"watcher-s{step}.log", "w")
    proc = subprocess.Popen(
        [PY, str(WATCHER), "--battle-dir", "t20-orig-s4",
         "--trigger", trig, "--wait-after-banner", "1"],
        stdout=wlog, stderr=subprocess.STDOUT, env=env)
    log(f"watcher s{step} started pid={proc.pid}, trigger={trig}")
    time.sleep(2)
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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Archive any stale dump first (never delete).
    prev = OUT / "prev-memdump"
    prev.mkdir(parents=True, exist_ok=True)
    for src in (DUMP, DUMP_JSON):
        if src.exists():
            shutil.copy2(src, prev / src.name)
            log(f"archived stale {src.name} to prev-memdump/")
    bb = BattleBot(str(OUT))
    ok = bb.drive_to_battle()
    log(f"drive_to_battle -> {ok}")
    if not ok:
        bb.bot.stop()
        return 1
    proc, tpath = run_watcher(0)
    tpath.write_text("ready\n")
    log("s0 trigger written")
    if not wait_dump(0):
        proc.terminate()
        bb.bot.stop()
        return 2
    time.sleep(2)
    d = OUT / "step0"
    d.mkdir(parents=True, exist_ok=True)
    for src in (DUMP, DUMP_JSON):
        if src.exists():
            shutil.copy2(src, d / src.name)
    info = json.loads((d / DUMP_JSON.name).read_text())
    data = (d / DUMP.name).read_bytes()
    base = info["data_base"]
    log(f"data_base=0x{base:x} problems={info.get('validation_problems')}")
    rec = {"turn": u32(data, base, OFF["turn"]),
           "pendingEvent": u32(data, base, OFF["pendingEvent"]),
           "battleEnd": u32(data, base, OFF["battleEnd"]),
           "unitCount": u32(data, base, OFF["unitCount"]),
           "unitTablePtr": u32(data, base, OFF["unitTable"]),
           "validation_problems": info.get("validation_problems")}
    log(f"turn={rec['turn']} pendingEvent(1a8f)=0x{rec['pendingEvent']:x} "
        f"battleEnd(3ecc)={rec['battleEnd']} unitCount={rec['unitCount']} "
        f"unitTable=0x{rec['unitTablePtr']:x}")
    rec["tileEventTable"] = decode_table(data, base)
    rec["grid"] = decode_grid(data, base)
    # Compare the loaded table against FDFIELD entry 1 (static).
    dat = Path("/home/hatch/workspace/fd2_x86/data/FDFIELD.DAT").read_bytes()
    first = struct.unpack_from("<I", dat, 6)[0]
    n = (first - 6) // 4
    offs = struct.unpack_from(f"<{n+1}I", dat, 6)
    e1 = dat[offs[1]:offs[2]]
    p55 = rec["tileEventTable"]["ptr"]
    loaded = data[p55:p55 + TABLE_LEN]
    rec["fdfield_entry1_len"] = len(e1)
    rec["loaded_eq_entry1_prefix"] = loaded[:len(e1)] == e1
    rec["loaded_eq_entry1_anywhere"] = e1 in data
    log(f"FDFIELD entry1 len={len(e1)}; loaded table == entry1 prefix: "
        f"{rec['loaded_eq_entry1_prefix']}; entry1 found anywhere in "
        f"dump: {rec['loaded_eq_entry1_anywhere']}")
    (OUT / "t20-table.json").write_text(json.dumps(rec, indent=1))
    log("t20-table.json written")
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        proc.kill()
    log(f"watcher s0 exit={proc.returncode}")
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
