#!/usr/bin/env python3
"""S1 Case A probe (coordinator, run 87): does p1 Return on the unit's
own tile open p2?

The port's state machine says p1 Return on the unit's own tile -> p2
(Case A). Runs 29/31 said it cancels back to the map instead. The two
contradict; 84 field T8 needs the answer: the hero sits at (9,17)
adjacent to two soldiers but choose_dest excludes the own tile, so the
hero is moved to (10,17) where it cannot attack.

This probe (short run, T1 only) drives to the battle, opens the hero's
status, presses Up to p1, moves the ring ONTO the hero's own tile, and
presses Return. Then it checks whether p2 opened.

Detection (same as act_unit step 4):
- p2 opened: the ring disappears (cursor_tile -> None) AND
  p2_top_match(fr, hero_tile, cam) scores >= 0.5.
- Cancelled to map: the ring stays visible (cursor_tile -> hero tile
  or nearby) and state is map/map_hud, no p2 box.

Usage: python3 s1_probe_caseA.py <outdir>
Output: <outdir>/events.log, probe-caseA-*.png frames.
Kills DOSBox on exit (leaves :99 clean).
"""
import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from s1_battle import BattleBot, FRIENDLIES, _is_enemy, p2_top_match


def main():
    out = sys.argv[1]
    bb = BattleBot(out)
    try:
        return _probe(bb)
    finally:
        bb.bot.save_events()
        bb.bot.stop()


def _probe(bb):
    if not bb.drive_to_battle():
        return 1
    fr0 = bb.grab()
    bb.bot.measure_cam(fr0)
    u = bb.read_units("turn1-start.png")
    bb.log("turn 1 start: cam=%s units %s" % (bb.bot.cam, u))
    hero = u.get("hero")
    if hero is None:
        bb.log("PROBE FAIL: hero not readable on turn 1")
        return 1
    bb.log("PROBE: hero at %s; opening status" % (hero,))
    # Move the map ring onto the hero and open the status window.
    if bb.move_ring(hero) != hero:
        bb.log("PROBE FAIL: ring did not reach hero at %s" % (hero,))
        return 1
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.wait_state(lambda fr, st: st == "status_small",
                       timeout=10, label="probe-caseA-status")
    if fr is None:
        bb.log("PROBE FAIL: status did not open for hero")
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return 1
    bb.log("PROBE: status open for hero")
    # Up -> p1. Read the p1 cursor (Status-Up double-read quirk: it may
    # land on the hero's tile or the tile north of it).
    bb.bot.key("Up", 1.0)
    bb.drain()
    p1cur = None
    for _ in range(10):
        fr = bb.grab()
        p1cur = bb.cursor_tile(fr)
        if p1cur is not None:
            break
        time.sleep(0.5)
    if p1cur is None:
        bb.log("PROBE FAIL: no cursor in p1")
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return 1
    bb.log("PROBE: p1 cursor at %s (hero at %s)" % (p1cur, hero))
    # THE TEST: move the ring ONTO the hero's own tile and press Return.
    # (open_p2 deliberately steps ASIDE here; this probe does the
    # opposite on purpose.)
    if p1cur != hero:
        reached = bb.move_ring(hero, max_steps=6)
        bb.log("PROBE: moved ring to hero tile: %s" % (reached,))
        if reached != hero:
            bb.log("PROBE FAIL: ring did not reach hero tile %s" % (hero,))
            bb.bot.key("Escape", 1.0)
            bb.drain()
            return 1
    else:
        bb.log("PROBE: p1 cursor already on hero tile")
    bb.grab("probe-caseA-before-return.png")
    bb.log("PROBE: pressing Return on hero own tile %s (Case A test)"
           % (hero,))
    bb.bot.key("Return", 2.0)
    bb.drain()
    time.sleep(1.0)
    fr = bb.grab("probe-caseA-after-return.png")
    cur = bb.cursor_tile(fr)
    variant, score = p2_top_match(fr, hero, bb.bot.cam)
    st = bb.state(fr)
    bb.log("PROBE: after Return: state=%s cursor=%s p2_top=%s (%.3f)"
           % (st, cur, variant, score))
    if cur is None and score >= 0.5:
        bb.log("PROBE RESULT Case A: WORKS -- p2 opened on own tile "
               "(ring gone, p2 top box %s %.3f)" % (variant, score))
        result = "WORKS"
        # Close p2 again (Escape) and verify the cursor comes back.
        bb.bot.key("Escape", 1.0)
        bb.drain()
        time.sleep(0.5)
        fr2 = bb.grab("probe-caseA-after-escape.png")
        bb.log("PROBE: after Escape: state=%s cursor=%s"
               % (bb.state(fr2), bb.cursor_tile(fr2)))
    elif cur is not None and score < 0.5:
        bb.log("PROBE RESULT Case A: FAILS -- cancelled to map "
               "(ring still at %s, state=%s, no p2 box %.3f)"
               % (cur, st, score))
        result = "FAILS"
    else:
        # Ambiguous: ring gone but no p2 box, or ring visible with a
        # box. Grab again and re-check once before calling it.
        time.sleep(1.0)
        fr = bb.grab("probe-caseA-recheck.png")
        cur = bb.cursor_tile(fr)
        variant, score = p2_top_match(fr, hero, bb.bot.cam)
        st = bb.state(fr)
        bb.log("PROBE: recheck: state=%s cursor=%s p2_top=%s (%.3f)"
               % (st, cur, variant, score))
        if cur is None and score >= 0.5:
            bb.log("PROBE RESULT Case A: WORKS (recheck)")
            result = "WORKS"
            bb.bot.key("Escape", 1.0)
            bb.drain()
        elif cur is not None and score < 0.5:
            bb.log("PROBE RESULT Case A: FAILS (recheck)")
            result = "FAILS"
        else:
            bb.log("PROBE RESULT Case A: AMBIGUOUS (ring=%s p2=%.3f "
                   "state=%s) -- needs manual frame review"
                   % (cur, score, st))
            result = "AMBIGUOUS"
    bb.log("PROBE DONE Case A: %s" % result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
