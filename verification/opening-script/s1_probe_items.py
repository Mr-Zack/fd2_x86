#!/usr/bin/env python3
"""S1 item probe (fd2, run 60): do the friend and whiteblue carry herbs?

T7 is the wall (runs 54/55/57/59 all died in the T7 enemy phase) and the
party's only known full-heal is the hero's ONE herb. The friend's and
whiteblue's item slots have never been read. If either of them also
carries a herb, that is a second full-heal lifeline for the T7 wall.

This probe (short run, T1 only) drives to the battle, then for the friend
and for whiteblue opens the p2 item selector per REA S1-ITEM-MECHANISM.md
section 4 (p2 -> Right/item slot -> Return/submenu 1bbdc -> Up/Use ->
Return/selector 1b932) and screenshots the selector. It does NOT select
or use any item -- it only views the selector, then Escapes out.

Interpretation (from the screenshots + log):
- If Return on the item slot goes straight back to the map (no submenu),
  the unit carries NO items at all (1bbdc returns -1 when 1b8a6==0).
- If the submenu opens, the unit HAS items; the selector screenshot shows
  WHAT (weapons/armor/herbs, in slot order).
- The hero's selector (reference, herb probe) shows 3 slots: 0 short
  sword / 1 leather armor / 2 herb.

Usage: python3 s1_probe_items.py <outdir>
Output: <outdir>/events.log, probe-<name>-*.png frames.
NOTE: this probe does NOT kill DOSBox on exit (like s1_probe_herb_correct);
clear :99 with xdotool search before the next run.
"""
import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from s1_battle import BattleBot, FRIENDLIES, _is_enemy, BLOCKED_TILES


def open_p2(bb, name, pos, occupied):
    """Open the p2 menu for a unit (status -> Up -> p1 -> Return).
    Handles the Status-Up double-read quirk: if the p1 cursor lands on
    the unit's own tile, move the ring to an adjacent empty tile first
    (Return on the unit's own tile in p1 cancels back to the map instead
    of opening p2). Returns True if p2 opened."""
    if bb.move_ring(pos) != pos:
        bb.log("  probe-%s: ring did not reach unit" % name)
        return False
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.wait_state(lambda fr, st: st == "status_small",
                       timeout=10, label="probe-%s-status" % name)
    if fr is None:
        bb.log("  probe-%s: status did not open" % name)
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return False
    bb.log("  probe-%s: status open" % name)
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
        bb.log("  probe-%s: no cursor in p1" % name)
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return False
    bb.log("  probe-%s: p1 cursor at %s (unit at %s)"
           % (name, p1cur, pos))
    if p1cur == pos:
        # p1 cursor on the unit's own tile: step to a free neighbour
        # first (same fix as use_herb's move-aside).
        moved = False
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            t = (pos[0] + dx, pos[1] + dy)
            if t not in occupied and t not in BLOCKED_TILES:
                if bb.move_ring(t, max_steps=4) == t:
                    moved = True
                    bb.log("  probe-%s: moved aside to %s" % (name, t))
                    break
        if not moved:
            bb.log("  probe-%s: no free neighbour to step aside to"
                   % name)
            bb.bot.key("Escape", 1.0)
            bb.drain()
            return False
    bb.bot.key("Return", 2.0)
    bb.drain()
    fr = bb.wait_no_ring(timeout=10, label="probe-%s-p2" % name)
    if bb.cursor_tile(fr) is not None:
        bb.log("  probe-%s: p2 did not open (ring still at %s)"
               % (name, bb.cursor_tile(fr)))
        bb.bot.key("Escape", 1.0)
        bb.settle(timeout=8, label="probe-%s-cancel-p1" % name)
        return False
    bb.grab("probe-%s-p2.png" % name)
    bb.log("  probe-%s: p2 open" % name)
    return True


