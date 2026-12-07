"""S1 probe 1: drive the original to the first battle, then do the
hero's first attack with state verification at every step. Any
dialogue that appears is drained and recorded. Goal: learn which
story dialogues trigger, where the TargetSelect cursor lands, and
whether the attack resolves.

Frames + events in verification/opening-script/s1-run1/.
"""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from s1_bot import Bot
from s1_state import find_cursor
from t5_battle_bot import read_units

OUT = Path("/home/hatch/workspace/fd2_x86/verification/opening-script/s1-run1")

def main():
    bot = Bot(OUT)
    bot.start()
    try:
        # --- title -> opening dialogue -> battle cut-in ---
        for _ in range(6):
            bot.key("Return", 1.5)
        cut = None
        deadline = time.time() + 900
        while time.time() < deadline:
            n = bot.drain_dialogue()
            fr = bot.grab()
            if bot.frame_match(fr, bot.ref138) > 0.90:
                bot.log("battle cut-in detected")
                cut = fr
                break
            bot.key("Return", 0.8)
        if cut is None:
            bot.log("FAIL: no battle cut-in")
            return 1
        Image.fromarray(cut.astype(np.uint8)).save(OUT / "cut-in.png")
        # --- wait for HUD ---
        hud = bot.wait_for(
            lambda fr, st: st == "map_hud", timeout=20, label="HUD")
        if hud is None:
            bot.log("FAIL: no HUD")
            return 1
        bot.log("HUD up")
        Image.fromarray(hud.astype(np.uint8)).save(OUT / "hud.png")
        bot.drain_dialogue()
        fr = bot.grab()
        bot.measure_cam(fr)
        bot.log("state after HUD: %s cursor=%s cam=%s"
                % (bot.state(fr), bot.cursor(fr), bot.cam))
        bot.log("units: %s" % bot.units(str(OUT / "hud.png")))
        Image.fromarray(fr.astype(np.uint8)).save(OUT / "battle-start.png")

        # --- hero attack, step by step ---
        def expect_ring(pos, timeout=10, label=""):
            def pred(fr, st):
                c = bot.cursor(fr)
                return c is not None and (c[1], c[2]) == pos
            fr = bot.wait_for(pred, timeout=timeout, label=label)
            if fr is None:
                fr = bot.grab()
                bot.log("  ring check FAILED for %s: state=%s cursor=%s cam=%s"
                        % (label, bot.state(fr), bot.cursor(fr), bot.cam))
                Image.fromarray(fr.astype(np.uint8)).save(
                    OUT / ("fail-" + label + ".png"))
                return None
            return fr

        def expect_no_ring(timeout=10, label=""):
            def pred(fr, st):
                return bot.cursor(fr) is None and st in ("map", "map_hud")
            fr = bot.wait_for(pred, timeout=timeout, label=label)
            if fr is None:
                fr = bot.grab()
                bot.log("  no-ring check FAILED for %s: state=%s cursor=%s cam=%s"
                        % (label, bot.state(fr), bot.cursor(fr), bot.cam))
                Image.fromarray(fr.astype(np.uint8)).save(
                    OUT / ("fail-" + label + ".png"))
                return None
            return fr

        # 1. Return on the hero -> small status window (ring stays
        # visible under it; state == status_small).
        bot.log("step 1: Return on hero -> status")
        bot.key("Return", 1.0)
        bot.drain_dialogue()
        fr = bot.wait_for(lambda fr, st: st == "status_small",
                          timeout=10, label="status_small")
        if fr is None:
            fr = bot.grab()
            bot.log("  status check FAILED: state=%s cursor=%s"
                    % (bot.state(fr), find_cursor(fr)))
            Image.fromarray(fr.astype(np.uint8)).save(OUT / "fail-status.png")
            return 1
        bot.log("  status open (ring at %s)" % (bot.cursor(fr),))
        bot.grab("s1-status.png")
        # 2. Up -> p1 (status closes, ring on the hero, map state).
        # The camera moves when entering p1; refresh it from the
        # stationary units before trusting tile coordinates.
        # NOTE: the original double-reads the Up (status Up is also
        # read as p1 Up), so the p1 cursor lands one tile NORTH of
        # the hero (7,13), not on the hero. Read the actual cursor
        # instead of assuming it.
        bot.log("step 2: Up -> p1")
        bot.key("Up", 1.0)
        bot.drain_dialogue()
        fr = bot.grab("s2-p1.png")
        bot.units(str(OUT / "s2-p1.png"))
        bot.log("  camera now %s" % (bot.cam,))
        c = bot.cursor(fr)
        if c is None:
            bot.log("  FAIL: no cursor in p1")
            return 1
        cur = (c[1], c[2])
        bot.log("  p1, cursor at %s (hero at (7,14))" % (cur,))
        bot.grab("s2-p1.png")
        # 3. Move the p1 cursor to (10,14) (adjacent to the leader at
        # (10,15)), one tile per arrow key, verifying each step.
        target = (10, 14)
        step = 0
        while cur != target:
            step += 1
            if step > 8:
                bot.log("  FAIL: could not reach %s from %s" % (target, cur))
                return 1
            dx = target[0] - cur[0]
            dy = target[1] - cur[1]
            if dx > 0:
                k, nxt = "Right", (cur[0] + 1, cur[1])
            elif dx < 0:
                k, nxt = "Left", (cur[0] - 1, cur[1])
            elif dy > 0:
                k, nxt = "Down", (cur[0], cur[1] + 1)
            else:
                k, nxt = "Up", (cur[0], cur[1] - 1)
            bot.log("step 3.%d: %s -> %s" % (step, k, nxt))
            bot.key(k, 0.8)
            bot.drain_dialogue()
            if expect_ring(nxt, label="p1-%s" % (nxt,)) is None:
                return 1
            cur = nxt
        bot.log("  p1 cursor at (10,14)")
        bot.grab("s3-p1-1014.png")
        # 4. Return -> walk to (10,14) + p2 (ring hidden; p2 menu
        # hides the ring, hero has moved).
        bot.log("step 4: Return -> walk + p2")
        bot.key("Return", 2.0)
        bot.drain_dialogue()
        if expect_no_ring(label="p2") is None:
            return 1
        fr = bot.grab("s4-p2.png")
        bot.log("  p2 open; state=%s units: %s"
                % (bot.state(fr), bot.units(str(OUT / "s4-p2.png"))))
        # The hero walked to the cursor tile; record its true position.
        bot.true_pos['hero'] = (10, 14)
        # 5. Up (attack) + Return -> TargetSelect (ring on a target).
        bot.log("step 5: Up + Return -> TargetSelect")
        bot.key("Up", 1.0)
        bot.drain_dialogue()
        bot.key("Return", 1.5)
        bot.drain_dialogue()
        fr = bot.grab("s5-targetselect.png")
        c = bot.cursor(fr)
        bot.log("  TargetSelect: state=%s cursor=%s cam=%s"
                % (bot.state(fr), c, bot.cam))
        if c is None:
            bot.log("  FAIL: no cursor in TargetSelect")
            return 1
        # 6. Return -> attack the target under the cursor.
        bot.log("step 6: Return -> attack target at (%d,%d)" % (c[1], c[2]))
        bot.key("Return", 3.0)
        bot.drain_dialogue()
        fr = bot.grab("s6-after-attack.png")
        bot.log("  after attack: state=%s cursor=%s" % (bot.state(fr), bot.cursor(fr)))
        bot.log("  units: %s" % bot.units(str(OUT / "s6-after-attack.png")))
        time.sleep(3)
        bot.drain_dialogue()
        fr = bot.grab("s7-settled.png")
        bot.log("  settled: state=%s cursor=%s" % (bot.state(fr), bot.cursor(fr)))
        bot.log("  units: %s" % bot.units(str(OUT / "s7-settled.png")))
        bot.log("PROBE DONE")
        return 0
    finally:
        bot.save_events()
        bot.stop()

if __name__ == "__main__":
    sys.exit(main())
