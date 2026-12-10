"""Task 17: original-game battle-controls playthrough, frame by frame.

Drives the ORIGINAL FD2 (DOSBox-X) to the first battle, then explores
the live battle controls interactively, capturing every frame:
  A. Space on the hero -> movement mode (range display + colour animation)
     - burst capture every ~150 ms for ~4 s to measure the animation
  B. Arrow keys move the cursor inside the range
  C. Esc cancels movement (verify return to origin)
  D. Space again -> move cursor to a destination -> Space/Return confirms
     -> command menu around the character (capture menu + selection anim)
  E. Arrow keys in the menu change the selection (capture animation)
  F. Confirm an action (standby) and verify the hero acted

Outputs: t17-orig-controls/{frames,events.log}. Reuses s1_bot.Bot and
BattleBot.drive_to_battle() from s1_battle.py. No port code is touched.
"""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle import BattleBot

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = BASE / "t17-orig-controls"
OUT.mkdir(parents=True, exist_ok=True)


def burst(bot, tag, n=20, interval=0.15):
    """Grab n frames at ~interval s apart; return list of (t, frame)."""
    frames = []
    for i in range(n):
        t0 = time.time()
        fr = bot.grab(f"{tag}-{i:02d}.png")
        frames.append((time.time(), fr))
        dt = time.time() - t0
        if dt < interval:
            time.sleep(interval - dt)
    return frames


def main():
    bb = BattleBot(str(OUT))
    bb.log("t17 orig controls: drive to battle")
    if not bb.drive_to_battle():
        bb.log("FAIL: drive_to_battle")
        return 1
    bb.log("battle reached; cursor=%s" % (bb.cursor_tile(bb.grab("battle-start.png")),))

    bot = bb.bot
    # --- Phase A: Space on the hero (cursor starts on hero (7,14)) ---
    bb.log("Phase A: Space on hero -> movement mode?")
    bot.key("space", 1.0)
    fr = bb.grab("A-after-space.png")
    bb.log("  after Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # burst-capture the range animation (if any) for ~4 s
    frames_a = burst(bot, "A-burst", n=24, interval=0.15)
    bb.log("  A burst: %d frames" % len(frames_a))

    # --- Phase B: move cursor with arrows inside the range ---
    bb.log("Phase B: cursor Right x2, Down x1")
    for k in ("Right", "Right", "Down"):
        bot.key(k, 0.6)
        fr = bb.grab(f"B-after-{k}.png")
        bb.log("  after %s: state=%s cursor=%s" % (k, bb.state(fr), bb.cursor_tile(fr)))

    # --- Phase C: Esc cancels movement ---
    bb.log("Phase C: Escape -> cancel movement?")
    bot.key("Escape", 1.0)
    fr = bb.grab("C-after-esc.png")
    bb.log("  after Esc: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    frames_c = burst(bot, "C-burst", n=8, interval=0.15)

    # --- Phase D: Space again, move to a destination, confirm ---
    bb.log("Phase D: Space again -> movement mode, then move + confirm")
    bot.key("space", 1.0)
    fr = bb.grab("D-after-space.png")
    bb.log("  after Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    bot.key("Right", 0.6)
    fr = bb.grab("D-after-right.png")
    bb.log("  after Right: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    # confirm the destination (try Space first)
    bot.key("space", 1.0)
    fr = bb.grab("D-after-confirm.png")
    bb.log("  after confirm Space: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    frames_d = burst(bot, "D-burst", n=24, interval=0.15)
    bb.log("  D burst: %d frames (command menu?)" % len(frames_d))

    # --- Phase E: move the selection in the menu ---
    bb.log("Phase E: menu selection Down x2")
    for k in ("Down", "Down"):
        bot.key(k, 0.6)
        fr = bb.grab(f"E-after-{k}.png")
        bb.log("  after %s: state=%s" % (k, bb.state(fr)))
    frames_e = burst(bot, "E-burst", n=12, interval=0.15)

    # --- Phase F: confirm an action (first option) ---
    bb.log("Phase F: Up x2 back to first option, Space to confirm")
    for k in ("Up", "Up"):
        bot.key(k, 0.5)
    bot.key("space", 1.0)
    fr = bb.grab("F-after-confirm.png")
    bb.log("  after confirm: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))
    time.sleep(2.0)
    fr = bb.grab("F-after-2s.png")
    bb.log("  +2s: state=%s cursor=%s" % (bb.state(fr), bb.cursor_tile(fr)))

    bot.stop()
    bb.log("t17 orig controls done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
