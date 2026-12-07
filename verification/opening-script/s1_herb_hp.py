"""Focused probe: quantify the herb's HP restore (S1 task 2).

Drives the original to the first battle, plays turns 1-2 normally
(hero takes damage), then on turn 3:
  - reads the hero's HP BEFORE the herb (status window screenshot),
  - has the hero use the herb on himself (non-interactive item flow),
  - captures the status window right after the item confirm if it
    appears, and
  - reads the hero's HP again at the start of turn 4 (hero active
    again; note any turn-3 enemy-phase damage in the log).
The before/after HP numbers are read off the screenshots by the
operator (no OCR in the loop). If the after-read times out (greyed
unit), that is recorded, not forced.

Usage: python3 s1_herb_hp.py [out_dir] [display]
Frames + events in verification/opening-script/<out_dir>/.
"""
import sys, time
from pathlib import Path
import hashlib

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle_expB import BattleBot, FRIENDLIES, _is_enemy

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "s1-herb-hp"
DISPLAY = sys.argv[2] if len(sys.argv) > 2 else ":99"
MAX_TURNS = 4

ORIG = Path("/home/hatch/workspace/fd2")
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def read_hero_hp(bb, tag):
    """Open the hero's status window (hero must be active) and save
    a screenshot for the operator to read HP off. Returns True if
    the status window opened."""
    fpos = bb.bot.true_pos if hasattr(bb.bot, "true_pos") else {}
    hp = fpos.get("hero")
    if hp is None:
        bb.log("  HP read %s: hero tile unknown" % tag)
        return False
    if bb.move_ring(hp) != hp:
        bb.log("  HP read %s: ring did not reach hero %s" % (tag, hp))
        return False
    bb.bot.key("Return", 1.0)
    bb.drain()
    fr = bb.wait_state(lambda fr, st: st == "status_small",
                       timeout=10, label="hp-%s" % tag)
    if fr is None:
        bb.log("  HP read %s: TIMEOUT opening status (noted, not forced)"
               % tag)
        bb.bot.key("Escape", 1.0)
        bb.drain()
        return False
    bb.grab("herb-hp-%s.png" % tag)
    bb.log("  HP read %s: status captured -> herb-hp-%s.png" % (tag, tag))
    bb.bot.key("Escape", 1.0)
    bb.drain()
    return True

def main():
    bb = BattleBot(OUT, display=DISPLAY)
    bb.log("Herb-HP probe: display=%s" % DISPLAY)
    bb.log("pre-run ORIG FD2.EXE SHA ok: %s"
           % (sha256(ORIG / "FD2.EXE") == EXE_SHA))
    bb.log("pre-run ORIG FD2.SAV SHA ok: %s"
           % (sha256(ORIG / "FD2.SAV") == SAV_SHA))
    try:
        if not bb.drive_to_battle():
            bb.log("FAIL: drive_to_battle")
            return 1
        fpos = {}
        herb_done = False
        while bb.turn <= MAX_TURNS:
            fr0 = bb.grab()
            bb.bot.measure_cam(fr0)
            u = bb.read_units("turn%d-start.png" % bb.turn)
            bb.log("turn %d start: cam=%s units %s"
                   % (bb.turn, bb.bot.cam, u))
            bb.turn_start_cam = bb.bot.cam
            enemies = {k: v for k, v in u.items()
                       if _is_enemy(k) and v is not None}
            bb.cur_enemies = dict(enemies)
            friendlies = {k: v for k, v in u.items()
                          if k in FRIENDLIES and v is not None}
            if not enemies and friendlies:
                bb.log("turn %d: no enemies, stopping" % bb.turn)
                break
            if not friendlies:
                bb.log("FAIL: no friendlies readable on turn %d" % bb.turn)
                return 1
            fpos.update(friendlies)
            bb.bot.set_true_pos(fpos)
            # Turn 4: first action is the HP-after read (hero active
            # again). Do it before anyone acts.
            if bb.turn == 4 and herb_done:
                read_hero_hp(bb, "after-t4")
                bb.log("probe done: HP before/after screenshots saved")
                return 0
            hero_pos = friendlies.get("hero")
            soldiers = [v for k, v in enemies.items() if k != "leader"]
            focus = None
            if hero_pos is not None and soldiers:
                focus = min(soldiers,
                            key=lambda e: abs(e[0] - hero_pos[0])
                            + abs(e[1] - hero_pos[1]))
            for name in list(fpos.keys()):
                pos = fpos.get(name)
                if pos is None:
                    continue
                occupied = set(fpos.values()) | set(enemies.values())
                if bb.turn == 3 and name == "hero" and not herb_done:
                    # HP BEFORE the herb (hero still active).
                    read_hero_hp(bb, "before-t3")
                    newpos = bb.use_item_unit(
                        name, pos, enemies, occupied, focus,
                        guard=fpos.get("hero"), target_pos=None,
                        interactive=False)
                    herb_done = True
                    # The item-confirm may leave the full status
                    # window open (post-herb HP). Capture it if so.
                    fr2 = bb.grab()
                    if bb.state(fr2) == "status_full":
                        bb.grab("herb-hp-after-confirm.png")
                        bb.log("  HP after-confirm: status_full captured"
                               " -> herb-hp-after-confirm.png")
                        bb.bot.key("Escape", 1.0)
                        bb.drain()
                    bb.log("  after herb: state=%s cursor=%s"
                           % (bb.state(bb.grab()),
                              bb.cursor_tile(bb.grab())))
                else:
                    if bb.turn == 4 and name == "friend":
                        newpos = bb.act_hold(name, pos, enemies,
                                             occupied,
                                             guard=fpos.get("hero"))
                    else:
                        _leader_only = not any(
                            k != "leader" for k in enemies)
                        newpos = bb.act_unit(name, pos, enemies, occupied,
                                             focus, guard=fpos.get("hero"),
                                             prefer_leader=(name == "friend"
                                                            and _leader_only))
                if newpos is not None:
                    fpos[name] = newpos
                    bb.bot.set_true_pos({name: newpos})
                elif name not in friendlies:
                    fpos.pop(name, None)
                    bb.bot.drop_true_pos(name)
                u2 = bb.read_units("after-%s-t%d.png" % (name, bb.turn))
                bb.log("  units after %s: %s" % (name, u2))
                for k, v in u2.items():
                    if k in FRIENDLIES and v is not None:
                        fpos[k] = v
                bb.bot.set_true_pos(fpos)
                enemies = {k: v for k, v in u2.items()
                           if _is_enemy(k) and v is not None}
                bb.cur_enemies = dict(enemies)
                _hp = fpos.get("hero")
                _sol = [v for k, v in enemies.items() if k != "leader"]
                if _hp is not None and _sol:
                    focus = min(_sol, key=lambda e: abs(e[0] - _hp[0])
                                + abs(e[1] - _hp[1]))
                if not enemies:
                    break
            if not enemies:
                break
            occupied = set(fpos.values()) | set(enemies.values())
            if not bb.end_turn(occupied):
                bb.log("FAIL: enemy phase did not resolve")
                return 1
            bb.turn += 1
        bb.log("probe reached max turns (%d)" % MAX_TURNS)
        return 0
    finally:
        bb.log("post-run ORIG FD2.EXE SHA ok: %s"
               % (sha256(ORIG / "FD2.EXE") == EXE_SHA))
        bb.log("post-run ORIG FD2.SAV SHA ok: %s"
               % (sha256(ORIG / "FD2.SAV") == SAV_SHA))
        bb.bot.save_events()
        bb.bot.stop()

if __name__ == "__main__":
    sys.exit(main())
