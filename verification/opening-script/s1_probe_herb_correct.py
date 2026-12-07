#!/usr/bin/env python3
"""S1 herb correction-verification probe (REA item mechanism, S1-ITEM-MECHANISM.md).

B lane concluded the herb cannot be used in battle (p2 item slot is a
display-only status window). The REA lane proved B lane entered the wrong
window: the p2 item slot opens a 4-slot submenu 1bbdc ([0] Use / [1] Give /
[2] Equip / [3] Discard); the submenu does NOT reset the selection, so
coming from p2 with Right (slot 2) and pressing Return directly confirms
slot 2 "Equip" (1bffe), where the herb (category 0x20) is silently rejected
by 1c1c3. The correct path is: submenu -> Up selects slot 0 "Use" -> the
selector 1b932 (accepts only items with record byte 0xd != 0; herb id 192,
0xd=5, 0xe=40) -> target selection -> 20c6f heals 40 -> 1b8e7 deducts the
herb -> 13512 ends the turn.

This probe (short run, to T2/T3) plays normally until the hero is damaged
(HP < 42), then uses the herb on the hero per S1-ITEM-MECHANISM.md section 4
and confirms three things:
  1. HP increases (e.g. 9 -> 42, capped at max 42),
  2. the herb is deducted (item count drops from 3 to 2),
  3. the hero's turn ends (unit greys out / next unit acts).

Path to p2 uses the bot's verified flow (status -> Up -> p1 -> Return with
no move -> p2), then the section-4 item flow (Right -> Return -> Up ->
Return -> Down x2 -> Return -> target -> Return).

Usage: python3 s1_probe_herb_correct.py <outdir> [max_turns]
Output: <outdir>/events.log, herb-*.png frames.
"""
import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from s1_battle import BattleBot, FRIENDLIES, MV, RANGE, _is_enemy


def read_hero_hp(bb, tag):
    """Open the hero status window, grab a frame, close it. Returns True
    if the status window opened (HP readable from the frame)."""
    pos = bb.bot.true_pos.get("hero")
    if pos is None:
        bb.log("  herb-hp %s: hero tile unknown" % tag)
        return False
    if bb.move_ring(pos) != pos:
        bb.log("  herb-hp %s: ring did not reach hero" % tag)
        return False
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.wait_state(lambda fr, st: st == "status_small",
                       timeout=10, label="herb-hp-%s" % tag)
    if fr is None:
        bb.log("  herb-hp %s: TIMEOUT opening status (noted, not forced)"
               % tag)
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return False
    bb.grab("herb-hp-%s.png" % tag)
    bb.log("  herb-hp %s: status frame saved" % tag)
    bb.bot.key("Escape", 1.0)
    bb.drain()
    return True


def use_herb_correct(bb, hero_pos):
    """Use the herb on the hero per S1-ITEM-MECHANISM.md section 4.
    Returns True if the sequence completed (target confirmed)."""
    # 1-2. Move ring to hero, Return -> status window.
    if bb.move_ring(hero_pos) != hero_pos:
        bb.log("  herb: ring did not reach hero")
        return False
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.wait_state(lambda fr, st: st == "status_small",
                       timeout=10, label="herb-status")
    if fr is None:
        bb.log("  herb: status did not open")
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return False
    bb.log("  herb: status open")
    # 3. Up -> p1.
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
        bb.log("  herb: no cursor in p1")
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return False
    bb.log("  herb: p1 cursor at %s (hero at %s)" % (p1cur, hero_pos))
    # 4. Return with no move -> p2 opens.
    bb.bot.key("Return", 2.0)
    bb.drain()
    fr = bb.wait_no_ring(timeout=10, label="herb-p2")
    if bb.cursor_tile(fr) is not None:
        bb.log("  herb: p2 did not open (ring still at %s)"
               % bb.cursor_tile(fr))
        bb.bot.key("Escape", 1.0)
        bb.settle(timeout=8, label="herb-cancel-p1")
        return False
    bb.grab("herb-p2.png")
    bb.log("  herb: p2 open")
    # 5. Right -> item slot (selection 2).
    bb.bot.key("Right", 1.0)
    bb.drain()
    # 6. Return -> item submenu 1bbdc (4 slots, looks like p2).
    bb.bot.key("Return", 1.0)
    bb.drain()
    bb.grab("herb-submenu.png")
    bb.log("  herb: submenu open (should be 4-slot 1bbdc)")
    # 7. Up -> slot 0 "Use" (THE step B lane missed).
    bb.bot.key("Up", 1.0)
    bb.drain()
    # 8. Return -> item selector 1b932 (fullscreen status window).
    bb.bot.key("Return", 1.0)
    bb.drain()
    bb.grab("herb-selector.png")
    bb.log("  herb: selector open (1b932)")
    # 9. Down x2 -> slot 2 "herb" (order: 0 short sword / 1 leather / 2 herb).
    bb.bot.key("Down", 0.6)
    bb.bot.key("Down", 0.6)
    bb.drain()
    bb.grab("herb-selector-herb.png")
    # 10. Return -> accept (1b9de: herb 0xd=5 != 0).
    bb.bot.key("Return", 1.0)
    bb.drain()
    bb.grab("herb-after-accept.png")
    bb.log("  herb: herb selected, target selection next")
    # 11. Target selection (115b6 mode 1, range 1): the cursor should be
    # on/near the hero; press Return on the hero's own tile to heal self.
    # Re-read the hero's tile first: the p1 Return above may have moved
    # the hero a tile (double-read quirk), so the stored hero_pos can be
    # stale.
    u = bb.read_units("herb-target-start.png")
    if u.get("hero") is not None:
        hero_pos = u["hero"]
    bb.log("  herb: hero now at %s" % (hero_pos,))
    fr = bb.grab()
    cur = bb.cursor_tile(fr)
    bb.log("  herb: target cursor at %s (hero at %s)" % (cur, hero_pos))
    if cur is not None and cur != hero_pos:
        reached = bb.move_ring(hero_pos, max_steps=10)
        if reached is None:
            bb.log("  herb: could not move target cursor to hero")
            bb.bot.key("Escape", 1.0)
            bb.drain()
            return False
    bb.bot.key("Return", 2.0)
    bb.drain()
    bb.grab("herb-after-target.png")
    bb.log("  herb: target confirmed")
    return True


