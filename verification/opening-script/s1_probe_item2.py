"""ExpB probe run 4: map mouse test + scripted item-window sweep.

Drives the original to the first battle, plays turn 1 (standby) and
turn 2 (normal attacks), then on turn 3 has the hero use an item
from p2 (Right slot) on himself, screenshotting every step, and
reads the hero's HP from the status window before/after. Continues
with normal bot play until defeat/victory/max turns.

Usage: python3 s1_probe_herb.py [out_dir] [display] [max_turns]
Frames + events in verification/opening-script/<out_dir>/.
"""
import sys, time
from pathlib import Path
import hashlib

sys.path.insert(0, str(Path(__file__).parent))
from s1_battle_expB import BattleBot, FRIENDLIES, _is_enemy

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "s1-expB-001"
DISPLAY = sys.argv[2] if len(sys.argv) > 2 else ":98"
MAX_TURNS = int(sys.argv[3]) if len(sys.argv) > 3 else 12

ORIG = Path("/home/hatch/workspace/fd2")
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    bb = BattleBot(OUT, display=DISPLAY)
    bb.log("ExpB probe: display=%s max_turns=%d" % (DISPLAY, MAX_TURNS))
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
            if bb.turn == 1 and not getattr(bb, "_mouse_tested", False):
                bb._mouse_tested = True
                # Map mouse test: click the hero's tile (7,14). If the
                # mouse reaches the game, clicking a unit tile selects
                # it (status/p1 opens); if nothing changes, the mouse
                # does not reach the game in this setup.
                from s1_state import ring_to_screen
                camx, camy = bb.bot.cam
                rx, ry = ring_to_screen(7, 14, camx, camy)
                bb._click_frame(rx + 12, ry + 12, clicks=1)
                time.sleep(1.0)
                fr = bb.grab("mouse-click-hero-t1.png")
                bb.log("  MOUSE-TEST click hero tile (7,14) frame=(%d,%d)"
                       " -> state=%s cursor=%s"
                       % (rx + 12, ry + 12, bb.state(fr),
                          bb.cursor_tile(fr)))
                if bb.state(fr) in ("status_small", "status_full"):
                    bb.bot.key("Escape", 1.0)
                    bb.drain()
                    fr = bb.grab("mouse-click-hero-t1-after-esc.png")
                    bb.log("  MOUSE-TEST after Escape: state=%s cursor=%s"
                           % (bb.state(fr), bb.cursor_tile(fr)))
            enemies = {k: v for k, v in u.items()
                       if _is_enemy(k) and v is not None}
            bb.cur_enemies = dict(enemies)
            friendlies = {k: v for k, v in u.items()
                          if k in FRIENDLIES and v is not None}
            if not enemies and friendlies:
                # ExpB: positive evidence only (S1-ANALYSIS §5).
                confirmed, _resc = bb.confirm_victory()
                if confirmed:
                    break
                if _resc:
                    enemies = _resc
                    u = bb._victory_rescan
                    friendlies = {k: v for k, v in u.items()
                                  if k in FRIENDLIES and v is not None}
                    bb.log("  victory was a read failure; continuing "
                           "turn %d" % bb.turn)
                else:
                    bb.log("FAIL: victory unconfirmed and no enemies "
                           "on rescan (turn %d)" % bb.turn)
                    return 1
            if not friendlies:
                bb.log("FAIL: no friendlies readable on turn %d" % bb.turn)
                return 1
            fpos.update(friendlies)
            bb.bot.set_true_pos(fpos)
            hero_pos = friendlies.get("hero")
            soldiers = [v for k, v in enemies.items() if k != "leader"]
            focus = None
            if hero_pos is not None and soldiers:
                focus = min(soldiers,
                            key=lambda e: abs(e[0] - hero_pos[0])
                            + abs(e[1] - hero_pos[1]))
            bb.log("  turn %d focus target: %s" % (bb.turn, focus))
            # ExpB (S1-ANALYSIS §7.2): leader-only turns (T3/T6):
            # friend acts FIRST so the range-2 leader test gets
            # the in-range tile (run 40: the hero took (8,15)
            # first and the friend never got in range).
            _order = list(fpos.keys())
            if not soldiers and "leader" in enemies:
                _order = ((["friend"] if "friend" in _order else [])
                          + [n for n in _order if n != "friend"])
                bb.log("  leader-only turn: friend acts first "
                       "(range-2 leader test)")
            for name in _order:
                pos = fpos.get(name)
                if pos is None:
                    bb.log("  SKIP %s: no live position" % name)
                    continue
                occupied = set(fpos.values()) | set(enemies.values())
                if bb.turn == 3 and name == "hero" and not herb_done:
                    # HP read before the herb attempt.
                    if bb.move_ring(pos) == pos:
                        bb.bot.key("Return", 1.0)
                        bb.drain()
                        fr = bb.wait_state(
                            lambda fr, st: st == "status_small",
                            timeout=10, label="status-hero-before")
                        if fr is not None:
                            bb.grab("hero-status-before-t3.png")
                            bb.log("  hero status BEFORE herb captured")
                        bb.bot.key("Escape", 1.0)
                        bb.drain()
                    newpos = bb.use_item_unit(
                        name, pos, enemies, occupied, focus,
                        guard=fpos.get("hero"), target_pos=None,
                        sweep=True)
                    herb_done = True
                    # HP read after the herb attempt.
                    fr2 = bb.grab()
                    bb.log("  after herb: state=%s cursor=%s"
                           % (bb.state(fr2), bb.cursor_tile(fr2)))
                    if bb.move_ring(newpos or pos) in (newpos, pos):
                        bb.bot.key("Return", 1.0)
                        bb.drain()
                        fr3 = bb.wait_state(
                            lambda fr, st: st == "status_small",
                            timeout=10, label="status-hero-after")
                        if fr3 is not None:
                            bb.grab("hero-status-after-t3.png")
                            bb.log("  hero status AFTER herb captured")
                        bb.bot.key("Escape", 1.0)
                        bb.drain()
                else:
                    if bb.turn == 4 and name == "friend":
                        # ExpB (S1-ANALYSIS §3): T4 friend HOLD --
                        # walking out to attack got the friend
                        # surrounded and killed in 16/16 runs.
                        newpos = bb.act_hold(name, pos, enemies,
                                             occupied,
                                             guard=fpos.get("hero"))
                    else:
                        # ExpB: leader test ONLY on leader-only
                        # turns (T3/T6). Preferring the leader on
                        # soldier turns cost the friend's focus-fire
                        # attacks and wiped the party in the T2
                        # enemy phase (probe run 1).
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
                    bb.log("  dropping %s from tracking (stale tile %s)"
                           % (name, pos))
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
                friendlies2 = {k: v for k, v in u2.items()
                               if k in FRIENDLIES and v is not None}
                if not enemies and friendlies2:
                    # ExpB: positive evidence only (S1-ANALYSIS §5).
                    confirmed, _resc = bb.confirm_victory()
                    if confirmed:
                        break
                    if _resc:
                        enemies = _resc
                        bb.cur_enemies = dict(enemies)
                        bb.log("  victory was a read failure; "
                               "continuing turn %d" % bb.turn)
                    else:
                        bb.log("FAIL: victory unconfirmed and no "
                               "enemies on rescan after %s (turn %d)"
                               % (name, bb.turn))
                        return 1
                if not enemies and not friendlies2:
                    bb.log("FAIL: no units readable after %s (turn %d)"
                           % (name, bb.turn))
                    return 1
            if not enemies:
                break
            occupied = set(fpos.values()) | set(enemies.values())
            if not bb.end_turn(occupied):
                bb.log("FAIL: enemy phase did not resolve")
                return 1
            bb.turn += 1
        else:
            bb.log("probe reached max turns (%d)" % MAX_TURNS)
            return 0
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
