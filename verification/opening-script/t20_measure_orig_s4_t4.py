#!/usr/bin/env python3
"""Task 20: measure the ORIGINAL s4 event (ev1) effects at T4.

Questions (fd2 task 20, do not guess):
  1. After the T4 ENEMY PHASE banner, when s4 (ev1, 0x3460b) runs,
     what is the camera (135dd(11,16) predicts tile (11,16)) and
     where do the SE-wave soldiers (group 4, 32999(4)) actually
     spawn? The port's task-14 tiles (13,19)/(14,18)/(16,18)/
     (17,18) were read at T5 start (post-move); the s4 dialogue
     frames (battle 49 dlg-147/148) show SE soldiers visible BELOW
     the dialogue box, which the port tiles would hide behind it.
  2. Does 1366a(3) move any unit (static read says it only writes
     unit+3, cleared by 134e4 before the dialogue; verify no x/y
     change)?
  3. Confirm the schedule record (turn 4, event 1, phase 0) is
     still (4,1,0) at T4 (i.e. ev30 never rewrote it).

Method: subclass BattleBot, override wait_enemy_phase to intercept
only turn 4: poll WITHOUT draining; on the first dialogue after
the ENEMY PHASE banner (that is s4), write the watcher trigger and
freeze mid-dialogue via the PTY watcher (the dialogue waits for a
key, so the freeze window is safe). Decode camera/cursor/turn/
units/schedule from the dump. Turns 1-3 run the stock bot.

Usage:
  S1_DOSBOX_BIN=<debug dosbox-x> S1_DOSBOX_PTY=1 DISPLAY=:99 \\
      python3 t20_measure_orig_s4_t4.py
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
from s1_state import banner_kind  # noqa: E402

OUT = HERE / "t20-orig-s4-t4"
DUMP = Path("/home/hatch/workspace/fd2_x86/MEMDUMP.BIN")
DUMP_JSON = Path(str(DUMP) + ".json")
PY = "/home/hatch/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3"
WATCHER = HERE / "memread_watch_pty.py"

TOOL_PATH = ("/home/hatch/workspace/tools/xdotool:"
             "/home/hatch/workspace/tools/imagemagick/bin:"
             "/home/hatch/workspace/tools/uv/python/"
             "cpython-3.12-linux-x86_64-gnu/bin:" +
             os.environ.get("PATH", ""))

# DS offsets (u32 LE at data_base+offset).
OFF = {"tileEventTable": 0x3a55, "turn": 0x3bef, "pendingEvent": 0x1a8f,
       "unitTable": 0x3a45, "unitCount": 0x3beb, "mapPtr": 0x3a51,
       "battleEnd": 0x3ecc, "camX": 0x3aa9, "camY": 0x3aad,
       "curX": 0x3ab1, "curY": 0x3ab5}

TABLE_LEN = 0x8A3


def log(msg):
    print(f"[t20t4] {msg}", flush=True)


def u32(data, base, off):
    return struct.unpack_from("<I", data, base + off)[0]


class T4Bot(BattleBot):
    def __init__(self, out, watcher_proc, trigger_path):
        super().__init__(out)
        self._watcher_proc = watcher_proc
        self._trigger_path = trigger_path
        self._s4_frame = None

    def wait_enemy_phase(self):
        if self.turn != 4:
            return super().wait_enemy_phase()
        log("turn 4: intercepting enemy phase (no drain) -- "
            "waiting for banner then s4 dialogue")
        deadline = time.time() + 150
        saw_enemy = False
        while time.time() < deadline:
            fr = self.grab()
            bk = banner_kind(fr)
            if bk == "enemy" and not saw_enemy:
                saw_enemy = True
                log("  ENEMY PHASE banner up (turn 4)")
            st = self.state(fr)
            if saw_enemy and st in ("dialogue_top", "dialogue_bottom"):
                log(f"  s4 dialogue up (state={st}); freezing")
                self._s4_frame = fr
                self.grab("t4-s4-dialogue.png")
                self._trigger_path.write_text("ready\n")
                log("  trigger written, waiting for dump")
                return self._finish()
            time.sleep(0.5)
        log("  TIMEOUT waiting for s4 dialogue")
        return False

    def _finish(self):
        t0 = time.time()
        while time.time() - t0 < 240:
            if DUMP_JSON.exists():
                log(f"  dump json seen after {time.time() - t0:.1f}s")
                break
            time.sleep(2)
        else:
            log("  TIMEOUT waiting for MEMDUMP.BIN.json")
            return False
        time.sleep(2)
        d = OUT / "step-t4-s4"
        d.mkdir(parents=True, exist_ok=True)
        for src in (DUMP, DUMP_JSON):
            if src.exists():
                shutil.copy2(src, d / src.name)
        info = json.loads((d / DUMP_JSON.name).read_text())
        data = (d / DUMP.name).read_bytes()
        base = info["data_base"]
        rec = {"turn": u32(data, base, OFF["turn"]),
               "pendingEvent": u32(data, base, OFF["pendingEvent"]),
               "battleEnd": u32(data, base, OFF["battleEnd"]),
               "unitCount": u32(data, base, OFF["unitCount"]),
               "unitTablePtr": u32(data, base, OFF["unitTable"]),
               "cam": (u32(data, base, OFF["camX"]),
                       u32(data, base, OFF["camY"])),
               "cursor": (u32(data, base, OFF["curX"]),
                          u32(data, base, OFF["curY"])),
               "validation_problems": info.get("validation_problems")}
        log(f"turn={rec['turn']} pendingEvent=0x{rec['pendingEvent']:x} "
            f"battleEnd={rec['battleEnd']} unitCount={rec['unitCount']} "
            f"cam={rec['cam']} cursor={rec['cursor']}")
        p55 = u32(data, base, OFF["tileEventTable"])
        table = data[p55:p55 + TABLE_LEN]
        sched = []
        for k in range(16):
            r = table[3 + 3 * k:3 + 3 * k + 3]
            sched.append({"turn": r[0], "event": r[1], "phase": r[2]})
        rec["schedule"] = sched
        log(f"schedule rec0..3: {sched[:4]}")
        # Units from the watcher's json (already decoded).
        rec["units_json"] = info.get("units")
        (OUT / "t20-t4-s4.json").write_text(json.dumps(rec, indent=1))
        log("t20-t4-s4.json written")
        # Stop cleanly: the run() finally block also stops the bot.
        try:
            self.bot.stop()
        except Exception:
            pass
        bridge = self.bot.pty_bridge
        if bridge is not None and bridge.poll() is None:
            log(f"terminating pty bridge pid {bridge.pid}")
            bridge.terminate()
            try:
                bridge.wait(timeout=10)
            except Exception:
                bridge.kill()
        log("done -- exiting (s4 measured)")
        sys.exit(0)


def run_watcher():
    trig = "s4-ready.txt"
    tpath = OUT / trig
    if tpath.exists():
        tpath.unlink()
    if DUMP_JSON.exists():
        DUMP_JSON.unlink()
    env = dict(os.environ, DISPLAY=":99", PATH=TOOL_PATH)
    wlog = open(OUT / "watcher-t4.log", "w")
    proc = subprocess.Popen(
        [PY, str(WATCHER), "--battle-dir", "t20-orig-s4-t4",
         "--trigger", trig, "--wait-after-banner", "1"],
        stdout=wlog, stderr=subprocess.STDOUT, env=env)
    log(f"watcher started pid={proc.pid}, trigger={trig}")
    time.sleep(2)
    return proc, tpath


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    # Archive any stale dump first (never delete).
    prev = OUT / "prev-memdump"
    prev.mkdir(parents=True, exist_ok=True)
    for src in (DUMP, DUMP_JSON):
        if src.exists():
            shutil.copy2(src, prev / src.name)
            log(f"archived stale {src.name} to prev-memdump/")
    # Start the watcher BEFORE the battle so the trigger file can
    # be written the moment s4 appears (turn 4).
    wproc, tpath = run_watcher()
    bb = T4Bot(str(OUT), wproc, tpath)
    log("starting bot run (stock strategy turns 1-3, intercept T4)")
    rc = bb.run()
    log(f"bot run returned {rc} (expected exit(0) from T4 intercept)")
    try:
        wproc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        wproc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