def main():
    out = sys.argv[1]
    max_turns = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    bb = BattleBot(out)
    if not bb.drive_to_battle():
        return 1
    fpos = {}
    herb_done = False
    while bb.turn <= max_turns and not herb_done:
        fr0 = bb.grab()
        bb.bot.measure_cam(fr0)
        u = bb.read_units("turn%d-start.png" % bb.turn)
        bb.log("turn %d start: cam=%s units %s"
               % (bb.turn, bb.bot.cam, u))
        bb.turn_start_cam = bb.bot.cam
        enemies = {k: v for k, v in u.items()
                   if _is_enemy(k) and v is not None}
        friendlies = {k: v for k, v in u.items()
                      if k in FRIENDLIES and v is not None}
        if not enemies and friendlies:
            bb.log("VICTORY: no enemies left on turn %d" % bb.turn)
            break
        if not friendlies:
            bb.log("FAIL: no friendlies readable on turn %d" % bb.turn)
            break
        fpos.update(friendlies)
        bb.bot.set_true_pos(fpos)
        # Read hero HP at turn start; if damaged, use the herb now.
        hero_pos = fpos.get("hero")
        if hero_pos is not None:
            if read_hero_hp(bb, "before-t%d" % bb.turn):
                # HP is read from the frame by the agent afterwards;
                # attempt the herb at turn >= 3 (in T2 the hero has not
                # taken damage yet, so a heal would be invisible).
                if bb.turn >= 3:
                    bb.log("HERB PROBE: attempting herb on hero, turn %d"
                           % bb.turn)
                    if use_herb_correct(bb, hero_pos):
                        herb_done = True
                        # After the herb the hero's turn ends (13512);
                        # read HP again to confirm the heal.
                        read_hero_hp(bb, "after-t%d" % bb.turn)
                        bb.log("HERB PROBE: sequence completed")
                    else:
                        bb.log("HERB PROBE: sequence failed")
                    break
        if herb_done:
            break
        # Play the turn normally.
        occupied = set(fpos.values()) | set(enemies.values())
        focus = None
        for name in list(fpos.keys()):
            pos = fpos.get(name)
            if pos is None:
                continue
            if bb.turn == 4 and name == "friend":
                bb.log("  turn 4: friend HOLDS (no attack)")
                continue
            new = bb.act_unit(name, pos, enemies, occupied,
                              focus=focus, guard=fpos.get("hero"))
            if new is not None:
                fpos[name] = new
                bb.bot.set_true_pos(fpos)
                occupied = set(fpos.values()) | set(enemies.values())
                if focus is None:
                    focus = None
        if not bb.end_turn(occupied):
            bb.log("FAIL: end_turn failed")
            break
        if not bb.wait_enemy_phase():
            bb.log("FAIL: enemy phase did not resolve")
            break
        bb.turn += 1
    bb.post_battle()
    return 0


if __name__ == "__main__":
    sys.exit(main())
