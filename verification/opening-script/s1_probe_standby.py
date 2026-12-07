"""S1 probe: hero walks to (10,14), opens p2, presses Down+Return (standby).
Observe: does p2 close? hero grey? next unit's turn? enemy phase?
Frames + events in verification/opening-script/s1-run3/."""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from s1_bot import Bot

OUT = Path("/home/hatch/workspace/fd2_x86/verification/opening-script/s1-run3")

def main():
    bot = Bot(OUT)
    bot.start()
    try:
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

        # hero: Return -> status, Up -> p1, walk to (10,14), Return -> p2
        bot.key("Return", 1.0); bot.drain_dialogue()
        fr = bot.wait_for(lambda fr, st: st == "status_small",
                          timeout=10, label="status_small")
        bot.log("status open: %s" % (bot.state(fr),))
        bot.key("Up", 1.0); bot.drain_dialogue()
        fr = bot.grab("s2-p1.png"); bot.units(str(OUT / "s2-p1.png"))
        bot.log("p1 cam=%s cursor=%s" % (bot.cam, bot.cursor(fr)))
        cur = (bot.cursor(fr)[1], bot.cursor(fr)[2])
        target = (10, 14)
        step = 0
        while cur != target:
            step += 1
            if step > 8:
                bot.log("FAIL: could not reach %s" % (target,))
                return 1
            dx, dy = target[0]-cur[0], target[1]-cur[1]
            if dx > 0: k, nxt = "Right", (cur[0]+1, cur[1])
            elif dx < 0: k, nxt = "Left", (cur[0]-1, cur[1])
            elif dy > 0: k, nxt = "Down", (cur[0], cur[1]+1)
            else: k, nxt = "Up", (cur[0], cur[1]-1)
            bot.key(k, 0.8); bot.drain_dialogue()
            fr = bot.wait_for(
                lambda fr, st: bot.cursor(fr) is not None
                and (bot.cursor(fr)[1], bot.cursor(fr)[2]) == nxt,
                timeout=10, label="p1-%s" % (nxt,))
            if fr is None:
                bot.log("FAIL: p1 cursor did not reach %s" % (nxt,))
                return 1
            cur = nxt
        bot.log("p1 cursor at (10,14)")
        bot.key("Return", 2.0); bot.drain_dialogue()
        fr = bot.wait_for(lambda fr, st: bot.cursor(fr) is None
                          and st in ("map", "map_hud"),
                          timeout=10, label="p2")
        if fr is None:
            bot.log("FAIL: p2 did not open")
            return 1
        fr = bot.grab("s4-p2.png")
        bot.log("p2 open; state=%s" % (bot.state(fr),))
        bot.true_pos['hero'] = (10, 14)

        # standby: Down + Return in p2
        bot.log("step 5: Down + Return (standby)")
        bot.key("Down", 1.0); bot.drain_dialogue()
        bot.grab("h-p2-down.png")
        bot.key("Return", 2.0); bot.drain_dialogue()
        fr = bot.grab("i-after-standby.png")
        bot.log("after standby Return: state=%s cursor=%s"
                % (bot.state(fr), bot.cursor(fr)))
        bot.log("units: %s" % bot.units(str(OUT / "i-after-standby.png")))
        # watch for 15 s: next unit turn? enemy phase? dialogue?
        for i in range(5):
            time.sleep(3)
            bot.drain_dialogue()
            fr = bot.grab("j-watch-%d.png" % i)
            bot.log("watch +%ds: state=%s cursor=%s"
                    % (3*(i+1), bot.state(fr), bot.cursor(fr)))
            bot.log("  units: %s" % bot.units(str(OUT / ("j-watch-%d.png" % i))))
        bot.log("PROBE DONE")
        return 0
    finally:
        bot.save_events()
        bot.stop()

if __name__ == "__main__":
    sys.exit(main())
