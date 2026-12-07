"""S1 probe 2: pin down when the units shift. Drive to the battle,
hero to p1 cursor (10,14), then sit idle capturing frames, then
Return (walk) and keep capturing. Log unit screen positions and the
terrain shift (camera) at each capture.

Frames + events in verification/opening-script/s1-run2/.
"""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from s1_bot import Bot
from s1_state import find_cursor, load_frame
from t5_battle_bot import read_units

OUT = Path("/home/hatch/workspace/fd2_x86/verification/opening-script/s1-run2")
REF = load_frame(str(Path("/home/hatch/workspace/fd2_x86/verification/opening-script/run2/native/step-140-native.png")))

def terrain_shift(fr):
    tmpl = REF[60:120, 100:200]
    best = (1e18, 0, 0)
    for dy in range(-48, 49):
        for dx in range(-48, 49):
            y0, y1 = 60 + dy, 120 + dy
            x0, x1 = 100 + dx, 200 + dx
            if y0 < 0 or y1 > 200 or x0 < 0 or x1 > 320:
                continue
            cand = fr[y0:y1, x0:x1]
            d = float(np.mean(np.sum((cand.astype(int) - tmpl.astype(int)) ** 2, axis=2)))
            if d < best[0]:
                best = (d, dx, dy)
    return best[1], best[2], round(best[0])

def snap(bot, tag):
    fr = bot.grab(tag + ".png")
    dx, dy, mse = terrain_shift(fr)
    u = read_units(str(OUT / (tag + ".png")))
    bot.log("%s state=%s cursor=%s terrain_shift=(%d,%d) mse=%d units=%s"
            % (tag, bot.state(fr), find_cursor(fr), dx, dy, mse, u))
    return fr

def main():
    bot = Bot(OUT)
    bot.start()
    try:
        for _ in range(6):
            bot.key("Return", 1.5)
        deadline = time.time() + 900
        while time.time() < deadline:
            bot.drain_dialogue()
            fr = bot.grab()
            if bot.frame_match(fr, bot.ref138) > 0.90:
                break
            bot.key("Return", 0.8)
        bot.wait_for(lambda fr, st: st == "map_hud", timeout=20, label="HUD")
        bot.drain_dialogue()
        snap(bot, "b0-battle-start")
        bot.key("Return", 1.0)
        bot.drain_dialogue()
        bot.wait_for(lambda fr, st: st == "status_small", timeout=10, label="status")
        snap(bot, "b1-status")
        bot.key("Up", 1.0)
        bot.drain_dialogue()
        bot.wait_for(lambda fr, st: find_cursor(fr) is not None and
                     (find_cursor(fr)[1], find_cursor(fr)[2]) == (7, 14),
                     timeout=10, label="p1")
        snap(bot, "b2-p1")
        for i, pos in enumerate([(8, 14), (9, 14), (10, 14)]):
            bot.key("Right", 0.8)
            bot.drain_dialogue()
            bot.wait_for(lambda fr, st, p=pos: find_cursor(fr) is not None and
                         (find_cursor(fr)[1], find_cursor(fr)[2]) == p,
                         timeout=10, label="p1-%s" % (pos,))
            snap(bot, "b3-p1-%d-%d" % pos)
        # idle 5 s, capture every 1 s
        for i in range(5):
            time.sleep(1)
            snap(bot, "b4-idle-%d" % i)
        # walk
        bot.key("Return", 0.5)
        for i in range(6):
            time.sleep(0.5)
            snap(bot, "b5-walk-%d" % i)
        bot.log("PROBE DONE")
        return 0
    finally:
        bot.save_events()
        bot.stop()

if __name__ == "__main__":
    sys.exit(main())
