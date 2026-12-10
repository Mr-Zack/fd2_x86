#!/usr/bin/env python3
"""T17: dense p2 measurement -- catch the spread animation (immediate
fast burst after confirm) and the selected-icon blink (dense series).

Opens the opening battle, moves the hero to (8,14), confirms to open
p2, then grabs frames as fast as possible for ~1s (spread), then at
~55ms intervals for ~3.3s (blink, 2 full 330ms cycles).

Writes t17-p2-dense/: spread-*.png, blink-*.png, run log.
"""
import os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from s1_battle import BattleBot  # noqa: E402

OUT = HERE / "t17-p2-dense"
OUT.mkdir(parents=True, exist_ok=True)

def log(msg):
    print(f"[{time.time() - T0:7.2f}] {msg}", flush=True)

T0 = time.time()
bb = BattleBot(str(OUT))
try:
    bb.drive_to_battle()
    log("battle reached")
    bb.bot.key("space")
    time.sleep(0.6)
    bb.bot.key("Right")
    time.sleep(0.6)
    # Confirm destination -> p2 opens. Grab as fast as possible.
    bb.bot.key("space")
    log("confirm pressed, starting fast burst")
    t_start = time.time()
    n = 0
    while time.time() - t_start < 1.0:
        bb.grab(f"spread-{n:02d}.png")
        n += 1
    log(f"spread burst done: {n} frames in 1.0s")
    # Dense blink series: ~55ms intervals for ~3.3s
    t_start = time.time()
    n = 0
    while time.time() - t_start < 3.3:
        bb.grab(f"blink-{n:02d}.png")
        n += 1
        time.sleep(0.055)
    log(f"blink series done: {n} frames in 3.3s")
    log("t17 p2 dense done")
finally:
    bb.stop()
