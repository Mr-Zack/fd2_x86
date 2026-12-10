"""Measure the original FD2 opening-battle combat stats (runC root cause).

Drives the ORIGINAL game (debug DOSBox-X, PTY mode) into the opening
battle with s1_battle.BattleBot.drive_to_battle(), then writes the
trigger file for memread_watch_pty.py, which freezes DOSBox and dumps
4 MB of linear memory (MEMDUMP.BIN). The driver sends NO keys while
the watcher works; it polls for MEMDUMP.BIN.json, then stops the bot.

The +0x48/+0x4a/+0x4c/+0x4e (AP/DP/HIT/EV, LE u16) values are decoded
by t17_decode_combat_stats.py afterwards. Do NOT guess stats from the
+0x37/+0x39/+0x3e base values or the monster/job tables -- those are
inputs to FUN_0001b750, not the combat values FUN_0002f7b6 reads.

Usage (watcher first, in another shell):
  python3 memread_watch_pty.py --battle-dir t17-orig-combat-stats \
      --trigger combat-stats-ready.txt --wait-after-banner 2
  S1_DOSBOX_BIN=<debug dosbox-x> S1_DOSBOX_PTY=1 DISPLAY=:99 \
      python3 t17_measure_orig_combat_stats.py
"""
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from s1_battle import BattleBot  # noqa: E402

OUT = HERE / "t17-orig-combat-stats"
TRIGGER = OUT / "combat-stats-ready.txt"
DUMP_JSON = Path("/home/hatch/workspace/fd2_x86/MEMDUMP.BIN.json")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if TRIGGER.exists():
        TRIGGER.unlink()
    bb = BattleBot(str(OUT))
    ok = bb.drive_to_battle()
    print(f"[driver] drive_to_battle -> {ok}", flush=True)
    if not ok:
        bb.bot.stop()
        return 1
    TRIGGER.write_text("ready\n")
    print(f"[driver] trigger written: {TRIGGER}", flush=True)
    # No keys from here until the watcher has dumped and resumed the
    # game (RUN). Poll for the decode json the watcher writes.
    t0 = time.time()
    while time.time() - t0 < 240:
        if DUMP_JSON.exists():
            print(f"[driver] dump json seen after {time.time() - t0:.1f}s",
                  flush=True)
            break
        time.sleep(2)
    else:
        print("[driver] TIMEOUT waiting for MEMDUMP.BIN.json", flush=True)
        bb.bot.stop()
        return 2
    time.sleep(2)  # let the watcher finish writing/returning
    bb.bot.stop()
    bridge = bb.bot.pty_bridge
    if bridge is not None and bridge.poll() is None:
        print(f"[driver] terminating pty bridge pid {bridge.pid}", flush=True)
        bridge.terminate()
        try:
            bridge.wait(timeout=10)
        except Exception:
            bridge.kill()
    print("[driver] done", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