def probe_unit_items(bb, name, pos, occupied):
    """Read one unit's item slots via the p2 item selector (view only).
    Returns a dict: {submenu: bool, selector: bool}."""
    result = {"submenu": False, "selector": False}
    if not open_p2(bb, name, pos, occupied):
        return result
    # Right -> item slot (selection 2), Return -> submenu 1bbdc.
    bb.bot.key("Right", 1.0)
    bb.drain()
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.grab("probe-%s-submenu.png" % name)
    st = bb.state(fr)
    bb.log("  probe-%s: after item Return: state=%s cursor=%s"
           % (name, st, bb.cursor_tile(fr)))
    # If the unit has no items, 1bbdc returns -1 and we are back on
    # the map (state map/map_hud, cursor visible). If the submenu
    # opened, the ring is gone (p2-like menu) and the state is not
    # a map state.
    if st in ("map", "map_hud") and bb.cursor_tile(fr) is not None:
        bb.log("  probe-%s: NO ITEMS (item slot returned to map)"
               % name)
        bb.settle(timeout=8, label="probe-%s-noitems" % name)
        return result
    result["submenu"] = True
    bb.log("  probe-%s: submenu open (unit HAS items)" % name)
    # Up -> slot 0 "Use", Return -> selector 1b932.
    bb.bot.key("Up", 1.0)
    bb.drain()
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.grab("probe-%s-selector.png" % name)
    st = bb.state(fr)
    bb.log("  probe-%s: after Use Return: state=%s cursor=%s"
           % (name, st, bb.cursor_tile(fr)))
    result["selector"] = True
    bb.log("  probe-%s: selector screenshot saved (view only, "
           "no item selected)" % name)
    # Escape out of the selector, then out of the submenu/p2, back
    # to the map. Do NOT press Return on any item (that would use it)
    # and do NOT use settle() here: settle presses Space when there
    # is no cursor, and Space in the selector CONFIRMS the selection
    # (1b932/1b9de loop) instead of closing it -- that is what left
    # the game stuck in status_full after the friend probe (run 1)
    # and broke the whiteblue probe. Press Escape up to 5 times,
    # checking after each whether we are back on the map.
    for _ in range(5):
        fr = bb.grab()
        if bb.state(fr) in ("map", "map_hud") \
                and bb.cursor_tile(fr) is not None:
            break
        bb.bot.key("Escape", 1.0)
        bb.drain()
    fr = bb.grab("probe-%s-after-close.png" % name)
    bb.log("  probe-%s: closed, state=%s cursor=%s"
           % (name, bb.state(fr), bb.cursor_tile(fr)))
    return result


def main():
    out = sys.argv[1]
    bb = BattleBot(out)
    try:
        return _probe(bb)
    finally:
        # Unlike s1_probe_herb_correct (which leaves DOSBox running
        # and cost run 48 a 913 s failure on a stale window), this
        # probe writes its log and kills DOSBox on exit.
        bb.bot.save_events()
        bb.bot.stop()


def _probe(bb):
    if not bb.drive_to_battle():
        return 1
    fr0 = bb.grab()
    bb.bot.measure_cam(fr0)
    u = bb.read_units("turn1-start.png")
    bb.log("turn 1 start: cam=%s units %s" % (bb.bot.cam, u))
    bb.turn_start_cam = bb.bot.cam
    enemies = {k: v for k, v in u.items()
               if _is_enemy(k) and v is not None}
    friendlies = {k: v for k, v in u.items()
                  if k in FRIENDLIES and v is not None}
    if not friendlies:
        bb.log("FAIL: no friendlies readable on turn 1")
        return 1
    fpos = dict(friendlies)
    bb.bot.set_true_pos(fpos)
    occupied = set(fpos.values()) | set(enemies.values())
    for name in ("friend", "whiteblue"):
        pos = fpos.get(name)
        if pos is None:
            bb.log("PROBE: %s not readable on turn 1, skipping" % name)
            continue
        bb.log("PROBE: reading %s items at %s" % (name, pos))
        r = probe_unit_items(bb, name, pos, occupied)
        bb.log("PROBE RESULT %s: submenu=%s selector=%s"
               % (name, r["submenu"], r["selector"]))
        # Re-read units after the probe: the p1 Return may have moved
        # the unit a tile (double-read quirk), so refresh fpos.
        u2 = bb.read_units("probe-%s-refresh.png" % name)
        for k, v in u2.items():
            if k in FRIENDLIES and v is not None:
                fpos[k] = v
        bb.bot.set_true_pos(fpos)
        occupied = set(fpos.values()) | set(enemies.values())
    bb.log("PROBE DONE (view only; no item used; battle not played)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
