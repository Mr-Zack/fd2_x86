"""S1 full-battle bot: drive the original to the first battle, play it
state-driven (every step verified by a fresh frame), drain every story
dialogue, and record the trigger conditions for s3/s5/s6/s8 and the
post-battle s9-s11 flow. Run twice for a consistency check.

Usage: python3 s1_battle.py [out_dir] [max_turns]
Frames + events in verification/opening-script/<out_dir>/.
"""
import sys, time, re
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from s1_bot import Bot
from s1_state import find_cursor, palette, banner_kind, is_title

BASE = Path("/home/hatch/workspace/fd2_x86/verification/opening-script")
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "s1-battle1"
MAX_TURNS = int(sys.argv[2]) if len(sys.argv) > 2 else 40

# --- p2 top-box art (attack enabled / disabled) -------------------------
_p2_src = open("/home/hatch/workspace/fd2_x86/src/battle_p2.inc").read()
def _parse_art(name):
    m = re.search(name + r"\[\d+\] = \{(.*?)\};", _p2_src, re.S)
    vals = [int(x) for x in m.group(1).replace("\n", " ").split(",")
            if x.strip() != ""]
    return np.array(vals, dtype=np.uint8).reshape(20, 24)
_PAL = palette()
_P2_TOP = {n: _parse_art(n) for n in
           ("kArt_p2_top_enabled", "kArt_p2_top_enabled_sel",
            "kArt_p2_top_disabled")}

def p2_top_match(fr, tile, cam):
    """Compare the p2 top (attack) box against the three variants.
    tile = the acting unit's tile; cam = (camx, camy). Returns the
    best-matching variant name and its score."""
    tx, ty = tile
    ox = 4 + (tx - cam[0] // 24) * 24
    oy = 4 + (ty - cam[1] // 24) * 24
    box = fr[oy - 20:oy, ox:ox + 24]
    if box.shape != (20, 24, 3):
        return "out-of-frame", 0.0
    best = ("?", 0.0)
    for name, art in _P2_TOP.items():
        rgb = _PAL[art]
        mask = art != 255
        eq = np.all(box == rgb, axis=2)
        frac = float((eq & mask).sum() / mask.sum())
        if frac > best[1]:
            best = (name, frac)
    return best


def hp_fraction(fr):
    """Measure a unit's HP fraction from a status-window frame.

    The HP bar is a horizontal bar: yellow fill (255,207,77) then a
    dark-red empty part (142,0,0) on the same row. Returns the fill
    fraction 0..1, or None if no bar is found (not a status frame).
    Verified on the herb probe: before-t3 frame -> 0.208 (HP 9/42).
    The MP bar is all dark red (MP 0), so a row with a yellow run is
    the HP bar."""
    yellow = ((fr[:, :, 0] == 255) & (fr[:, :, 1] == 207)
              & (fr[:, :, 2] == 77))
    darkred = ((fr[:, :, 0] == 142) & (fr[:, :, 1] == 0)
               & (fr[:, :, 2] == 0))
    best = None
    for y in range(fr.shape[0]):
        xs = np.where(yellow[y])[0]
        if len(xs) == 0:
            continue
        runs = []
        s = xs[0]
        p = xs[0]
        for x in xs[1:]:
            if x == p + 1:
                p = x
            else:
                runs.append((s, p))
                s = x
                p = x
        runs.append((s, p))
        for (a, b) in runs:
            yl = b - a + 1
            if yl < 3:
                continue
            xr = np.where(darkred[y, b + 1:b + 111])[0]
            if len(xr) == 0:
                total, frac = yl, 1.0
            else:
                bar_end = b + 1 + int(xr[-1])
                total = bar_end - a + 1
                frac = yl / total
            if best is None or total > best[0]:
                best = (total, frac)
    return best[1] if best else None

# Terrain blacklist (run 51): tiles the bot's BFS thinks are
# reachable but the game will not let a unit walk to -- the ring
# moves there in p1, Return is a no-op, p2 never opens, and the
# whole unit's turn is lost. (2,17) stuck the hero AND whiteblue
# in run 50 turn 7 (both wanted it, neither could walk there).
# (7,13) stuck the herb in run 53 turn 5 (stepped there from
# (7,14), p2 would not open; stepping to (7,16) in turn 6 opened
# it). Add a tile here when a run proves it unwalkable; choose_dest
# treats these as obstacles.
BLOCKED_TILES = {(2, 17), (7, 13)}

# Run 68: the friend must not END its turn on (10,16). When it
# starts a turn there (after attacking from it the previous turn),
# Return opens a 3-icon context menu (sword/bag/building, seen in
# the run 64/67 turn-7 retry frames) instead of the status window,
# so the status never opens and the friend cannot act. Verified
# 3/4 battles (63, 64, 67 failed at (10,16) in turn 7; 65 opened
# at (8,15)). Only the friend is affected (hero/whiteblue never
# stand there), so exclude it from the friend's destinations only,
# not from BLOCKED_TILES (other units may pass through it).
# Run 84 (coordinator FINAL, fd2 agreed): (10,20) and (11,19)
# join the list. The friend's T7 p2 NEVER opens at (10,20) --
# runs 78, 79, 80, 81 and 83 all identical: p1 ring reaches
# (10,20), Return leaves state=map, "FAIL no-ring (p2-friend)",
# then the retry walks to (11,19). And at (11,19) p2 opens but
# the attack is always disabled (top box 0.792-0.810), so the
# friend standbys and T7 has only 2 attacks. Five runs, same two
# tiles, same failures. Excluding both forces choose_dest to pick
# (10,18) (or (9,17)) instead -- in range of the T7 focus and
# next to the hero -- so the friend can attack and T7 gets 2
# attacks (friend + whiteblue) while the hero holds. The p2 fix
# is a bot bug fix, NOT a tactical variable, so it stays in for
# run 84 (hold) and run 85 (hero attacks, 3 focus-fire hits).
# Do not change run 84's config again.
FRIEND_AVOID_TILES = {(10, 16), (10, 20), (11, 19)}
# T7 safe-attack rule (run 76; coordinator): the front-line tiles
# directly north of the T7 soldier cluster -- (9,18) is where the
# hero died in runs 71-73 and the friend died in run 74, (8,18)
# is the same approach one tile west. In T7 these are excluded
# from attack destinations (a unit may not walk there to attack);
# only tiles within guard 3 of the hero that are NOT on this front
# line count as safe attack tiles. Run 75 refuted the idea that
# holding (0 attacks) saves the party, so T7 must still attack --
# just not from the exposed front line.
T7_EXPOSED_TILES = {(9, 18), (8, 18)}
# Run 85 (coordinator): NOBODY attacks from (9,18) in T7.
# Battle 84 proved the hero T7 hold keeps the hero selectable
# in T8 (first time the hero ever acted in T8), but the
# "icon not drawn" problem moved to the friend: the friend
# attacked from (9,18) in T7 and was not drawn/selectable in T8.
# The hero in 78-83 attacked from (9,18) in T7 and was not drawn
# in T8; whiteblue attacked from (10,19) in T7 and WAS drawn in
# T8. Pattern: the unit attacking FROM (9,18) in T7 is not drawn
# in T8 -- (9,18) is the trigger tile (correlation, small
# sample, not proven). Run 85 tests it: the hero attacks normally
# (no hold), but (9,18) is excluded from T7 destinations for ALL
# units (hero, friend, whiteblue) -- enforced inside
# choose_dest, so the main pick, the occupied re-pick and the p2
# retry all respect it. T7 only (the trigger is specifically
# the T7 attack from (9,18)).
T7_AVOID_TILES = {(9, 18)}

# Hero hold (run 52): the hero is the cluster anchor, and in run
# 51 it walked 4 tiles a turn toward the focus soldier while the
# friend/whiteblue (also MV 4, but starting each turn further back)
# could not keep up -- the friend started turn 5 at (7,16), 6 tiles
# from the hero, and MV 4 could not reach any attackable tile, so it
# could only retreat and standby. The hero now moves at most 1 tile
# a turn (HERO_HOLD_MV), holding near the cluster centre and
# fighting there; the soldiers walk north toward the party on their
# own, and the friend/whiteblue (MV 4) can catch up and stay within
# guard_max. The hero still needs to move at least 1 tile to open
# p2 (Return on its own tile cancels p1), so the cap is 1, not 0.
HERO_HOLD_MV = 1

# Hero displacement (run 81): in runs 78/79/80 the hero attacks from
# (9,18) in T7, and by T8 it is at (12,20) -- the T7 enemy phase
# pushes it 3 tiles east, 2 south (the attacking soldiers are all to
# its northwest, so the push direction fits). Verified by calibrating
# the enemy-phase camera off the friend (10,19) and whiteblue (10,18):
# both imply camera (144,312), under which the hero is at (12,20) in
# both runs 78 and 79. The hero's icon is not drawn at all during the
# T8 player phase, so the bot cannot find it by icon; when the hero's
# icon is missing at its tracked tile in T8, try (12,20) instead.
HERO_T8_DISPLACED = (12, 20)

# --- known units ---------------------------------------------------------
FRIENDLIES = ("hero", "friend", "whiteblue")
# ENEMIES is dynamic: the leader plus every soldier the reader finds
# (soldier1..N). The reader matches soldiers as a set, so reinforcement
# waves (s3/s5: a 4th soldier appears in turn 4 of run 11) are returned
# as soldier4+; a fixed tuple would ignore them and fake a victory.
def _is_enemy(k):
    return k == "leader" or k.startswith("soldier")
# MV per friendly (hero measured; others default 4, refined by observation)
MV = {"hero": 4, "friend": 4, "whiteblue": 4}
# weapon max range (Manhattan): the friend's weapon reaches 2
# (run 8: it hit the southern soldier from (5,17) to (5,19));
# hero (short sword) and whiteblue are range 1. choose_dest
# positions each unit within its own range instead of forcing
# everyone adjacent -- the friend need not stand next to a
# soldier to hit it, and standing off keeps it alive longer.
RANGE = {"hero": 1, "friend": 2, "whiteblue": 1}

# Max HP at level 1 (S2 measurements, fd2 verified): hero 42, friend
# 48, whiteblue 50. Used only to display an estimated absolute HP
# next to the measured HP fraction; the fraction is the reliable
# number (a unit that levelled up has a higher max).
MAX_HP = {"hero": 42, "friend": 48, "whiteblue": 50}

class BattleBot:
    def __init__(self, out):
        self.bot = Bot(out)
        self.out = Path(out)
        self.turn = 1
        self.events = []          # (turn, kind, detail) story triggers
        self.n_dlg_before = 0
        self.turn_start_cam = (0, 312)  # last verified-good camera
        self.cur_enemies = {}     # enemies at the last read, for
        # icon-search camera anchors (soldiers do not move during
        # the player's turn)
        self.herb_used = False    # the party carries ONE herb; once it
        # is used (run 48 herb rule) it is gone, so the check runs once
        self.chest_opened = False  # run 94: the (7,13) treasure chest
        # has been opened (the friend went there in T4)
        self.friend_has_herb = False  # run 94: the friend carries the
        # chest herb (the second herb, +40 HP)
        self.chest_herb_used = False  # run 94: the chest herb has been
        # used (the friend healed the hero in T8)
        self.chest_run = False  # run 94: one-shot flag; the friend's
        # T4 action is the chest run to (7,13)
        self.t8_hp = {}  # run 92: T8-start HP fractions (hero/friend/
        # whiteblue), set by log_t8_hp
        self.t9_hp = {}  # run 96: T9-start HP fractions, same method,
        self.t10_hp = {}  # run 106: T10-start HP fractions, same method
        # to quantify the T8 enemy phase damage spread
        self.no_enemies_this_turn = False  # run 95: set when the
        # NO-ENEMIES log fires in this turn (the last enemy is gone
        # and the remaining friendlies are acting to re-trigger the
        # victory hook). If a later read in the SAME turn returns no
        # units at all, it is the endgame read failure (run 94 turn
        # 11), not the run-11 camera drift -- treat it as no-enemies
        # and END, instead of failing loudly.
        self._attacked = False  # run 100: set by attack() when a unit
        # actually attacks (not standby/herb). The act loop resets it
        # before each action; the endgame fix reads it to tell a
        # just-confirmed kill from a camera drift.
        self.enemy_phase_ran = False  # run 59 (coordinator): whether
        # the last END's enemy phase actually ran (ENEMY PHASE banner
        # seen in wait_enemy_phase). Per REA S1-VICTORY-TRIGGER, the
        # banner is the signal of 3ecc: banner up = 3ecc was 0 =
        # waves not exhausted (keep playing); no banner = the turn
        # switch skipped the enemy phase = 3ecc != 0 = waves
        # exhausted (break to post_battle). Set fresh by each
        # wait_enemy_phase call; read by the no-enemies streak logic.

    def enemy_anchors(self):
        """{(name): (icon_idx, pos)} for the icon-search camera
        recovery: soldiers share icon 1153, the leader is 109."""
        out = {}
        for k, v in self.cur_enemies.items():
            if v is None:
                continue
            out[k] = (109 if k == "leader" else 1153, v)
        return out

    # -- low-level helpers ------------------------------------------------
    def log(self, msg):
        self.bot.log(msg)

    def grab(self, name=None):
        return self.bot.grab(name)

    def drain(self, tag=""):
        """Drain any dialogue showing; return pages drained."""
        n = self.bot.drain_dialogue()
        if n:
            self.log("  drained %d dialogue pages %s" % (n, tag))
        return n

    def settle(self, timeout=60, label=""):
        """After an action, poll until the game is back on the map
        with a visible cursor (drains any delayed dialogue such as
        the post-attack 'gained experience' message, which appears a
        moment after the combat resolves). Returns the frame, or None
        on timeout. The timeout is IDLE time: draining a dialogue
        page resets it, so a long story cascade (run 15: the hero's
        attack on a reinforcement soldier played s5+s6+s7+s8, 29
        pages) is not cut off mid-flow; only a screen that shows
        nothing new for the full timeout fails. The boss cut-in (s5)
        is a full-screen image that does NOT auto-advance and is
        classified as 'map' with no cursor; it waits for a key.
        Press SPACE (not Return -- run 13's Returns drove the game
        to the title screen) once the cursor has been missing for
        >3s on a NON-dialogue screen, then keep waiting for the
        dialogue that follows."""
        deadline = time.time() + timeout
        no_cursor_since = None
        stable_since = None
        while time.time() < deadline:
            n = self.drain(label)
            if n:
                # dialogue is flowing: reset the idle deadline
                deadline = time.time() + timeout
            fr = self.grab()
            st = self.state(fr)
            cur = self.cursor_tile(fr)
            if st in ("map", "map_hud") and cur is not None:
                # Require the map+cursor to be STABLE for 2s before
                # returning: after an attack the map can flash up
                # for a single poll before the s5 cut-in starts, and
                # returning on that transient frame makes the next
                # unit read land on the cut-in and fail (run 22).
                if stable_since is None:
                    stable_since = time.time()
                elif time.time() - stable_since >= 2.0:
                    return fr
            else:
                stable_since = None
            if cur is None and st not in ("dialogue_top",
                                          "dialogue_bottom"):
                if no_cursor_since is None:
                    no_cursor_since = time.time()
                elif time.time() - no_cursor_since > 3:
                    if st in ("status_small", "status_full"):
                        # Run 119 (coordinator): a leftover STATUS
                        # WINDOW (run 118 T9 whiteblue: settle timed
                        # out on status_full, Space did nothing, the
                        # status window never closed and the next
                        # units read came back all-None). Space does
                        # not close a status window; Escape does.
                        self.log("  settle (%s): no cursor for 3s on "
                                 "status window, pressing Escape to "
                                 "close it" % label)
                        self.bot.key("Escape", 1.0)
                    else:
                        self.log("  settle (%s): no cursor for 3s, "
                                 "pressing Space to advance cut-in"
                                 % label)
                        self.bot.key("space")
                    no_cursor_since = time.time()
            else:
                no_cursor_since = None
            time.sleep(0.5)
        fr = self.grab()
        self.log("  settle TIMEOUT (%s): state=%s cursor=%s"
                 % (label, self.state(fr), self.cursor_tile(fr)))
        return None

    def state(self, fr):
        return self.bot.state(fr)

    def cursor_tile(self, fr):
        c = self.bot.cursor(fr)
        return (c[1], c[2]) if c else None

    def calibrate_camera(self, fr):
        """Re-calibrate the camera from the friendlies' KNOWN tiles
        (bot.true_pos), using the given frame. Run 82: the icon
        search (recover_camera) mis-set the camera by one tile in T8
        (set it to (96,360) when the true camera is (96,336))
        because the hero's icon is not drawn in T8, so the hero
        anchor never matches and the search settles on a wrong
        camera. The known-position calibration (camera_from_units)
        uses the friend/whiteblue, which ARE drawn in T8, so it gets
        the camera right. Call this after recover_camera and before
        reading the cursor: it overrides a bad icon-search camera.
        No-op when no friendly is readable (camera_from_units
        returns the assumed camera then)."""
        import t5_battle_bot as t5
        import s1_state as st
        reported = {}
        for name, base in (("hero", 1), ("friend", 49),
                           ("whiteblue", 361)):
            t5.CAMX, t5.CAMY = self.bot.cam
            sc, n, idx, tx, ty = t5.match_unit(fr, base)
            frac = sc / n if n else 0
            reported[name] = (tx, ty) if frac >= 0.9 else None
        cam = st.camera_from_units(reported, self.bot.true_pos,
                                   assumed=self.bot.cam)
        if cam != self.bot.cam:
            self.log("camera %s -> %s (known-position cal)"
                     % (self.bot.cam, cam))
            self.bot.cam = cam
        return self.bot.cam

    def read_units(self, name):
        """read_units returns (x, y, score) triples; normalise to
        (x, y) pairs (or None) so tile comparisons work. The camera
        can pan during combat (run 8: a friend's attack moved it to
        (72,360)), and reading units with a stale camera returns
        wrong tiles, which then breaks the next unit's status open
        and the END. Read with the CURRENT camera first (units()
        corrects it via camera_from_units when units are readable);
        only fall back to the terrain measurement when nothing is
        readable, because measure_cam overwrites a good camera with
        the (0,312) default whenever its dirt-patch template does
        not match (run 27 turn 4: after the s5-s8 story the camera
        was (72,216), measure_cam reset it to (0,312) and the
        re-read found nothing)."""
        fr = self.grab(name)
        raw = self.bot.units(str(self.out / name))
        if not any(v is not None for v in raw.values()):
            # Nothing readable: the camera is lost. Recover by
            # matching friendly icons at their known tiles first
            # (run 32/33: the terrain measure_cam false-matched to
            # (0,336) and the re-read found nothing); only fall
            # back to the terrain measurement when the icon search
            # finds nothing.
            if not self.bot.recover_camera(fr, self.enemy_anchors()):
                self.bot.measure_cam(fr)
            raw = self.bot.units(str(self.out / name))
        out = {}
        for k, v in raw.items():
            out[k] = (v[0], v[1]) if v is not None else None
        return out

    def wait_state(self, pred, timeout=15, label=""):
        fr = self.bot.wait_for(pred, timeout=timeout, label=label)
        return fr

    def wait_ring(self, tile, timeout=10, label=""):
        def pred(fr, st):
            return self.cursor_tile(fr) == tile
        fr = self.wait_state(pred, timeout=timeout, label=label)
        if fr is None:
            fr = self.grab()
            self.log("  FAIL ring -> %s (%s): state=%s cursor=%s"
                     % (tile, label, self.state(fr), self.cursor_tile(fr)))
        return fr

    def wait_no_ring(self, timeout=10, label=""):
        def pred(fr, st):
            return self.cursor_tile(fr) is None and st in ("map", "map_hud")
        fr = self.wait_state(pred, timeout=timeout, label=label)
        if fr is None:
            fr = self.grab()
            self.log("  FAIL no-ring (%s): state=%s cursor=%s"
                     % (label, self.state(fr), self.cursor_tile(fr)))
        return fr

    # -- drive to the battle ----------------------------------------------
    def drive_to_battle(self):
        self.bot.start()
        for _ in range(6):
            self.bot.key("Return", 1.5)
        deadline = time.time() + 900
        while time.time() < deadline:
            self.bot.drain_dialogue()
            fr = self.grab()
            if self.bot.frame_match(fr, self.bot.ref138) > 0.90:
                self.log("battle cut-in detected")
                break
            self.bot.key("Return", 0.8)
        else:
            self.log("FAIL: no battle cut-in")
            return False
        # Exp-C-002 race (merged from s1_battle_expC.py): the cut-in
        # frame can fire while a dialogue page (boss pre-battle line,
        # e.g. "什麼！要打架我奉陪……" + ▼) is still up over the
        # deployment map -- the frame matches ref138, so the drain
        # loop breaks, but the HUD never appears until that page is
        # dismissed with Return. Drain WHILE waiting for the HUD
        # (drain only presses Return on a real dialogue page),
        # instead of just waiting. 30 s cap.
        hud = None
        deadline = time.time() + 30
        while time.time() < deadline:
            self.drain("post-cutin")
            fr = self.grab()
            if self.state(fr) == "map_hud":
                hud = fr
                break
            time.sleep(0.5)
        if hud is None:
            self.log("FAIL: no HUD")
            return False
        self.log("HUD up")
        self.drain()
        fr = self.grab()
        self.bot.measure_cam(fr)
        self.log("battle start: state=%s cursor=%s cam=%s"
                 % (self.state(fr), self.cursor_tile(fr), self.bot.cam))
        u = self.read_units("battle-start.png")
        self.log("units: %s" % (u,))
        return True

    # -- herb lifeline (run 48) -------------------------------------------
    def read_unit_hp_fraction(self, name, pos=None):
        """Open `name`'s status window, measure the HP bar fill, close
        it. Returns the HP fraction 0..1, or None if the status window
        did not open or no bar was found. (The bar is measured, not
        OCR'd.) `pos` defaults to the Bot's true_pos for the unit.
        The absolute HP shown next to the fraction uses MAX_HP (level
        1); it is an estimate if the unit levelled up."""
        if pos is None:
            pos = self.bot.true_pos.get(name)
        if pos is None:
            self.log("  hp-read: %s tile unknown" % name)
            return None
        if self.move_ring(pos) != pos:
            self.log("  hp-read: ring did not reach %s" % name)
            return None
        # Run 108 (coordinator): verify the ring is REALLY on the
        # unit's tile before pressing Return -- run 106/107 T10 read
        # friend 0.050 / whiteblue 0.871 deterministically (re-read
        # gave the same values), and the retry frame
        # status-retry-whiteblue-t9.png proved the wrong unit's
        # window can open (a full HP bar = the friend's HP, not
        # whiteblue's). The friend (8,14) and whiteblue (8,15) are
        # adjacent at T10, so a 1-tile ring misread swaps their
        # windows. move_ring already verifies per step, but the
        # camera can drift between the move and the Return; re-grab
        # a fresh frame, re-calibrate, and confirm the cursor tile
        # before opening the window. If it is not on pos, move the
        # ring once more; if it still is not, do not open a window
        # that may belong to another unit.
        # Run 110 (coordinator): EXEMPT (7,13) from the strict
        # verification below -- the chest tile where the friend holds
        # in T8. Run 108/109 diagnosis (S1-HPREAD-713-108.md): the
        # camera calibration drifts ~1 tile in the (7,13)+specific
        # camera combination (chest tile + top row), so the strict
        # check fails even though the ring IS on (7,13), and the
        # friend's T8/T9 HP reads as None -- which then makes the T8
        # herb logic skip the friend (lowest readable whiteblue 0.733
        # > 0.5 threshold), so the second herb is never used. Trust
        # move_ring's return for (7,13) (the run 94-107 behavior).
        # The T10 friend/whiteblue window swap the verification
        # protects against is at (8,14)/(8,15), not (7,13), so the
        # exemption does not weaken the T10 protection.
        if pos != (7, 13):
            _fr0 = self.grab()
            self.calibrate_camera(_fr0)
            if self.cursor_tile(_fr0) != pos:
                self.log("  hp-read: cursor not on %s tile %s; re-moving "
                         "ring once (run 108)" % (name, pos))
                if self.move_ring(pos) != pos:
                    self.log("  hp-read: ring did not reach %s on retry"
                             % name)
                    return None
                _fr0 = self.grab()
                self.calibrate_camera(_fr0)
                if self.cursor_tile(_fr0) != pos:
                    self.log("  hp-read: cursor still not on %s tile %s; "
                             "not opening window (run 108)" % (name, pos))
                    return None
        self.bot.key("Return", 1.0)
        self.drain()
        fr = self.wait_state(lambda fr, st: st == "status_small",
                             timeout=10, label="hp-read-%s" % name)
        if fr is None:
            self.log("  hp-read: TIMEOUT opening status for %s" % name)
            self.bot.key("Escape", 1.0)
            self.drain()
            return None
        frac = hp_fraction(fr)
        maxhp = MAX_HP.get(name)
        self.log("  hp-read: %s HP frac %s"
                 % (name, ("%.3f (~%d/%d)"
                           % (frac, round(frac * maxhp), maxhp)
                           if frac is not None and maxhp else
                           ("%.3f" % frac if frac is not None
                            else "unreadable"))))
        # Run 107 (coordinator): save the status frame used for the
        # measurement, so a misread can be diagnosed from the frame
        # (run 106 T10: friend read 0.050 / whiteblue 0.871, both
        # inconsistent with T9 -- the wrong unit's window may have
        # been open; the retry frame status-retry-whiteblue-t9.png
        # proved the wrong-window case exists, showing a full HP bar
        # = the friend's HP, not whiteblue's).
        try:
            from PIL import Image as _PILImage
            _PILImage.fromarray(fr.astype("uint8")).save(
                self.bot.out / ("hp-read-%s.png" % name))
        except Exception:
            pass
        self.bot.key("Escape", 1.0)
        self.drain()
        return frac

    def read_hero_hp_fraction(self):
        """Open the hero status window, measure the HP bar fill, close
        it. Returns the HP fraction 0..1, or None if the status window
        did not open or no bar was found. (The hero carries the herb;
        the bar is measured, not OCR'd.)"""
        return self.read_unit_hp_fraction("hero")

    def log_t8_hp(self, friendlies, label="T8"):
        """Read all three party members' HP fractions at T8 start
        (before anyone acts) and log them. Run 92 (coordinator):
        the party's HP at T8 start is the key unknown -- the party
        takes 7 turns of damage with only one herb heal in T3, and
        the T8 enemy phase wipes it. Returns a dict name->frac
        (None where unreadable). Run 96 reuses it for the T9 start
        reading (label="T9") to quantify the T8 enemy phase damage
        spread across the party."""
        out = {}
        for name in ("hero", "friend", "whiteblue"):
            out[name] = self.read_unit_hp_fraction(
                name, friendlies.get(name))
        # Run 107/108 (coordinator): consistency check against the
        # previous turn's reading -- run 106 T10 read friend 0.050
        # and whiteblue 0.871, both impossible next to T9 (friend
        # 1.000 with a 2-page enemy phase; whiteblue 0.703, HP cannot
        # rise). The wrong unit's status window was probably open
        # (the retry frame status-retry-whiteblue-t9.png proved that
        # case: a full HP bar = the friend's HP, not whiteblue's).
        # A reading that fell by >0.85 in one enemy phase is
        # re-read once; the re-read (fresh ring move + fresh
        # window) usually lands on the right unit. Run 108: the
        # RISE check was removed -- a rise is usually a herb heal
        # (run 107 false-alarmed on the T9 friend 1.000, which is
        # the legitimate T8 herb heal from 0.347), so only drops
        # are flagged. The corrected value replaces the first one
        # and is logged.
        _prev = None
        if label == "T9":
            _prev = getattr(self, "t8_hp", None)
        elif label == "T10":
            _prev = getattr(self, "t9_hp", None)
        if _prev:
            for _n in ("hero", "friend", "whiteblue"):
                _f = out.get(_n)
                _p = _prev.get(_n)
                if _f is None or _p is None:
                    continue
                if _f < _p - 0.85:
                    self.log("  %s HP %s %.3f inconsistent with prev "
                             "%.3f; re-reading once (run 107)"
                             % (label, _n, _f, _p))
                    _f2 = self.read_unit_hp_fraction(
                        _n, friendlies.get(_n))
                    if _f2 is not None:
                        out[_n] = _f2
                        self.log("  %s HP %s corrected to %.3f "
                                 "(was %.3f; run 107)"
                                 % (label, _n, _f2, _f))
        self.log("  %s HP summary: %s"
                 % (label, ", ".join("%s=%s" % (n, ("%.3f" % f)
                                        if f is not None else "?")
                             for n, f in out.items())))
        return out

    def use_herb(self, hero_pos):
        """Use the herb on the hero per S1-ITEM-MECHANISM.md section 4
        (verified in the correction probe, HP 009 -> 042). Kept as a
        thin wrapper so the hero's T3 herb check calls the same
        sequence it always did."""
        return self.use_herb_on(hero_pos, hero_pos, "hero", "hero")

    def use_herb_on(self, user_pos, target_pos, user_name="hero",
                    target_name="hero"):
        """Use the herb per S1-ITEM-MECHANISM.md section 4 (verified
        in the correction probe, HP 009 -> 042). `user_pos` is the
        unit using the herb (opens status/p1/p2, navigates the item
        menu); `target_pos` is the unit receiving the heal.
        Path: p2 -> Right (item slot) -> Return (submenu 1bbdc) ->
        Up (slot 0 "Use") -> Return (selector 1b932) -> Down x2
        (herb) -> Return (accept) -> target on the target unit ->
        Return. The herb turn costs the user's attack. Run 94:
        the friend (who picked up the chest herb in T4) uses it on
        the hero in T8. Returns True if the sequence completed."""
        if self.move_ring(user_pos) != user_pos:
            self.log("  herb: ring did not reach %s" % user_name)
            return False
        self.bot.key("Return", 1.0)
        self.drain()
        fr = self.wait_state(lambda fr, st: st == "status_small",
                             timeout=10, label="herb-status")
        if fr is None:
            self.log("  herb: status did not open")
            self.bot.key("Escape", 1.0)
            self.drain()
            return False
        self.log("  herb: status open")
        self.bot.key("Up", 1.0)
        self.drain()
        p1cur = None
        for _ in range(10):
            fr = self.grab()
            p1cur = self.cursor_tile(fr)
            if p1cur is not None:
                break
            time.sleep(0.5)
        if p1cur is None:
            self.log("  herb: no cursor in p1")
            self.bot.key("Escape", 1.0)
            self.drain()
            return False
        self.log("  herb: p1 cursor at %s (%s at %s)"
                 % (p1cur, user_name, user_pos))
        # Occupied tiles (run 63): friendlies (true_pos) + enemies
        # + blacklist. The p1 cursor must be moved off ANY bad tile
        # before Return, not just the hero's own tile.
        occ = set(self.bot.true_pos.values())
        occ |= set(getattr(self, "cur_enemies", {}).values())
        occ |= set(BLOCKED_TILES)
        if p1cur == user_pos or p1cur in occ:
            # The p1 cursor sometimes lands ON the hero's tile
            # (the Status-Up double-read quirk: it lands one tile
            # north or on the hero, non-deterministically). Return
            # on the unit's own tile CANCELS p1 back to map instead
            # of opening p2 -- that is why the herb failed in run
            # 53 turn 5 (p1 cursor at (7,14), hero at (7,14)).
            # Run 62 turn 3: the quirk put the cursor on (6,15),
            # which is occupied by soldier2 -- Return there does
            # not open p2 either, so the herb failed with the hero
            # at 9/42 HP. Move the ring one step to an adjacent
            # empty tile first, so the Return walks and opens p2.
            # Never step onto a blacklisted tile (run 54: the step
            # picked (7,13) again even though it was blacklisted --
            # this selection did not consult BLOCKED_TILES, so the
            # herb failed in turn 5 exactly as in run 53).
            moved = None
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                t = (user_pos[0] + dx, user_pos[1] + dy)
                if not (0 <= t[0] < 24 and 0 <= t[1] < 24):
                    continue
                if t in occ:
                    continue
                if self.move_ring(t, max_steps=4) == t:
                    moved = t
                    break
            if moved is None:
                self.log("  herb: no adjacent empty tile to step to")
                self.bot.key("Escape", 1.0)
                self.drain()
                return False
            self.log("  herb: p1 cursor was on %s, stepped to %s"
                     % (p1cur, moved))
            p1cur = moved
        self.bot.key("Return", 2.0)
        self.drain()
        fr = self.wait_no_ring(timeout=10, label="herb-p2")
        if self.cursor_tile(fr) is not None:
            self.log("  herb: p2 did not open (ring still at %s)"
                     % (self.cursor_tile(fr),))
            self.bot.key("Escape", 1.0)
            self.settle(timeout=8, label="herb-cancel-p1")
            return False
        self.grab("herb-p2.png")
        self.log("  herb: p2 open")
        self.bot.key("Right", 1.0)
        self.drain()
        self.bot.key("Return", 1.0)
        self.drain()
        self.grab("herb-submenu.png")
        self.log("  herb: submenu open (should be 4-slot 1bbdc)")
        self.bot.key("Up", 1.0)
        self.drain()
        self.bot.key("Return", 1.0)
        self.drain()
        self.grab("herb-selector.png")
        self.log("  herb: selector open (1b932)")
        self.bot.key("Down", 0.6)
        self.bot.key("Down", 0.6)
        self.drain()
        self.grab("herb-selector-herb.png")
        self.bot.key("Return", 1.0)
        self.drain()
        self.grab("herb-after-accept.png")
        self.log("  herb: herb selected, target selection next")
        u = self.read_units("herb-target-start.png")
        if u.get(target_name) is not None:
            target_pos = u[target_name]
        self.log("  herb: %s now at %s" % (target_name, target_pos))
        fr = self.grab()
        cur = self.cursor_tile(fr)
        self.log("  herb: target cursor at %s (%s at %s)"
                 % (cur, target_name, target_pos))
        if cur is not None and cur != target_pos:
            reached = self.move_ring(target_pos, max_steps=10)
            if reached is None:
                self.log("  herb: could not move target cursor to %s" % target_name)
                self.bot.key("Escape", 1.0)
                self.drain()
                return False
        self.bot.key("Return", 2.0)
        self.drain()
        self.grab("herb-after-target.png")
        self.log("  herb: target confirmed")
        return True

    # -- ring movement (map state and p1 share the same ring) --------------
    def _bfs_path(self, start, target, occupied):
        """Shortest tile path from start to target avoiding
        `occupied` tiles (start and target are treated as free).
        Returns a list [start, ..., target], or None if unreachable.
        Run 63: move_ring needs a path around units, not a straight
        line through them."""
        if start == target:
            return [start]
        banned = set(occupied) - {start, target}
        prev = {start: None}
        frontier = [start]
        while frontier:
            nxt_frontier = []
            for (x, y) in frontier:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    t = (x + dx, y + dy)
                    if not (0 <= t[0] < 24 and 0 <= t[1] < 24):
                        continue
                    if t in prev or t in banned:
                        continue
                    prev[t] = (x, y)
                    if t == target:
                        path = [target]
                        node = target
                        while prev[node] is not None:
                            node = prev[node]
                            path.append(node)
                        path.reverse()
                        return path
                    nxt_frontier.append(t)
            frontier = nxt_frontier
        return None

    def _poll_cursor(self, retries=5, delay=0.5):
        """Poll for a visible cursor, grabbing a FRESH frame each
        time. Returns the cursor tile, or None if it stays invisible
        across all retries. The ring can flicker (run 66 turn 6:
        the cursor was recovered at (8,17) and 1.77s later a fresh
        grab read no cursor -- three "no cursor visible" in one
        turn) -- a single grab may catch it off, so one None must
        not kill the move. Re-reading the same frame would repeat
        the same miss, so every poll grabs anew.
        """
        for _ in range(retries):
            time.sleep(delay)
            fr = self.grab()
            self.bot.recover_camera(fr, self.enemy_anchors())
            # Run 82: same known-position re-calibration as move_ring
            # (icon search can mis-set the camera one tile off).
            self.calibrate_camera(fr)
            cur = self.cursor_tile(fr)
            if cur is not None:
                return cur
        return None

    def move_ring(self, target, max_steps=12, occupied=None):
        """Move the ring to `target` one tile per key, verifying each
        step. Returns the tile actually reached (or None on failure).
        occupied: optional set of tiles the ring must not step on.
        When given, the next step follows a BFS path around those
        tiles instead of the greedy straight line (run 63: run 62
        turn 3 the whiteblue's ring tried to step onto (6,16), the
        tile the friend had just moved to, and got blocked twice --
        the straight line from its p1 cursor (7,16) to its
        destination (5,17) runs straight through (6,16), even
        though choose_dest's BFS had routed around it). Falls back
        to the greedy axis when no BFS path exists."""
        last_cur = None
        stuck = 0
        for _ in range(max_steps):
            fr = self.grab()
            # Correct the camera from friendly icons before reading
            # the ring: the camera pans as units act, and a stale
            # camera makes a ring that IS on the target read as a
            # wrong tile (run 35/36 turn 4: the ring was on the
            # friend (7,15) but read as (7,14)/(7,12) because
            # self.cam was still the turn-start (72,192) while the
            # true camera had panned to (72,264)). The icon search
            # is safe here (needs >= 2 icon matches); the units()
            # call that did this before corrupted the camera in run
            # 30 because read_units noise voted wrong.
            self.bot.recover_camera(fr, self.enemy_anchors())
            # Run 82: recover_camera (icon search) can mis-set the
            # camera by one tile when an anchor icon is not drawn
            # (T8 hero); re-calibrate from the friendlies' KNOWN
            # tiles before reading the cursor, so a bad icon-search
            # camera does not make the ring read one tile off.
            self.calibrate_camera(fr)
            cur = self.cursor_tile(fr)
            if cur is None:
                # Run 67: do not give up on a single None -- the
                # ring can flicker (run 66 turn 6: recovered at
                # (8,17), 1.77s later a fresh grab read no cursor).
                # Poll a few times, each with a fresh frame, and
                # only fail if it stays invisible.
                cur = self._poll_cursor()
                if cur is None:
                    self.log("  move_ring: no cursor visible")
                    return None
            if cur == target:
                return cur
            # Guard: if the read ring tile has not changed across
            # several steps despite keypresses, the read is a
            # phantom (a terrain feature scoring as a ring) and the
            # real ring is wandering off-screen with the camera
            # following it (run 32/33/34 turn 4: the read stuck at
            # (7,14) while the keys drove the camera to an empty
            # map region). Stop pressing keys instead of wandering.
            if cur == last_cur:
                stuck += 1
                if stuck >= 3:
                    self.log("  move_ring: ring read stuck at %s "
                             "(%d steps); aborting" % (cur, stuck))
                    return None
            else:
                stuck = 0
            last_cur = cur
            dx, dy = target[0] - cur[0], target[1] - cur[1]
            # Next step: BFS around occupied tiles when an occupied
            # set is given, else the greedy axis with the larger gap.
            k = None
            nxt = None
            if occupied is not None:
                path = self._bfs_path(cur, target, occupied)
                if path is not None and len(path) >= 2:
                    nxt = path[1]
                    sx, sy = nxt[0] - cur[0], nxt[1] - cur[1]
                    k = ("Right" if sx > 0 else "Left") if sx != 0 \
                        else ("Down" if sy > 0 else "Up")
            if nxt is None:
                # prefer the axis with the larger gap
                if abs(dx) >= abs(dy):
                    k, nxt = ("Right", (cur[0] + 1, cur[1])) if dx > 0 else \
                             ("Left", (cur[0] - 1, cur[1]))
                else:
                    k, nxt = ("Down", (cur[0], cur[1] + 1)) if dy > 0 else \
                             ("Up", (cur[0], cur[1] - 1))
            self.bot.key(k, 0.7)
            self.drain()
            fr = self.wait_ring(nxt, timeout=6, label="ring-%s" % (nxt,))
            if fr is None:
                # The ring did not reach nxt. Before concluding it
                # is blocked, refresh the camera: the camera pans
                # as the ring moves toward the screen edge, and a
                # stale camera makes a moved ring read as the old
                # tile forever (run 25/26 turn 7: the ring 'stuck'
                # on (10,13) while the whiteblue sat at (10,14)).
                fr = self.grab("move-ring.png")
                # Refresh the camera with the unit-icon search
                # first (the terrain measure_cam false-matches in
                # battle frames and can jump the camera to an empty
                # region, run 32/33/34).
                if not self.bot.recover_camera(fr, self.enemy_anchors()):
                    self.bot.measure_cam(fr)
                self.bot.units(str(self.out / "move-ring.png"))
                cur2 = self.cursor_tile(fr)
                if cur2 == nxt:
                    # it did move; the stale camera hid it
                    continue
                if cur2 == cur:
                    # try the other axis
                    if abs(dx) >= abs(dy):
                        k2, nxt2 = (("Down", (cur[0], cur[1] + 1))
                                    if dy > 0 else
                                    ("Up", (cur[0], cur[1] - 1)))
                    else:
                        k2, nxt2 = (("Right", (cur[0] + 1, cur[1]))
                                    if dx > 0 else
                                    ("Left", (cur[0] - 1, cur[1])))
                    self.bot.key(k2, 0.7)
                    self.drain()
                    fr = self.wait_ring(nxt2, timeout=6,
                                        label="ring-%s" % (nxt2,))
                    if fr is None:
                        self.log("  ring blocked at %s (tried %s, %s)"
                                 % (cur, k, k2))
                        return cur
                    continue
                return cur2
        fr = self.grab()
        return self.cursor_tile(fr)

    def select_unit_by_escape(self, name, pos, max_presses=12):
        """Select a unit by cycling the map selection with Escape
        (in the Map state Escape moves the ring to the next unit in
        map order). Used when move_ring cannot reach the unit's
        tile: the ring reading can be a false positive that never
        moves (run 25/26/28 turn 7: the ring 'stuck' on (10,13)
        while the whiteblue sat at (10,14)), so tile-by-tile
        movement hammers the wrong tile. Returns True when the ring
        lands on `pos`.
        Fix 4 (run 88): confirm map state before cycling. Escape
        in a menu closes the menu instead of cycling the unit
        selection, so cycling from a non-map state wastes presses
        and can leave the bot in the wrong state. If a menu/p2 is
        open, close it first. (MenuA classifies as 'map', so this
        cannot catch it -- the loop's repeated Escapes already
        handle that case.)"""
        fr = self.grab()
        if self.state(fr) not in ("map", "map_hud"):
            self.log("  Escape-cycling: not in map state (%s); "
                     "closing menu first" % self.state(fr))
            self.bot.key("Escape", 1.0)
            self.drain()
        for i in range(max_presses):
            fr = self.grab()
            cur = self.cursor_tile(fr)
            if cur == pos:
                self.log("  Escape-cycling selected %s at %s after %d "
                         "presses" % (name, pos, i))
                return True
            self.bot.key("Escape", 0.8)
            self.drain()
        fr = self.grab()
        self.log("  Escape-cycling did not reach %s at %s (ring at %s)"
                 % (name, pos, self.cursor_tile(fr)))
        return False

    def _icon_at(self, pos, name):
        """Is the named unit's icon actually at tile `pos`?
        Returns True (icon present), False (tile is on-screen but
        the icon is clearly absent), or None (tile is off-screen
        or the match is ambiguous, cannot verify). A dead/moved
        unit leaves a stale fpos tile, and Return on an empty
        tile opens MenuA (or nothing), not the status window --
        the bot then logs a misleading "status did not open" and
        wastes the turn. Run 65 turn 8: the friend died in the
        turn-7 enemy phase, but fpos still said (10,16); the icon
        matches nowhere in the turn-8 frames (best 0.29) and the
        tile shows only terrain. A live unit scores ~1.0; only a
        clear absence (< 0.5) counts as False, so a greyed or
        partially occluded icon does not trigger a false skip.
        """
        import t5_battle_bot as t5
        base = {"hero": 1, "friend": 49, "whiteblue": 361}[name]
        fr = self.grab()
        camx, camy = self.bot.cam
        sx = 4 + pos[0] * 24 - camx
        sy = 4 + (pos[1] - 1) * 24 - camy + 18
        if sx < 0 or sx + 24 > 320 or sy < 0 or sy + 24 > 200:
            return None  # off-screen, cannot verify
        icons = t5.load_icons()
        best = 0.0
        for icon_idx in (base - 1, base, base + 1):
            if icon_idx < 0 or icon_idx >= len(icons):
                continue
            rgb, mask = icons[icon_idx]
            rgb = np.asarray(rgb).astype(int)
            mask = np.asarray(mask)
            n = int(mask.sum())
            if n == 0:
                continue
            for dy in (-1, 0, 1):
                iy = sy + dy
                if iy < 0 or iy + 24 > 200:
                    continue
                crop = fr[iy:iy + 24, sx:sx + 24]
                if crop.shape != (24, 24, 3):
                    continue
                eq = np.all(crop == rgb, axis=2)
                frac = int((eq & mask).sum()) / n
                if frac > best:
                    best = frac
        if best >= 0.9:
            return True
        if best < 0.5:
            return False
        return None  # ambiguous, do not skip

    def _find_unit_tile(self, name):
        """Full-map search for the named unit's icon (run 80).
        Returns the tile where the icon matches at >= 0.9, or None
        if it is not drawn anywhere in the current frame. Uses the
        current camera (t5_battle_bot.match_unit searches all tiles
        under it). A unit that moved (stale fpos) is found at its
        true tile; a unit whose icon is not drawn at all (run 78/79
        turn 8: the hero's icon vanishes after the friend's standby
        and is absent from every T8 player-phase frame) returns None.
        """
        import t5_battle_bot as t5
        base = {"hero": 1, "friend": 49, "whiteblue": 361}[name]
        # Sync the t5 module camera to the bot's camera first
        # (match_unit reads the module globals, not self.bot.cam).
        t5.CAMX, t5.CAMY = self.bot.cam
        fr = self.grab()
        score, n, icon_idx, tx, ty = t5.match_unit(fr, base)
        if n and score / n >= 0.9:
            return (tx, ty)
        return None

    # -- one unit's action -------------------------------------------------
    def act_unit(self, name, pos, enemies, occupied, focus=None,
                 guard=None, prefer_leader=False, friendlies=None):
        """Act with friendly `name` currently at `pos` (true tile).
        enemies: dict of enemy name -> tile. occupied: set of all
        unit tiles (friendlies + enemies). focus: the one soldier
        the whole party is concentrating on this turn (focus fire:
        spreading attacks across three soldiers lets them all survive
        and counterattack, which wiped the party in run 6 turn 2).
        friendlies: dict of friendly name -> tile (the turn's
        tracked positions), used by the hero's formation check.
        Returns the new tile of the unit, or None if the action
        failed."""
        self.log("turn %d: act %s at %s; enemies %s"
                 % (self.turn, name, pos, enemies))
        # Run 97 (coordinator): if the unit is on the top row of the
        # viewport, the game does not draw its icon (run 96
        # diagnosis: friend at (7,13) with cam (0,312) is on the top
        # row, icon not drawn, Escape-cycling fails, status won't
        # open; run 95 T6 with cam (96,288) put the friend at screen
        # y=28 and it WAS drawn). Scroll the camera up one tile
        # first by moving the ring to the tile above the unit, so the
        # unit lands on the second row and its icon is drawn.
        # move_ring re-calibrates the camera as it goes. Only
        # triggers on the top row; a failed scroll falls through to
        # the existing icon/cycling fallbacks below.
        top_row = self.bot.cam[1] // 24
        if pos[1] == top_row and pos[1] > 0:
            self.log("  %s on top row (y=%d, cam_y=%d); scrolling camera "
                     "up one tile so its icon is drawn"
                     % (name, pos[1], self.bot.cam[1]))
            self.move_ring((pos[0], pos[1] - 1), max_steps=10,
                           occupied=occupied)
        # 1. move the map ring to the unit, Return -> status window
        # Run 66 (mode 1): verify the unit is actually at its
        # tracked tile before acting. A dead/moved unit leaves a
        # stale fpos tile; Return on an empty tile opens MenuA (or
        # nothing), not the status, and the bot logs a misleading
        # "status did not open". Run 65 turn 8: the friend died in
        # the turn-7 enemy phase, but fpos still said (10,16); the
        # icon matches nowhere in the turn-8 frames (best 0.29).
        # Only a clear on-screen absence skips the unit; an
        # off-screen or ambiguous tile proceeds as before.
        if self._icon_at(pos, name) is False:
            # Run 80: the icon can be missing because the unit MOVED
            # (stale fpos), not because it is dead. Before trying
            # Escape-cycling, do a full-map icon search: if the unit
            # is drawn at a different tile, correct `pos` to the true
            # tile and act from there. Run 79 turn 8: the hero's icon
            # is not drawn anywhere in the T8 player phase (best 0.335
            # across a 32-camera sweep), so the search returns None
            # and we fall back to the tracked tile (run 79 behaviour:
            # try the status anyway).
            found = self._find_unit_tile(name)
            if found is not None and found != pos:
                self.log("  %s icon not at tracked %s; full-map search "
                         "found it at %s; correcting" % (name, pos, found))
                pos = found
            elif found is None:
                self.log("  %s icon not drawn anywhere in frame "
                         "(full-map search); using tracked %s"
                         % (name, pos))
            # Run 73: the icon can be missing even though the unit
            # is alive and at its tile -- run 71/72 turn 8: the
            # whiteblue's icon is not drawn after the friend's
            # standby (best match 0.198 anywhere in the frame; the
            # tile is bare dirt), but it reappears in the enemy
            # phase, so it is alive. Do not skip on the icon alone:
            # try Escape-cycling (which selects by the ring, not
            # the icon) first.
            self.log("  %s icon missing at %s; trying Escape-cycling"
                     % (name, pos))
            if not self.select_unit_by_escape(name, pos):
                # Run 79: Escape-cycling ALSO fails on a live unit --
                # run 78 turn 8: the hero's icon is not drawn at
                # (9,18) (bare dirt, best match 0.335) and cycling
                # failed 12 times, but the hero is alive (its icon
                # reappears at frac 1.000 in the T8 enemy phase).
                # Do NOT skip here: fall through and try opening the
                # status window at the tracked tile. The status window
                # is the ground truth for alive-and-here (Return on
                # a friendly tile opens it; on an empty/dead tile it
                # opens MenuA or nothing, which the status retry
                # below handles and then skips). Skipping on the icon
                # alone wastes a live unit's whole turn.
                self.log("  %s Escape-cycling failed; trying status "
                         "anyway (icon may be undrawn, not dead)"
                         % name)
                # Run 81: the hero is displaced in the T7 enemy phase
                # from (9,18) to (12,20) (verified in runs 78/79 by
                # camera calibration off the friend/whiteblue). In T8,
                # if the hero's icon is missing at the tracked (9,18)
                # and cycling failed, the tracked tile is stale -- try
                # the displaced tile instead. The fall-through below
                # then moves the ring to (12,20) and Returns there; if
                # the status opens, the hero acts from (12,20); if not,
                # the status retry fails and the hero is skipped (per
                # the run-81 decision: try (12,20), skip if it fails).
                if name == "hero" and self.turn == 8 and pos == (9, 18):
                    self.log("  hero T8: tracked (9, 18) is stale "
                             "(displaced to %s); trying it instead"
                             % (HERO_T8_DISPLACED,))
                    pos = HERO_T8_DISPLACED
        # Pass occupied so the ring BFSes around units instead of
        # straight-lining through a tile a teammate just moved to
        # (run 63; run 62 turn 3 whiteblue's ring got blocked on
        # (6,16), the tile the friend had just moved to).
        if self.move_ring(pos, occupied=occupied) != pos:
            self.log("  move_ring missed %s at %s; trying Escape-cycling"
                     % (name, pos))
            if not self.select_unit_by_escape(name, pos):
                self.log("  FAIL: ring did not reach %s at %s" % (name, pos))
                # Fix 3 (run 88): the ring is lost -- recover the
                # cursor before giving up, so the next unit does not
                # inherit a lost cursor (run 84 T8: after the friend
                # failed, whiteblue's ring could not be found).
                self.recover_cursor()
                return None
        self.bot.key("Return", 1.0)
        self.drain()
        fr = self.wait_state(lambda fr, st: st == "status_small",
                             timeout=10, label="status-%s" % name)
        if fr is None:
            self.log("  FAIL: status did not open for %s" % name)
            # Run 66 (mode 2): the window may have opened late
            # (run 64 turn 7: after-friend-t7.png shows the status
            # window open AFTER the retry failed). Check once before
            # pressing Escape -- if it is open now, use it instead
            # of closing it and retrying.
            fr_late = self.grab()
            if self.state(fr_late) == "status_small":
                self.log("  status open (late) for %s" % name)
                fr = fr_late
            else:
                # The Return may have opened MenuA instead (the tile is
                # empty because the unit's tracked tile is stale -- run
                # 18/19 turn 5: the friend was knocked off (6,15) in the
                # enemy phase). MenuA is classified as 'map', so the
                # state check cannot tell it apart: press Escape
                # unconditionally to close whatever opened (on the real
                # map it only cycles the unit selection, which the next
                # read recovers from) so the bot is not stuck in a menu.
                self.bot.key("Escape", 1.0)
                self.drain()
                # Run 70: the game may be in the p2 menu, not Map
                # (the retry frames show the p2 boxes with the
                # cursor hidden; p2 classifies as "map", so the bot
                # cannot tell them apart). A single Escape does not
                # reliably close p2 (the run 64/67/68/69 retry frames
                # still show it). Poll for a visible cursor -- in
                # clean Map state the cursor is visible, in p2 it is
                # hidden. If it stays hidden, press Escape again
                # (up to 3 times) until the cursor reappears,
                # confirming clean Map state, before re-reading the
                # map and retrying. Do not move the ring while p2 is
                # open: in p2 the direction keys change the menu
                # selection instead of moving the ring, and Return
                # confirms a p2 option instead of opening the status.
                for _esc in range(3):
                    cur0 = self._poll_cursor()
                    if cur0 is not None:
                        break
                    self.log("  status retry: cursor still hidden; "
                             "pressing Escape again (%d/3)" % (_esc + 1))
                    self.bot.key("Escape", 1.0)
                    self.drain()
                # Run 64 (coordinator): retry once before abandoning
                # the turn -- re-read the map for the unit's CURRENT
                # tile (the tracked tile may be stale after the enemy
                # phase; run 63 turn 7 the friend's status timed out
                # at its tracked tile (10,16)), then open the status
                # from there. If the fresh read cannot find the unit,
                # retry from the tracked tile in case the Return was
                # just eaten (timing).
                u_retry = self.read_units("status-retry-%s-t%d.png"
                                          % (name, self.turn))
                retry_pos = u_retry.get(name) or pos
                self.log("  status retry for %s at %s (tracked %s)"
                         % (name, retry_pos, pos))
                # Run 71: the status may already be open by now
                # (it opened late, after the first late-open check
                # -- run 70's retry frame shows status_small with
                # the friend at (10,18)). If so, use it directly:
                # do NOT move the ring (direction keys close the
                # status) and do NOT press Return. Jump straight to
                # step 2 (Up -> p1).
                fr_retry = self.grab()
                if self.state(fr_retry) == "status_small":
                    self.log("  status open (late, retry) for %s" % name)
                    ok = True
                else:
                    ok = False
                    # Run 65: the ring can vanish after the Escape closes
                    # a status window (run 64 turn 7: the friend's retry
                    # frame is map state with NO cursor visible, so
                    # move_ring returned None without ever pressing
                    # Return -- the retry never actually retried).
                    # Recover a visible cursor first (camera re-sync +
                    # Escape cycling, the same routine the END uses for
                    # exactly this failure), then move the ring to the
                    # unit. (Its log lines say "END cursor" -- that is
                    # just the shared routine's label.)
                    cur = self.recover_cursor()
                    if cur is not None:
                        # Run 71: verify the re-read tile before
                        # moving the ring to it. The re-read can be
                        # off by a tile when the camera was mis-set
                        # (run 70: the p2-aware poll set cam
                        # (72,384), so read_units read the friend at
                        # (10,19) instead of (10,18)). recover_cursor
                        # re-syncs the camera, so check the icon now,
                        # with the corrected camera. If the unit is
                        # definitely not at retry_pos, fall back to
                        # the tracked tile.
                        icon_ok = self._icon_at(retry_pos, name)
                        if icon_ok is False and retry_pos != pos:
                            self.log("  status retry: %s not at %s "
                                     "(icon missing); falling back to "
                                     "tracked %s" % (name, retry_pos, pos))
                            retry_pos = pos
                    if cur is not None and self.move_ring(
                            retry_pos, occupied=occupied) == retry_pos:
                        self.bot.key("Return", 1.0)
                        self.drain()
                        fr = self.wait_state(
                            lambda fr, st: st == "status_small",
                            timeout=10, label="status-retry-%s" % name)
                        if fr is None:
                            # Run 69: the first Return may be eaten (it
                            # can land in the transition animation after
                            # the previous unit's action). Press Return a
                            # second time, 1s later, and wait again
                            # before giving up. (fd2's hypothesis; the
                            # run-66 double-Return never got a chance
                            # because the cursor flicker killed the retry
                            # at move_ring -- the cursor is fixed now.)
                            self.log("  status retry: 1st Return did not "
                                     "open it; pressing Return again")
                            self.bot.key("Return", 1.0)
                            self.drain()
                            fr = self.wait_state(
                                lambda fr, st: st == "status_small",
                                timeout=10,
                                label="status-retry2-%s" % name)
                        ok = fr is not None
                if not ok:
                    self.log("  FAIL: status retry failed for %s" % name)
                    self.bot.key("Escape", 1.0)
                    self.drain()
                    return None
                pos = retry_pos
        self.log("  status open for %s" % name)
        # 2. Up -> p1 (double-read may land the ring one tile north;
        #    read the actual cursor instead of assuming it). Wait for
        #    the ring to appear instead of a single grab: the game
        #    may still be transitioning out of the status window
        #    when the first frame is read (run 30 turn 2: the
        #    friend's p1 failed on a single None read).
        # Fix 6 (run 92): if the p1 cursor never appears, retry the
        # p1 entry once instead of failing the whole turn. Run 91 T8
        # whiteblue: Escape-cycling selected the unit and the status
        # opened, but the p1 ring never appeared (10 polls + camera
        # re-sync). The retry Escapes back to the map, recovers the
        # cursor, re-opens the status for the same unit, and enters
        # p1 again. One retry only; if it also fails, the turn is
        # lost as before.
        p1cur = None
        for _attempt in range(2):
            if _attempt > 0:
                self.log("  p1 retry %d for %s (cursor lost on first "
                         "entry)" % (_attempt, name))
                self.bot.key("Escape", 1.0)
                self.drain()
                self.recover_cursor()
                if self.move_ring(pos, occupied=occupied) != pos:
                    if not self.select_unit_by_escape(name, pos):
                        self.log("  p1 retry: ring did not reach %s "
                                 "at %s" % (name, pos))
                        break
                self.bot.key("Return", 1.0)
                self.drain()
                fr = self.wait_state(
                    lambda fr, st: st == "status_small",
                    timeout=10, label="status-retry-%s" % name)
                if fr is None:
                    self.log("  p1 retry: status did not reopen for %s"
                             % name)
                    break
            self.bot.key("Up", 1.0)
            self.drain()
            for _i in range(10):
                fr = self.grab()
                p1cur = self.cursor_tile(fr)
                if p1cur is not None:
                    break
                # Mid-poll camera re-sync (whiteblue p1 failures, B lane
                # run 3 T7 / mainline run 45 T5): the enemy phase can pan
                # the camera, and a stale camera makes a visible ring
                # read as absent. Re-sync once before giving up.
                if _i == 4:
                    self.bot.recover_camera(fr, self.enemy_anchors())
                time.sleep(0.5)
            if p1cur is not None:
                break
        if p1cur is None:
            self.log("  FAIL: no cursor in p1 for %s" % name)
            # Clean up before giving up: the status window or p1 may
            # still be open, and the next unit's move_ring assumes a
            # clean map. Escape back to the map so the turn can go on.
            self.bot.key("Escape", 1.0)
            self.drain()
            # Fix 3 (run 88): the cursor is genuinely missing --
            # recover it before giving up so the next unit starts
            # from a visible cursor.
            self.recover_cursor()
            return None
        self.log("  p1 cursor at %s (unit at %s)" % (p1cur, pos))
        # 3. choose a destination: an enemy-adjacent tile reachable
        #    within MV, else walk toward the nearest enemy up to MV.
        #    guard_max (run 49): non-hero units must stay within 3
        #    tiles of the hero -- run 48 turn 5 the friend drifted
        #    to (8,15), 5 tiles from the hero (3,13), and was killed
        #    isolated in the turn-6 enemy phase. The hero itself is
        #    the guard anchor and is not capped by guard_max; instead
        #    it holds (run 52): at most HERO_HOLD_MV tiles a turn,
        #    so the anchor does not outrun the friend/whiteblue
        #    (run 51 turn 5 the friend started 6 tiles away and
        #    could not reach any attackable tile).
        #    Formation check (run 52, fd2 refinement): before the
        #    hero acts, look at the formation -- if a teammate is
        #    already >3 tiles away, the hero moves TOWARD that
        #    teammate (regroup, full MV, so the gap actually closes)
        #    and does NOT chase the enemy; only when the formation
        #    is tight does the hero chase (at the HERO_HOLD_MV cap).
        #    guard_max pulls a drifted unit back after the fact;
        #    this stops the spread before it happens. Goal: all
        #    three units act every turn, no more 1-vs-many turns.
        regroup = None
        hero_mv = HERO_HOLD_MV
        if name == "hero" and self.turn == 10:
            # Run 106/107 (coordinator): T10 the hero needs full MV
            # -- run 106 to reach a tile adjacent to (8,16), run 107
            # to retreat south to (10,12) (3 steps from (9,14)).
            # HERO_HOLD_MV=1 cannot reach either. Use full MV in T10
            # only; the party is already clustered (hero (9,14),
            # friend (8,14), whiteblue (8,15)), so the move does not
            # break the formation.
            hero_mv = MV.get("hero", 4)
            self.log("  hero T10 full MV (run 106/107: reach T10 dest)")
        if name == "hero" and friendlies and self.turn >= 2:
            # regroup only from turn 2 on (run 53): the turn-1
            # deployment spread is normal -- whiteblue starts 7
            # tiles away at (11,17) and walks toward the hero on
            # its own turn 1 action. In run 52 the hero chased
            # that deployment tile in turn 1 and dragged the whole
            # party to the northeast corner next to the leader,
            # far from the central/west area where the soldiers
            # converge. Only from turn 2 is a >3-tile gap real
            # drift.
            far = [(abs(pos[0] - tp[0]) + abs(pos[1] - tp[1]), tn, tp)
                   for tn, tp in friendlies.items()
                   if tn != "hero" and tp is not None]
            far = [x for x in far if x[0] > 3]
            if far:
                far.sort(reverse=True)
                regroup = far[0][2]
                hero_mv = MV.get("hero", 4)
                self.log("  hero regroup: %s is %d away at %s, "
                         "moving toward them (not chasing)"
                         % (far[0][1], far[0][0], far[0][2]))
        # Run 108 (coordinator): relax guard_max to 6 in T10 only.
        # Run 107 proved guard_max=3 binds the party together: when
        # the hero retreated to (10,12), whiteblue (d=5) and friend
        # (d=4) were both outside guard 3, so whiteblue retreated
        # to (10,13) instead of attacking (7,15) and the friend's
        # p2 failed once. With guard 6, whiteblue (d=5) and friend
        # (d=4) stay in guard and attack from their T10 tiles, while
        # the hero still retreats to (10,12) and standby. Other
        # turns keep guard 3.
        _gmax = 6 if self.turn == 10 else 3
        dest = self.choose_dest(pos, p1cur, enemies,
                                hero_mv if name == "hero"
                                else MV.get(name, 4),
                                occupied, focus,
                                rng=RANGE.get(name, 1),
                                guard=guard,
                                prefer_leader=prefer_leader,
                                regroup=regroup,
                                exclude=(FRIEND_AVOID_TILES
                                         if name == "friend" else None),
                                guard_max=(_gmax if (guard is not None
                                                and name != "hero")
                                          else None),
                                safe_only=False,
                                retreat=False)
        if getattr(self, "chest_run", False):
            # Chest run (run 94): consume the one-shot flag on the
            # first act_unit call after it is set (the friend's T4
            # action). Override the destination to (7,13): it is in
            # BLOCKED_TILES, so choose_dest would never pick it, but
            # _bfs_path treats the target as free, so the ring can
            # path onto it. The friend then standbys at (7,13) (p2
            # attack disabled -- no enemy adjacent) and the chest
            # dialogue triggers in the settle.
            self.chest_run = False
            if name == "friend" and self.turn == 4 and not self.chest_opened:
                dest = (7, 13)
                self.log("  chest run: friend dest overridden to (7, 13)")
        if name == "hero" and self.turn == 10:
            # Run 107 (coordinator, diagnosis (b)): T10 hero RETREATS
            # -- run 106 proved one hero attack cannot kill a
            # full-HP soldier (AP 16 vs ~35 HP; the hero attacked
            # (8,16) and it survived), so the hero does NOT attack
            # (8,16). It retreats south out of the (8,16) soldier's
            # reach (MV 4 + range 1 = 5 tiles) and out of the
            # northern wave's reach, and standbys. The full-HP
            # friend (48) tanks in front. Retreat targets, in
            # order: (10,12) (6 from (8,16), 3 from (9,14)), then
            # (10,11), (11,12), (11,11) -- all >5 from (8,16), all
            # with no enemy in hero range 1, so p2 attack is
            # disabled and the hero standbys. The hero's full MV
            # (run 106) is kept so it can reach the retreat tile.
            # If no retreat tile is free, fall back to choose_dest.
            _retreat = [(10, 12), (10, 11), (11, 12), (11, 11)]
            for _c in _retreat:
                if (_c != pos and _c not in occupied
                        and _c not in BLOCKED_TILES):
                    dest = _c
                    self.log("  T10 hero retreats to %s "
                             "(diagnosis (b); run 107)" % (_c,))
                    break
            else:
                self.log("  T10 hero: no retreat tile free; keeping "
                         "choose_dest dest %s (run 107)" % (dest,))
        # Run 124 (coordinator): the run 123 T8 hero repositioning
        # override ((8,14) -> (8,13)) is REMOVED -- falsified by run
        # 123 (T9 DEFEAT; the hero still lost ~21 HP in the T8 enemy
        # phase, and the move changed whiteblue's T8 action and the
        # hero's T9 action). Back to the run 121 baseline.
        if self.turn in (10, 11) and not enemies:
            # Run 117 (coordinator): GENERALISE the run 116 T11
            # retreat to the turn that OPENS with 0 soldiers -- run
            # 116 proved the wave does not always come in T11: it
            # spawns in the enemy phase of the first turn that opens
            # with 0 soldiers (108: T10, 111/114: T11, 116: T10).
            # The run 116 T11-only retreat never fired (the party
            # died in T10). So retreat in whichever of T10/T11 opens
            # with 0 soldiers. This REPLACES the run 116 T11-only
            # override. This block comes AFTER the T10 hero retreat
            # (line 1468), so in a 0-enemy T10 it overwrites the
            # (10,12) retreat dest. In a T10/T11 that opens WITH
            # soldiers, `not enemies` is false for the first unit and
            # the guard scenario (111/114) runs unchanged; if the
            # party clears all soldiers mid-turn, later units see
            # `enemies == {}` and retreat -- that is fine (the wave
            # comes next turn, so retreating now is the right move).
            # Targets: south/west, clustered, far from the house, out
            # of the wave's one-phase reach (soldiers MV 4 + range 1
            # = 5), reachable in one turn at MV 4 from the actual
            # start tile. The distance check (<= MV) picks the right
            # tile per turn: in T10 the party starts further south
            # (hero (9,14)), so the hero goes to (9,18) and whiteblue
            # to (9,17); in T11 (hero (10,12)) those are out of reach
            # and it falls back to the run 116 targets (hero (10,16),
            # friend (9,17), whiteblue (9,16)). The friend's (9,17)
            # is out of reach from (8,13) (116's T10 start), so it
            # falls to (8,17). `occupied` is recomputed before each
            # unit acts (fpos updated), so the three never pick the
            # same tile; the act order (T10: hero->whiteblue->friend;
            # T11: hero->friend->whiteblue) plus the candidate order
            # keeps the cluster tight in both turns. If no candidate
            # is free/reachable, keep the choose_dest dest. If the
            # party survives the wave turn, the next turn advances
            # north to counter-kill (default behaviour).
            _retreat0 = {
                "hero": [(9, 18), (10, 17), (10, 16), (9, 15),
                         (11, 15), (10, 15), (10, 14)],
                "friend": [(9, 17), (8, 18), (8, 17), (9, 16),
                           (8, 16)],
                # Run 121 (coordinator): whiteblue's retreat target
                # (9,16) is in the MISLOCATED area -- runs 119/120
                # both failed the ring move to (9,16) 3 times each
                # (TIMEOUT waiting for ring-(9,16), cursor None),
                # even with the run 120 p1 move retry (re-select
                # worked, but move_ring failed identically 3 times:
                # a deterministic failure, not a transient). The
                # camera/icon in whiteblue's area reads 1 tile off
                # (p1 cursor (8,14) vs unit (8,15); T9 status retry
                # mislocates to (9,17)). Avoid (9,16) entirely:
                # prefer straight-south (8,17) then (8,18) (shorter
                # vertical moves, further from the house). (9,17) is
                # kept (free in T10, where whiteblue acts before the
                # friend; occupied by the friend in T11). The
                # one-turn-reachable (<= MV) and occupancy checks
                # below still apply; the hero (10,16) and friend
                # (9,17) tiles are never picked (occupied).
                "whiteblue": [(8, 17), (8, 18), (9, 17), (9, 15)],
            }
            _cands = _retreat0.get(name)
            if _cands:
                _mv = MV.get(name, 4)
                for _c in _cands:
                    if (_c != pos and _c not in occupied
                            and _c not in BLOCKED_TILES
                            and abs(_c[0] - pos[0])
                            + abs(_c[1] - pos[1]) <= _mv):
                        dest = _c
                        self.log("  retreat-0enemies: %s to %s "
                                 "(turn %d, run 117: out of wave "
                                 "reach)" % (name, _c, self.turn))
                        break
                else:
                    self.log("  retreat-0enemies: no retreat tile "
                             "free/reachable for %s; keeping "
                             "choose_dest dest %s (turn %d, run 117)"
                             % (name, dest, self.turn))
        if name == "hero" and self.turn == 10:
            # Run 125 position-hypothesis test (coordinator,
            # 2026-12-07, Zack): the fifth attempt survived T11
            # with the hero at (9,14) at T11 start; the sixth
            # attempt died at T11 with the hero at the baseline
            # (10,12). SINGLE-VARIABLE test: keep the hero at
            # (9,14) through T10 so T11 opens with the hero at
            # (9,14). The hero starts T10 at (9,14); staying put
            # is 0 steps. This REPLACES the run-107 retreat to
            # (10,12) (and the run-117 0-enemies retreat, if it
            # fired) for this test only. Guard: only override if
            # (9,14) is reachable (<= MV), not blocked, and not
            # occupied by another unit; otherwise keep dest.
            _t = (9, 14)
            _mv = MV.get("hero", 4)
            if (_t not in BLOCKED_TILES
                    and (_t == pos or _t not in occupied)
                    and abs(_t[0] - pos[0])
                    + abs(_t[1] - pos[1]) <= _mv):
                dest = _t
                self.log("  T10 hero stays at (9, 14) (position "
                         "hypothesis; run 125)")
            else:
                self.log("  T10 hero: (9, 14) not reachable/free "
                         "(pos %s); keeping dest %s (run 125)"
                         % (pos, dest))
        if name == "friend" and self.turn == 7:
            # Run 96 (coordinator): damage spreading -- the friend does
            # NOT walk to (7,15) in T7 (it was the sole closest target
            # in T8 and got focused and killed, run 95 diagnosis).
            # Stay at (7,13) (the chest tile) so the T8 enemy phase
            # damage spreads to the hero/whiteblue. At (7,13) no
            # soldier is in range 2, so p2 attack is disabled and the
            # friend standbys there. This is the one change for run 96;
            # T7/T8 kill-efficiency work is deferred.
            dest = (7, 13)
            self.log("  run 96: friend T7 stays at (7, 13) "
                     "(damage spreading)")
        if dest in occupied and dest != pos:
            # Run 63 safety net: never walk onto an occupied tile.
            # Run 62 turn 3 whiteblue's destination was (6,16),
            # the tile the friend had just moved to -- the occupied
            # set passed in was stale within the turn. Re-pick
            # excluding that tile (choose_dest's BFS already avoids
            # occupied tiles, so this should not trigger; if it
            # does, the set was stale and the re-pick uses the same
            # set, which still excludes it).
            # (Run 89: exempt the unit's own tile -- fix 2 returns
            # pos for an in-place attack, and pos is always in
            # `occupied` (it is the unit's own tile); re-picking
            # there just returns pos again. The safety net is for
            # walking onto ANOTHER unit's tile.)
            self.log("  destination %s occupied; re-picking" % (dest,))
            dest = self.choose_dest(pos, p1cur, enemies,
                                    hero_mv if name == "hero"
                                    else MV.get(name, 4),
                                    occupied, focus,
                                    rng=RANGE.get(name, 1),
                                    guard=guard,
                                    prefer_leader=prefer_leader,
                                    regroup=regroup,
                                    guard_max=(_gmax if (guard is not None
                                                    and name != "hero")
                                              else None),
                                    exclude=({dest} | (FRIEND_AVOID_TILES
                                                       if name == "friend"
                                                       else set())),
                                    safe_only=False,
                                    retreat=False)
        if dest != p1cur:
            reached = self.move_ring(dest, max_steps=10,
                                     occupied=occupied)
            if reached is None:
                # Run 120 (coordinator): a p1 move failure must NOT
                # abandon the unit (run 119 T11 whiteblue: the ring
                # move to the retreat tile (9,16) broke -- the cursor
                # vanished mid-move (TIMEOUT waiting for ring-(9,16),
                # cursor None), whiteblue never acted and stayed at
                # (8,15), the retreat was 2/3 and the wave wiped the
                # party). Retry the move: re-select the unit (Escape
                # cycling puts the ring back on the unit's tile) and
                # move again, up to 2 more times. Only give up after
                # the retries all fail.
                self.log("  p1 move broke for %s; retrying move_ring "
                         "(run 120)" % name)
                for _retry in range(2):
                    if self.select_unit_by_escape(name, pos):
                        p1cur = self.cursor_tile(self.grab())
                        reached = self.move_ring(dest, max_steps=10,
                                                 occupied=occupied)
                        if reached is not None:
                            self.log("  p1 move retry %d/2 succeeded "
                                     "for %s: ring at %s (run 120)"
                                     % (_retry + 1, name, reached))
                            break
                    self.log("  p1 move retry %d/2 failed for %s "
                             "(run 120)" % (_retry + 1, name))
                if reached is None:
                    self.log("  FAIL: p1 move broke for %s" % name)
                    return None
            self.log("  p1 ring at %s (wanted %s)" % (reached, dest))
            dest = reached
        # 4. Return -> walk + p2. If p2 does not open, retry with a
        #    different destination instead of abandoning the whole
        #    turn (run 50 turn 7: hero, friend AND whiteblue all
        #    failed to act because p2 never opened). p1 is still
        #    open and the ring is at the failed destination, so move
        #    it to the alternative and Return again. Up to 4
        #    destinations (run 64: run 63 turn 7 whiteblue's p2
        #    would not open at (8,18) nor at the retry (7,17) --
        #    two attempts are not enough, try more destinations
        #    before giving up). Each failure records the tile and
        #    the state, so a stubborn p2 can be located later.
        failed = set()
        for _attempt in range(4):
            self.bot.key("Return", 2.0)
            self.drain()
            fr = self.wait_no_ring(timeout=10, label="p2-%s" % name)
            # wait_no_ring returns a frame even on timeout, so verify
            # p2 really opened: the ring must be gone.
            if self.cursor_tile(fr) is None:
                break  # p2 opened
            cur = self.cursor_tile(fr)
            self.log("  FAIL: p2 did not open for %s (ring still at %s, "
                     "state=%s, attempt %d/4)"
                     % (name, cur, self.state(fr), _attempt + 1))
            self.grab("p2-fail-%s-t%d-%d-%d.png"
                      % (name, self.turn, cur[0], cur[1]))
            if _attempt == 3:
                break  # no more retries
            failed.add(cur)
            alt = self.choose_dest(pos, cur, enemies,
                                   hero_mv if name == "hero"
                                   else MV.get(name, 4),
                                   occupied, focus,
                                   rng=RANGE.get(name, 1),
                                   guard=guard,
                                   prefer_leader=prefer_leader,
                                   regroup=regroup,
                                   guard_max=(_gmax if (guard is not None
                                                   and name != "hero")
                                             else None),
                                   exclude=failed,
                                   safe_only=False,
                                   retreat=False)
            if alt is None or alt == cur or alt == pos:
                # Run 118 (coordinator): no alternative destination
                # -- do NOT give up after 1 attempt (run 117 T5
                # whiteblue: p2 never opened, "no alternative
                # destination", whiteblue never acted, T5 enemy
                # phase 14 pages -> T6 diverged -> T8 DEFEAT).
                # Retry the confirm key IN PLACE up to 3 times: the
                # ring is already on the right tile, so press Return
                # again and wait for p2; a transient miss (timing /
                # race) can open on the 2nd or 3rd press. Only give
                # up after the in-place retries all fail.
                self.log("  no alternative destination for %s; "
                         "retrying Return in place (run 118)" % name)
                _opened = False
                for _inplace in range(3):
                    self.bot.key("Return", 2.0)
                    self.drain()
                    fr = self.wait_no_ring(
                        timeout=10,
                        label="p2-%s-inplace%d" % (name, _inplace + 1))
                    if self.cursor_tile(fr) is None:
                        _opened = True
                        break
                    self.log("  FAIL: p2 in-place retry %d/3 did not "
                             "open for %s (ring still at %s)"
                             % (_inplace + 1, name,
                                self.cursor_tile(fr)))
                if _opened:
                    self.log("  p2 opened on in-place retry for %s "
                             "(run 118)" % name)
                break
            self.log("  p2 retry: %s -> %s" % (cur, alt))
            reached = self.move_ring(alt, max_steps=10,
                                     occupied=occupied)
            if reached != alt:
                self.log("  p2 retry: ring did not reach %s" % (alt,))
                break
            dest = reached
        if self.cursor_tile(fr) is not None:
            # p2 never opened (all attempts failed, or no
            # alternative): cancel p1 with Escape (unit stays at its
            # origin) and abort this unit instead of reading a
            # garbage p2 box and attacking blindly (run 5).
            self.bot.key("Escape", 1.0)
            self.settle(timeout=8, label="cancel-p1-%s" % name)
            return None
        fr = self.grab("p2-%s-t%d.png" % (name, self.turn))
        self.log("  p2 open for %s at %s (walked from %s)"
                 % (name, dest, pos))
        # 5. attack if the top box is enabled, else standby
        variant, score = p2_top_match(fr, dest, self.bot.cam)
        self.log("  p2 top box: %s (%.3f)" % (variant, score))
        if score < 0.5:
            # the menu is not really there (a real box scores
            # 0.74-0.98); do not trust the variant -- cancel and abort
            self.log("  FAIL: p2 top box unreadable (%.3f)" % score)
            self.bot.key("Escape", 1.0)
            self.settle(timeout=8, label="cancel-p2-%s" % name)
            return None
        # turn 1: never attack, even if p2 is enabled. In turn 1 the
        # only reachable targets are the southernmost soldiers near
        # the map's bottom edge (y=19); attacking one pans the camera
        # south into the water/beach area, where the terrain template
        # used by measure_cam does not match and the camera reading
        # flip-flops, breaking every later unit read (runs 8-9).
        # The soldiers advance north on their own; from turn 2 they
        # are in the central area (y<=17) where the camera is stable.
        if self.turn == 1:
            self.log("  turn 1: holding fire (standby)")
        elif (name == "friend" and self.turn == 4 and dest == (7, 13)
                and not self.chest_opened):
            # Chest run (run 94): the friend is on the chest tile.
            # Standby here (do NOT attack) so the chest triggers
            # exactly as in run 11, where the hero standby'd at
            # (7,13) and the chest dialogue opened. The friend's
            # range is 2, so p2 attack may be enabled at (7,13)
            # (the soldier at (6,13) is 1 tile away); attacking
            # would still likely trigger the chest (the tile event
            # fires on step-on), but standby matches the proven flow.
            self.log("  chest run: friend standbys at (7, 13) "
                     "(no attack -- chest)")
        elif enemies and variant in ("kArt_p2_top_enabled",
                                      "kArt_p2_top_enabled_sel"):
            # Only attack when there is an enemy to attack. The p2
            # "enabled" template can match with no enemies in range
            # (run 95 turn 10: a no-enemies turn where whiteblue's p2
            # top box matched "enabled" 0.748 with enemies {} -- the
            # old code called attack(), which crashed on min() of an
            # empty etiles). With no enemies, fall through to the
            # standby branch below.
            # leader probe: if this unit prefers the leader and
            # the leader is within weapon range of the tile it
            # walked to, aim the TargetSelect cursor at the leader
            # specifically (attack() otherwise walks it to the
            # NEAREST enemy, which would be a soldier). Only in
            # the no-soldier window (T3/T6): while soldiers are
            # present the friend must kill soldiers, not waste
            # its action on the unattackable leader (run 44 T2).
            target = None
            _soldiers = [k for k in enemies if k != "leader"]
            if (prefer_leader and "leader" in enemies
                    and not _soldiers):
                lp = enemies["leader"]
                if (abs(dest[0] - lp[0]) + abs(dest[1] - lp[1])
                        <= RANGE.get(name, 1)):
                    target = lp
                    self.log("  %s: aiming at LEADER %s" % (name, lp))
            return self.attack(name, dest, enemies, target=target)
        # disabled (or unreadable): standby
        self.log("  attack disabled for %s; standby" % name)
        self.bot.key("Down", 1.0)
        self.drain()
        self.bot.key("Return", 2.0)
        self.drain()
        fr = self.grab("after-%s-t%d.png" % (name, self.turn))
        self.log("  %s standby at %s; state=%s cursor=%s"
                 % (name, dest, self.state(fr), self.cursor_tile(fr)))
        self.settle(timeout=8, label="after-standby-%s" % name)
        return dest

    def choose_dest(self, pos, p1cur, enemies, mv, occupied,
                    focus=None, rng=1, guard=None, prefer_leader=False,
                    guard_max=None, exclude=None, regroup=None,
                    safe_only=False, retreat=False):
        """Pick where the unit should walk to. Prefer a tile within
        the unit's weapon range of an enemy and reachable within
        mv, on an EMPTY tile (never walk onto another unit). The
        leader is not attackable at the start of the battle (p2
        attack disabled for every adjacent friendly, verified turn
        1), so prefer soldiers; only fall back to the leader when
        no soldier remains. If no in-range tile is reachable, walk
        mv steps toward the chosen enemy.
        focus: when given, the whole party converges on that one
        soldier (focus fire) instead of each unit picking its own
        nearest soldier.
        guard: a tile to stay near (the hero's tile). Among
        equal-step candidates, prefer the one nearest the guard:
        run 41 turn 4 the friend walked to (6,15) to attack and
        was killed alone in the enemy phase; a clustered party
        spreads the damage instead of feeding one unit to the
        soldiers.
        guard_max: a HARD cap on the Manhattan distance from the
        guard (run 49: the friend drifted to (8,15) in turn 5,
        5 tiles from the hero (3,13), and was killed isolated in
        the turn-6 enemy phase -- that drift is the root cause of
        the run-48 loss). When set, in-range candidates must lie
        within guard_max of the guard; when the unit is already
        outside guard_max it retreats toward the guard instead of
        chasing the target (it may still attack from the retreat
        tile if an enemy is in range there).
        exclude: tiles to never pick (terrain blacklist
        BLOCKED_TILES, plus a destination that just failed to open
        p2 -- run 51 retry). Excluded tiles are also not pathed
        through.
        regroup: a friendly tile to move toward (run 52, hero
        only). When set, the unit is regrouping, not chasing: among
        in-range candidates prefer the one nearest the regroup
        tile, and when no in-range tile is reachable walk toward
        the regroup tile instead of toward the enemy.
        safe_only: T7 safe-attack rule (run 76). When set, if no
        attackable tile (cands) is found within guard_max, do NOT
        walk toward the target -- return a 1-step adjacent tile
        instead, so the unit standbys in place (p2 disabled, no
        targets in range) instead of walking out to an exposed
        tile to attack. Run 75 proved 0 attacks wipes the party,
        so this only blocks the walk-out; it never blocks an
        attack from a safe tile.
        retreat: T7 retreat (run 77; fd2). When set, ignore the
        attack-chase entirely: pick the reachable tile farthest
        from the nearest soldier (maximise d_min), tie-break east
        (larger x) then south (larger y), so the unit ends the
        turn as far from the soldier group as it can get. The
        unit attacks from the retreat tile only if a soldier is
        in weapon range there (the p2 step decides); otherwise
        it standbys. Run 76 proved safe-attack does not save T7,
        so this tests fd2's hypothesis that the deciding variable
        is the T7 ending position, not output."""
        if not enemies:
            # REA S1-VICTORY-TRIGGER §7.2/7.5: with no enemies the
            # unit still needs to perform a PLAYER action (standby)
            # so the victory hook (0x205b4) re-runs after it. Return
            # a 1-step adjacent tile, never the unit's own tile:
            # Return on the unit's own tile in p1 cancels back to
            # the map instead of opening p2, so no action executes
            # and the hook never runs. Prefer the p1 cursor tile
            # when it is a free 1-step neighbour; else step to a
            # free neighbour (N/S/W/E). p2 will be disabled (no
            # targets) and act_unit standbys -- that standby IS the
            # player action.
            if (p1cur != pos
                    and abs(p1cur[0] - pos[0])
                    + abs(p1cur[1] - pos[1]) == 1
                    and p1cur not in occupied
                    and p1cur not in BLOCKED_TILES):
                return p1cur
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                t = (pos[0] + dx, pos[1] + dy)
                if t not in occupied and t not in BLOCKED_TILES:
                    return t
            return p1cur
        # Excluded tiles (terrain blacklist + a destination that
        # just failed to open p2) are never stepped on or picked.
        banned = set(BLOCKED_TILES) | set(exclude or ())
        # T7_AVOID_TILES NOT applied (run 88, back to run 84 config):
        # runs 85/86 proved banning (9,18) costs T7 an attack --
        # (9,18) and (10,19) are the only two T7 attack tiles, and
        # banning (9,18) pushes the friend onto (10,19), which takes
        # whiteblue's tile. Both runs wiped in T7 with 1 attack.
        # (The ban set itself stays in T7_AVOID_TILES for reference.)
        # BFS from the unit's tile, up to mv steps, never stepping on
        # an occupied tile: the game's movement range is a flood
        # fill, not a Manhattan radius, so a tile within mv by
        # Manhattan distance can still be unreachable when the direct
        # path is blocked by enemy units (run 7: friend's dest (4,16)
        # was 4 tiles from (7,17) but the path ran through the two
        # soldiers at (5,16)/(5,17); Return there was a no-op and p2
        # never opened). Terrain obstacles are not modelled, so a
        # p2 failure can still occur and is caught by the guard in
        # act_unit.
        reach = {pos: 0}
        frontier = [pos]
        for step in range(1, mv + 1):
            nxt_frontier = []
            for (x, y) in frontier:
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    t = (x + dx, y + dy)
                    if t in reach or t in occupied or t in banned:
                        continue
                    reach[t] = step
                    nxt_frontier.append(t)
            frontier = nxt_frontier
        if retreat:
            # T7 retreat (run 77; fd2): ignore the attack-chase.
            # Pick the reachable tile farthest from the soldier
            # group's centroid (so the whole party retreats in one
            # common direction -- north-east here, away from the
            # south-west soldier cluster -- instead of each unit
            # maximising its own d_min and scattering). Tie-break:
            # larger d_min (farther from the nearest soldier),
            # then east (larger x), then south (larger y). The unit
            # attacks from the retreat tile only if a soldier is
            # in weapon range there (the p2 step decides); otherwise
            # it standbys. Soldiers only: the leader is unattackable
            # and must not pull the retreat.
            _sold = [e for k, e in enemies.items() if k != "leader"]
            if not _sold:
                _sold = list(enemies.values())
            _cx = sum(e[0] for e in _sold) / len(_sold)
            _cy = sum(e[1] for e in _sold) / len(_sold)
            _best = None
            for t, step in reach.items():
                if t == pos:
                    continue
                dmin = min(abs(t[0] - e[0]) + abs(t[1] - e[1])
                           for e in _sold)
                dcen = abs(t[0] - _cx) + abs(t[1] - _cy)
                key = (dcen, dmin, t[0], t[1], -step)
                if _best is None or key > _best[0]:
                    _best = (key, t)
            if _best is not None:
                self.log("  %s: retreating to %s (d_cen=%.1f, d_min=%d)"
                         % ("unit", _best[1], _best[0][0], _best[0][1]))
                return _best[1]
            return p1cur
        # prefer soldiers over the leader (leader unattackable)
        targets = [e for k, e in enemies.items() if k != "leader"]
        if not targets:
            targets = list(enemies.values())
        if focus is not None and focus in targets:
            et = focus
        else:
            et = min(targets, key=lambda e: abs(e[0] - pos[0])
                     + abs(e[1] - pos[1]))
        # leader probe: if this unit is allowed to prefer the
        # leader AND no soldier remains (the T3/T6 "only the
        # leader is left" window), aim at the leader instead.
        # Do NOT prefer the leader while soldiers are present:
        # run 44 turn 2 the friend walked up to the leader
        # instead of killing a soldier and the party was wiped
        # that same enemy phase. (The fallback below already
        # targets the leader when no soldier remains; this block
        # only adds the reachability check so the unit does not
        # walk at a leader it cannot hit.)
        _soldiers = [k for k in enemies if k != "leader"]
        if prefer_leader and "leader" in enemies and not _soldiers:
            lp = enemies["leader"]
            if any(t != pos and abs(t[0] - lp[0]) + abs(t[1] - lp[1])
                   <= rng for t in reach):
                self.log("  %s: leader in range %s, preferring leader"
                         % ("friend", lp))
                et = lp
        # Fix 2 (run 88; Case A probe WORKS, s1-probe-caseA): the
        # unit's own tile CAN attack. If an enemy is already in
        # weapon range from the current tile, stay and attack in
        # place -- p1 Return on the own tile opens p2 (probe: ring
        # gone, p2 top box 0.787). The old NOTE (run 29/31: Return
        # on the own tile cancels) is superseded: the probe put the
        # p1 cursor ON the own tile and p2 opened. Only fire when
        # the own tile is within guard_max of the guard (or no
        # guard_max is set), so an exposed unit still retreats
        # instead of attacking in place.
        if any(abs(t[0] - pos[0]) + abs(t[1] - pos[1]) <= rng
               for t in targets):
            if (guard is None or guard_max is None
                    or abs(pos[0] - guard[0]) + abs(pos[1] - guard[1])
                    <= guard_max):
                return pos
        # a reachable tile adjacent to the target: take the closest
        # (fewest steps from the unit, then nearest the guard, so
        # the party stays clustered instead of one unit walking off
        # alone to be killed)
        cands = []
        for t, step in reach.items():
            if t == pos:
                continue
            # guard_max (run 49): never walk to a tile farther than
            # guard_max from the guard, even if it is in weapon
            # range of the target -- chasing a far soldier is how
            # the friend drifted 5 tiles from the hero in run 48.
            if (guard is not None and guard_max is not None
                    and abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                    > guard_max):
                continue
            if abs(t[0] - et[0]) + abs(t[1] - et[1]) <= rng:
                dguard = (abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                          if guard is not None else 0)
                if regroup is not None:
                    # regrouping: prefer the attackable tile nearest
                    # the distant teammate, so the hero attacks while
                    # closing the gap instead of chasing the enemy
                    dreg = (abs(t[0] - regroup[0])
                            + abs(t[1] - regroup[1]))
                    cands.append((dreg, step, t))
                else:
                    cands.append((step, dguard, t))
        if cands:
            cands.sort()
            return cands[0][2]
        # Fix 1 (run 88): no tile adjacent to the FOCUS is reachable.
        # Fall back to a tile adjacent to ANY enemy (not just the
        # focus): run 84 T8 the hero at (9,17) was adjacent to two
        # soldiers (8,17) and (9,16) but cands was empty because
        # only focus-adjacent tiles were considered, so the hero was
        # moved to (10,17) where it could not attack. Same ordering
        # as cands (step, dguard, tile); regroup mode prefers the
        # tile nearest the regroup tile. (The own tile is excluded
        # here -- fix 2 above already returns it when it can attack.)
        _any_cands = []
        for t, step in reach.items():
            if t == pos:
                continue
            if (guard is not None and guard_max is not None
                    and abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                    > guard_max):
                continue
            if any(abs(t[0] - e[0]) + abs(t[1] - e[1]) <= rng
                   for e in targets):
                dguard = (abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                          if guard is not None else 0)
                if regroup is not None:
                    dreg = (abs(t[0] - regroup[0])
                            + abs(t[1] - regroup[1]))
                    _any_cands.append((dreg, step, t))
                else:
                    _any_cands.append((step, dguard, t))
        if _any_cands:
            _any_cands.sort()
            return _any_cands[0][2]
        if safe_only:
            # T7 safe-attack rule (run 76): no attackable tile
            # within guard_max -- do NOT walk toward the target.
            # Step 1 tile to a free adjacent tile (nearest the
            # guard when one is set) so Return opens p2 and the
            # unit standbys in place instead of walking out to an
            # exposed tile to attack. (A 1-step tile cannot be an
            # attack tile here -- it would have been in cands --
            # so p2 will be disabled and the unit standbys.)
            self.log("  %s: no safe attack tile in T7; standing by"
                     % ("unit",))
            _adj = []
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                t = (pos[0] + dx, pos[1] + dy)
                if t not in occupied and t not in banned:
                    _adj.append(t)
            if _adj:
                if guard is not None:
                    return min(_adj, key=lambda t: (
                        abs(t[0] - guard[0]) + abs(t[1] - guard[1])))
                return _adj[0]
            return p1cur
        # no reachable adjacent tile: walk as far toward the target
        # as the flood fill allows (excluding the start tile, so
        # Return opens p2 instead of cancelling)
        others = [t for t in reach if t != pos]
        if not others:
            return p1cur
        if guard is not None and guard_max is not None:
            d0 = abs(pos[0] - guard[0]) + abs(pos[1] - guard[1])
            if d0 > guard_max:
                # already drifted outside the cluster: retreat
                # toward the guard. Run 50: retreat must not cost
                # the attack -- prefer a retreat tile that is BOTH
                # within guard_max of the guard AND within weapon
                # range of a soldier, so the unit re-clusters AND
                # still hits (run 49 turn 5: the friend retreated to
                # (3,16) and whiteblue to (3,15), neither in range
                # of any soldier, so both went standby and only the
                # hero attacked -- not enough damage, wiped).
                # Only when no such tile exists, fall back to the
                # pure retreat (minimise distance to the guard).
                # Soldiers only: the leader is unattackable (p2
                # disabled), so a tile "in range of the leader" is
                # not attackable and must not pull the retreat.
                _sold = [e for k, e in enemies.items()
                         if k != "leader"]
                atk = [t for t in others
                       if abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                       <= guard_max
                       and any(abs(t[0] - e[0]) + abs(t[1] - e[1])
                               <= rng for e in _sold)]
                if atk:
                    self.log("  %s: retreating to an attackable tile "
                             "in guard range" % ("unit",))
                    return min(atk,
                               key=lambda t: (abs(t[0] - guard[0])
                                              + abs(t[1] - guard[1]),
                                              reach[t]))
                self.log("  %s: outside guard (d=%d > %d), retreating "
                         "toward guard %s" % ("unit", d0, guard_max, guard))
                return min(others,
                           key=lambda t: (abs(t[0] - guard[0])
                                          + abs(t[1] - guard[1]),
                                          reach[t]))
            # clustered: walk toward the target but stay inside the
            # guard radius
            in_guard = [t for t in others
                        if abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                        <= guard_max]
            if in_guard:
                return min(in_guard,
                           key=lambda t: (abs(t[0] - et[0])
                                          + abs(t[1] - et[1]),
                                          reach[t]))
            return p1cur
        if regroup is not None:
            # regrouping (hero, run 52): no in-range tile, so walk
            # toward the distant teammate instead of toward the
            # enemy -- close the gap, do not chase
            best = min(others, key=lambda t: (abs(t[0] - regroup[0])
                                              + abs(t[1] - regroup[1]),
                                              reach[t]))
            return best
        best = min(others, key=lambda t: (abs(t[0] - et[0])
                                          + abs(t[1] - et[1]),
                                          reach[t]))
        return best

    def attack(self, name, dest, enemies, target=None):
        """p2 is open and the attack slot is enabled. Up+Return ->
        TargetSelect, then Return on the enemy under the cursor.
        target: when given, walk the TargetSelect cursor to that
        specific enemy tile instead of the nearest enemy (the
        leader probe: the friend aims at the leader, not the
        nearest soldier)."""
        self.log("  %s attacks from %s" % (name, dest))
        self._attacked = True  # run 100: this action is an attack
        # (not a standby/herb) -- the endgame fix uses it to tell a
        # just-confirmed kill from a camera drift.
        self.bot.key("Up", 1.0)
        self.drain()
        self.bot.key("Return", 1.5)
        self.drain()
        fr = self.grab("targetsel-%s-t%d.png" % (name, self.turn))
        cur = self.cursor_tile(fr)
        self.log("  TargetSelect cursor at %s (enemies %s)"
                 % (cur, enemies))
        if cur is None:
            self.log("  FAIL: no cursor in TargetSelect for %s" % name)
            return dest
        # if the cursor is not on the intended enemy, walk it there
        # (a given target overrides "nearest enemy": the leader
        # probe must hit the leader even when the cursor starts on
        # a soldier)
        etiles = set(enemies.values())
        if target is not None and cur != target:
            reached = self.move_ring(target, max_steps=8)
            if reached != target:
                self.log("  FAIL: TargetSelect cursor did not reach %s"
                         % (target,))
                return dest
            cur = reached
        elif cur not in etiles:
            if not etiles:
                # Safety net (run 95 turn 10): no enemy tiles at all
                # -- p2 said attack was enabled but the enemy list is
                # empty. min() on an empty set crashes; just log and
                # return (the unit stays at dest). The caller now
                # also refuses to call attack() with no enemies, so
                # this should not fire, but it must never crash.
                self.log("  no enemy tiles to attack for %s "
                         "(p2 said enabled, enemies empty); "
                         "standing by" % name)
                return dest
            tgt = min(etiles, key=lambda e: abs(e[0] - cur[0])
                      + abs(e[1] - cur[1]))
            reached = self.move_ring(tgt, max_steps=8)
            if reached != tgt:
                self.log("  FAIL: TargetSelect cursor did not reach %s"
                         % (tgt,))
                return dest
            cur = reached
        self.log("  attacking enemy at %s" % (cur,))
        self.bot.key("Return", 3.0)
        n = self.drain("after-attack-%s" % name)
        fr = self.grab("after-attack-%s-t%d.png" % (name, self.turn))
        self.log("  after attack: state=%s cursor=%s (drained %d dlg)"
                 % (self.state(fr), self.cursor_tile(fr), n))
        # the 'gained experience' message appears a moment after the
        # combat resolves; wait for the map + a visible cursor
        self.settle(timeout=60, label="after-attack-settle-%s" % name)
        return dest

    def recover_cursor(self):
        """The ring is not visible. Recover it before doing anything
        that needs the cursor (END, mainly): re-sync the camera from
        the unit icons, then cycle the map selection with Escape
        (which puts the ring on the next unit), then re-read the map
        to re-sync tracking. Returns the cursor tile, or None if it
        could not be recovered. Run 48 turn 7: the END failed with
        'no candidate tile opened MenuA' because the ring vanished
        after an Escape closed a status window and move_ring just
        returned None -- the END must recover first, not give up."""
        fr = self.grab()
        self.bot.recover_camera(fr, self.enemy_anchors())
        cur = self.cursor_tile(fr)
        if cur is not None:
            self.log("  END cursor recovered at %s (camera re-sync)"
                     % (cur,))
            return cur
        for _ in range(3):
            self.bot.key("Escape", 1.0)
            self.drain()
            fr = self.grab()
            cur = self.cursor_tile(fr)
            if cur is not None:
                self.log("  END cursor recovered at %s (Escape cycling)"
                         % (cur,))
                return cur
        # last resort: re-read the map (re-syncs the camera from the
        # unit icons) and cycle once more
        u = self.read_units("end-cursor-recovery.png")
        self.log("  END cursor recovery: units=%s" % (u,))
        for _ in range(3):
            self.bot.key("Escape", 1.0)
            self.drain()
            fr = self.grab()
            cur = self.cursor_tile(fr)
            if cur is not None:
                self.log("  END cursor recovered at %s (after re-read)"
                         % (cur,))
                return cur
        self.log("  END cursor recovery FAILED (no cursor visible)")
        return None

    # -- end the turn (manual END) and wait out the enemy phase -------
    def end_turn(self, occupied):
        """All friendlies acted. Open MenuA from an empty tile, pick
        END (Down), confirm Yes, then wait for the enemy phase to
        play out and the next player phase to begin. `occupied` is
        the caller-tracked set of ALL unit tiles: acted/greyed
        friendlies read as None from the frame, so their tiles must
        come from tracking, not from a unit read (a greyed hero's
        tile misread as empty opens the status window instead of
        MenuA and jams the END)."""
        self.log("turn %d: ending turn (manual END)" % self.turn)
        # Run 101: settle after the last unit's attack before moving
        # the ring. The last attack can leave a status window open or
        # a dialogue page undrained (run 100 T9: after whiteblue's
        # attack the state was status_small with no cursor) -- the END
        # must start from a clean map state, not a stale window.
        fr = self.grab()
        st = self.state(fr)
        if st in ("status_small", "status_full"):
            self.log("  END settle: closing a leftover status window")
            self.bot.key("Escape", 1.0)
            self.drain()
        # settle until the map + cursor are stable (drains any delayed
        # post-attack dialogue); if it times out, fall back to the
        # cursor recovery below.
        fr = self.settle(timeout=30, label="end-turn")
        cur = self.cursor_tile(fr) if fr is not None else None
        # find the cursor. If it is not visible, poll for it first
        # (run 101: a single grab can catch the ring off -- the ring
        # flickers, run 66 turn 6), then recover it, then poll again
        # to confirm the recovered cursor is really visible before
        # moving the ring -- never hard-END with a lost cursor.
        if cur is None:
            cur = self._poll_cursor()
        if cur is None:
            cur = self.recover_cursor()
            if cur is not None:
                cur = self._poll_cursor()
        if cur is None:
            self.log("  FAIL: no cursor to start END from")
            return False
        # Try the adjacent tiles in preference order, then a second
        # ring (Chebyshev distance 2) for backup (run 101: run 100
        # T9 only had 2 free adjacent tiles and both failed, so the
        # END gave up -- more candidates before FAILing). A tile the
        # tracker thinks is empty may actually hold a unit whose
        # tracked tile is stale (run 17/20 turn 6: the friend sits
        # unreadable on (9,14) while fpos still says (6,15), so
        # Return opens its status instead of MenuA). If the status
        # window opens, close it and try the next tile instead of
        # blindly pressing on (which just toggles the status window
        # and never ends the turn).
        cands = []
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0), (1, -1),
                       (-1, -1), (1, 1), (-1, 1)):
            t = (cur[0] + dx, cur[1] + dy)
            if t not in occupied:
                cands.append(t)
        for dx in (-2, -1, 0, 1, 2):
            for dy in (-2, -1, 0, 1, 2):
                if max(abs(dx), abs(dy)) != 2:
                    continue
                t = (cur[0] + dx, cur[1] + dy)
                if t not in occupied and t not in cands:
                    cands.append(t)
        if not cands:
            self.log("  FAIL: no empty tile adjacent to %s" % (cur,))
            return False
        opened = False
        for empty in cands:
            # Run 101: confirm the cursor is visible before moving
            # the ring (poll, then recover + re-poll if invisible) --
            # moving a lost ring just times out (run 100 T9).
            cur = self._poll_cursor()
            if cur is None:
                cur = self.recover_cursor()
                if cur is not None:
                    cur = self._poll_cursor()
            if cur is None:
                self.log("  ring not visible before moving to %s; "
                         "trying next" % (empty,))
                continue
            reached = self.move_ring(empty, max_steps=8)
            if reached != empty:
                # The ring may have vanished mid-END (run 48 turn 7:
                # after an Escape closed a status window the ring did
                # not come back). Recover it, confirm it is visible,
                # and retry this candidate once before moving on --
                # do not just skip to the next tile with a lost cursor.
                if reached is None:
                    self.log("  ring lost moving to %s; recovering "
                             "cursor" % (empty,))
                    cur2 = self.recover_cursor()
                    if cur2 is not None:
                        cur2 = self._poll_cursor()
                    if cur2 is not None:
                        reached = self.move_ring(empty, max_steps=8)
                if reached != empty:
                    self.log("  ring did not reach empty tile %s; "
                             "trying next" % (empty,))
                    continue
            # Return on the empty tile -> MenuA. Do NOT drain between
            # the MenuA steps: the END confirm dialog is classified
            # as dialogue_bottom, and a drain would press Return on
            # it (an accidental YES). Drive it explicitly instead.
            self.bot.key("Return", 1.2)
            fr = self.grab("menua-t%d.png" % self.turn)
            st = self.state(fr)
            self.log("  MenuA? tile=%s state=%s cursor=%s"
                     % (empty, st, self.cursor_tile(fr)))
            if st in ("status_small", "status_full"):
                # occupied after all: close the status and try the
                # next candidate tile
                self.log("  tile %s holds a unit (status opened); "
                         "closing and trying next tile" % (empty,))
                self.bot.key("Escape", 1.0)
                self.drain()
                continue
            opened = True
            break
        if not opened:
            self.log("  FAIL: no candidate tile opened MenuA")
            return False
        # Down -> the END confirm dialog appears (in the original a
        # MenuA direction key opens the confirm directly).
        self.bot.key("Down", 1.0)
        fr = self.grab("end-confirm-t%d.png" % self.turn)
        self.log("  after Down: state=%s cursor=%s"
                 % (self.state(fr), self.cursor_tile(fr)))
        # Return -> YES (confirm). If the confirm is not showing yet
        # (still in MenuA), this Return opens it and one more Return
        # confirms YES.
        self.bot.key("Return", 1.5)
        fr = self.grab("after-end-t%d.png" % self.turn)
        self.log("  after END Return: state=%s cursor=%s banner=%s"
                 % (self.state(fr), self.cursor_tile(fr),
                    banner_kind(fr)))
        if self.state(fr) in ("dialogue_top", "dialogue_bottom"):
            self.log("  confirm still open; pressing Return again (YES)")
            self.bot.key("Return", 1.5)
            fr = self.grab("after-end2-t%d.png" % self.turn)
            self.log("  after 2nd Return: state=%s cursor=%s banner=%s"
                     % (self.state(fr), self.cursor_tile(fr),
                        banner_kind(fr)))
        return self.wait_enemy_phase()

    def wait_enemy_phase(self):
        """Wait for the enemy phase (ENEMY PHASE banner, enemy moves)
        to finish and the next player phase to begin. Tracks the
        banner kind explicitly (enemy -> player -> map) and requires
        the cursor to be back and STABLE before accepting, so a
        mid-phase map frame (cursor hidden) is not mistaken for the
        new turn. Returns True on success."""
        self.log("turn %d: waiting for enemy phase" % self.turn)
        deadline = time.time() + 150
        saw_enemy = False
        saw_player = False
        # Run 59: this call's banner signal (reset each call; set
        # True the moment the ENEMY PHASE banner is seen). A skipped
        # enemy phase (3ecc != 0) shows no banner at all, so this
        # stays False through the timeout-recovery path.
        self.enemy_phase_ran = False
        stable_cursor = None
        stable_since = 0.0
        # capture a frame every ~5s during the phase: if the party is
        # wiped out the game returns to the title screen (run 6, turn
        # 2), and without these frames there is no record of what
        # killed whom
        cap_n = 0
        last_cap = 0.0
        while time.time() < deadline:
            n = self.drain("enemy-phase")
            fr = self.grab()
            if time.time() - last_cap >= 5.0:
                last_cap = time.time()
                cap_n += 1
                self.grab("enemy-phase-t%d-%02d.png"
                          % (self.turn, cap_n))
            st = self.state(fr)
            bk = banner_kind(fr)
            if is_title(fr):
                # Defeat: the party was wiped and the game returned
                # to the title screen (run 30 turn 2). Fail fast
                # instead of waiting the full 150 s for a PLAYER
                # PHASE banner that never comes.
                self.log("  DEFEAT: title screen (party wiped)")
                return False
            if bk == "enemy" and not saw_enemy:
                saw_enemy = True
                self.enemy_phase_ran = True
                self.log("  ENEMY PHASE banner up")
            if bk == "player" and not saw_player:
                saw_player = True
                self.log("  PLAYER PHASE banner up")
            cur = self.cursor_tile(fr)
            if st in ("map", "map_hud") and cur is not None:
                if cur == stable_cursor:
                    if time.time() - stable_since > 2.0 and saw_player:
                        self.log("  player phase resumed: state=%s "
                                 "cursor=%s" % (st, cur))
                        return True
                else:
                    stable_cursor = cur
                    stable_since = time.time()
            else:
                stable_cursor = None
            time.sleep(0.5)
        fr = self.grab("enemy-phase-timeout-t%d.png" % self.turn)
        self.log("  TIMEOUT waiting for enemy phase to finish: "
                 "state=%s cursor=%s banner=%s"
                 % (self.state(fr), self.cursor_tile(fr),
                    banner_kind(fr)))
        # --- recovery re-read (run 44 turn 7; S1-ANALYSIS) ---
        # A timeout is often a MISSED banner, not a failure: the
        # PLAYER PHASE banner appears and disappears between the
        # 0.5 s polls, or the camera pans during the enemy phase
        # and the cursor read fails with the stale camera. Before
        # giving up, re-sync the camera and re-read the map: if the
        # game is in map state with the cursor back (or at least one
        # friendly readable), the player phase has resumed.
        self.log("  timeout recovery: re-syncing camera and "
                 "re-reading map")
        self.bot.recover_camera(fr, self.enemy_anchors())
        for _ in range(30):  # up to ~15 s, cursor reappears?
            self.drain("enemy-phase-recovery")
            fr = self.grab()
            if is_title(fr):
                self.log("  DEFEAT (recovery): title screen")
                return False
            st = self.state(fr)
            cur = self.cursor_tile(fr)
            if st in ("map", "map_hud") and cur is not None:
                self.log("  player phase resumed (recovered): "
                         "state=%s cursor=%s" % (st, cur))
                return True
            time.sleep(0.5)
        # Cursor never reappeared: fall back to a unit read. If the
        # game is in map state and at least one friendly is on the
        # field, the enemy phase is over (it never takes 150+15 s)
        # and the cursor read is just failing; accept and let the
        # run loop re-read the units.
        fr = self.grab()
        st = self.state(fr)
        if st in ("map", "map_hud") and not is_title(fr):
            u = self.read_units("enemy-phase-recovery.png")
            if any(u.get(k) is not None for k in FRIENDLIES):
                self.log("  player phase resumed (map re-read, "
                         "cursor unreadable): units=%s" % (u,))
                return True
        self.log("  recovery failed: state=%s" % (st,))
        return False

    # -- main loop ---------------------------------------------------------
    def run(self):
        try:
            if not self.drive_to_battle():
                return 1
            # fpos persists across turns: a greyed friendly reads as
            # None, so rebuilding fpos from each turn-start read would
            # drop it and the END would mistake its tile for empty
            # (run 17 turn 6: the friend sat unreadable on (9,14)
            # and Space+Return opened its status instead of MenuA).
            # Merge the fresh read in; keep a unit's last-known tile
            # when it is unreadable (a dead unit's stale tile only
            # costs one avoided tile, never a jammed END).
            # Seed with the deployment tiles (run 62): fpos started
            # empty and the turn-1 read can miss the hero (run 61:
            # hero None at turn 1 start), which left guard=None and
            # let the friend walk to (5,17) -- 5 tiles from the
            # hero, outside guard_max=3 -- with NO guard cap at all.
            # The seed keeps the guard anchor available even when a
            # turn-start read misses a unit; later reads (non-None
            # only) overwrite it with the true tile.
            fpos = {"hero": (7, 14), "friend": (8, 16),
                    "whiteblue": (11, 17)}
            # Units marked LOST after a status timeout (run 62):
            # not dropped yet -- the next turn-start rescan decides.
            lost_units = set()
            # no-enemies streak (run 54, fd2): when the turn-start
            # read finds no enemies, do NOT stop -- the game may need
            # the player to act again (END the turn, or attack) before
            # its victory check fires and s9 plays. Run 53 stopped
            # the moment turn 9 read no enemies, so s9 never got the
            # chance to play. Play one more normal turn; only break
            # to post_battle when two consecutive turn starts read
            # no enemies.
            no_enemies_streak = 0
            while self.turn <= MAX_TURNS:
                # the camera resets to the initial view after the
                # enemy phase; re-measure it from the terrain before
                # trusting any tile read (a stale camera makes every
                # unit read fail and fakes a victory)
                fr0 = self.grab()
                self.bot.measure_cam(fr0)
                u = self.read_units("turn%d-start.png" % self.turn)
                self.log("turn %d start: cam=%s units %s"
                         % (self.turn, self.bot.cam, u))
                # Remember this verified-good camera: measure_cam's
                # terrain template false-matches in battle frames
                # (run 32 turn 4: it jumped the camera to (0,336)
                # and nothing was readable). When a later read comes
                # back all-None, revert to this camera instead of
                # trusting a fresh measure_cam.
                self.turn_start_cam = self.bot.cam
                enemies = {k: v for k, v in u.items()
                           if _is_enemy(k) and v is not None}
                self.cur_enemies = dict(enemies)
                friendlies = {k: v for k, v in u.items()
                              if k in FRIENDLIES and v is not None}
                if not friendlies and not enemies:
                    # nothing readable at all: a camera/read failure,
                    # NOT a victory. Re-measure once and retry.
                    self.log("  WARNING: no units readable; "
                             "re-measuring camera and retrying")
                    fr1 = self.grab()
                    self.bot.measure_cam(fr1)
                    u = self.read_units("turn%d-retry.png" % self.turn)
                    self.log("  retry: cam=%s units %s"
                             % (self.bot.cam, u))
                    enemies = {k: v for k, v in u.items()
                               if _is_enemy(k) and v is not None}
                    friendlies = {k: v for k, v in u.items()
                                  if k in FRIENDLIES and v is not None}
                if not friendlies and enemies:
                    # Run 110 (coordinator): enemies readable but no
                    # friendlies -- the icons are not drawn (run 109
                    # T7: all three friendlies' icons vanished after
                    # their T6 actions, map state, not a defeat).
                    # Recover before failing: Escape wheel-select
                    # cycles the units (redrawing their icons), then
                    # re-measure the camera and re-read. Only FAIL
                    # later (at the `if not friendlies` check below)
                    # if still unreadable.
                    self.log("  WARNING: enemies readable but no "
                             "friendlies; recovering (Escape "
                             "wheel-select + camera re-measure)")
                    for _ in range(3):
                        self.bot.key("Escape", 0.5)
                        self.drain()
                    fr2 = self.grab()
                    self.bot.measure_cam(fr2)
                    u = self.read_units(
                        "turn%d-retry-friendlies.png" % self.turn)
                    self.log("  retry-friendlies: cam=%s units %s"
                             % (self.bot.cam, u))
                    self.turn_start_cam = self.bot.cam
                    enemies = {k: v for k, v in u.items()
                               if _is_enemy(k) and v is not None}
                    self.cur_enemies = dict(enemies)
                    friendlies = {k: v for k, v in u.items()
                                  if k in FRIENDLIES and v is not None}
                if not enemies and friendlies:
                    no_enemies_streak += 1
                    self.log("NO-ENEMIES on turn %d (streak %d)"
                             % (self.turn, no_enemies_streak))
                    # Run 59 (coordinator): use the enemy-phase
                    # banner as the signal of 3ecc, NOT a streak
                    # threshold. If the previous turn's END ran the
                    # enemy phase (banner up), 3ecc was 0 and waves
                    # are not exhausted -- reset the streak and keep
                    # playing (fall through to the act loop: the
                    # friendlies standby, re-triggering the hook,
                    # then END). Only break to post_battle when the
                    # previous END SKIPPED the enemy phase (no
                    # banner), which means 3ecc != 0 and the waves
                    # are exhausted. Run 58: T9 END ran the enemy
                    # phase (banner up) but the bot broke at T10
                    # (streak 2) -- too early, the next wave may be
                    # scheduled for T11.
                    if self.enemy_phase_ran:
                        self.log("  previous END ran the enemy phase "
                                 "(banner up): 3ecc=0, waves not "
                                 "exhausted; resetting streak, keep "
                                 "playing")
                        no_enemies_streak = 0
                        self.log("  no-enemies turn start: friendlies "
                                 "act (standby) to re-trigger the "
                                 "victory hook, then END")
                    else:
                        self.log("  previous END skipped the enemy "
                                 "phase (no banner): 3ecc!=0, waves "
                                 "exhausted; checking for s9...")
                        break
                else:
                    no_enemies_streak = 0
                # T7 diagnostic (run 47; coordinator: focus on WHY
                # the party is wiped in the T7 enemy phase -- runs
                # 44/45/46 all died there). Log the enemy count and
                # tiles plus the friendly tiles, and save the start
                # frame, before anyone acts. The enemy-phase frames
                # (enemy-phase-t7-NN.png, every ~5 s) show who dies
                # first and from which tiles.
                if self.turn == 7:
                    self.log("T7 DIAGNOSTIC: enemies=%d %s "
                             "friendlies=%s"
                             % (len(enemies), enemies, friendlies))
                    self.grab("turn7-diagnostic.png")
                # T8 HP diagnostic (run 92; coordinator): the party's
                # HP at T8 start is the key unknown -- the party
                # takes 7 turns of damage with only one herb heal
                # in T3, and the T8 enemy phase wipes it. Read all
                # three HP fractions at T8 start, before anyone acts,
                # and log them.
                if self.turn == 8:
                    self.t8_hp = self.log_t8_hp(friendlies)
                    # Chest herb pre-step (run 94; coordinator): if
                    # the friend picked up the chest herb in T4, use
                    # it on the hero BEFORE anyone acts, so the hero
                    # (1 HP in run 92) does not risk a counterattack
                    # death on its T8 attack. The friend's T8 action
                    # is normally standby (attack disabled), so this
                    # costs no attack. Only use it when the hero is
                    # actually low (< 0.5) so it is not wasted.
                    if (self.friend_has_herb
                            and not self.chest_herb_used):
                        # Lowest-HP unit by the T8 HP read (run 95;
                        # coordinator: the chest herb goes to whoever
                        # is lowest, not just the hero -- run 94 the
                        # friend was lowest at 0.149 and held the herb
                        # unused while the hero was 0.772). Use it only
                        # when the lowest is below 0.5; above that,
                        # hold it. The user is the friend (who holds
                        # the herb); the target is the lowest-HP unit
                        # (which may be the friend itself -- self-use
                        # is the same sequence as the hero's T3 herb).
                        _lowest = None
                        _lowest_frac = None
                        for _n in ("hero", "friend", "whiteblue"):
                            _f = self.t8_hp.get(_n)
                            if _f is not None and (_lowest_frac is None
                                                  or _f < _lowest_frac):
                                _lowest = _n
                                _lowest_frac = _f
                        if _lowest is not None and _lowest_frac < 0.5:
                            _fp = (friendlies.get("friend")
                                   or fpos.get("friend"))
                            _tp = (friendlies.get(_lowest)
                                   or fpos.get(_lowest))
                            if _fp is not None and _tp is not None:
                                if self.use_herb_on(_fp, _tp,
                                                    "friend", _lowest):
                                    self.chest_herb_used = True
                                    self.log("  CHEST HERB USED: friend "
                                             "healed %s in T8 "
                                             "(pre-step, frac %.3f)"
                                             % (_lowest, _lowest_frac))
                                elif _lowest != "friend":
                                    # Run 98 fallback (coordinator):
                                    # the target cursor could not reach
                                    # the lowest-HP unit (run 97: the
                                    # friend tried to heal whiteblue at
                                    # (6,16), TIMEOUT, cursor lost,
                                    # herb unused). Fall back to
                                    # self-use: the friend heals itself
                                    # (run 95 self-use works -- the
                                    # target cursor is already on the
                                    # friend). use_herb_on leaves the
                                    # game in map state on failure (one
                                    # Escape + drain; run 97 the hero's
                                    # T8 action opened its status right
                                    # after), and the herb is not
                                    # consumed until the target is
                                    # confirmed, so a retry is safe.
                                    self.log("  CHEST HERB FALLBACK: "
                                             "give to %s failed; friend "
                                             "self-uses" % _lowest)
                                    # Run 99 (coordinator): the failed
                                    # give-away leaves the game in a menu
                                    # state (run 98: status_full after
                                    # one Escape), so the retry's
                                    # move_ring sees no cursor and fails
                                    # at the first step. Recover the
                                    # cursor (and map state) first; only
                                    # retry the self-use if the cursor is
                                    # visible again.
                                    _rec = self.recover_cursor()
                                    if _rec is None:
                                        self.log("  CHEST HERB FAILED: "
                                                 "cursor recovery failed, "
                                                 "cannot retry self-use")
                                    elif self.use_herb_on(_fp, _fp,
                                                        "friend", "friend"):
                                        self.chest_herb_used = True
                                        self.log("  CHEST HERB USED "
                                                 "(fallback self-use): "
                                                 "friend healed itself "
                                                 "in T8 (pre-step, "
                                                 "friend frac %.3f)"
                                                 % (self.t8_hp.get(
                                                     "friend"),))
                                    else:
                                        self.log("  CHEST HERB FAILED: "
                                                 "friend could not "
                                                 "self-use either")
                                else:
                                    self.log("  CHEST HERB FAILED: "
                                             "friend could not use herb "
                                             "on %s" % _lowest)
                # T9 HP diagnostic (run 96; coordinator): quantify
                # the T8 enemy phase damage spread -- read all three
                # HP fractions at T9 start, before anyone acts, and
                # log them (same method as the T8 reading). The run 96
                # question is whether the damage spread (friend no
                # longer the sole closest target) or all moved to the
                # hero. Placed AFTER the whole T8 block (including the
                # chest herb pre-step above), not inside it.
                if self.turn == 9:
                    self.t9_hp = self.log_t8_hp(friendlies, label="T9")
                # Run 106 (coordinator): read all three HP fractions
                # at T10 start, before anyone acts (same method as
                # T8/T9), to confirm the hero's exact HP entering T10
                # (19 or 7 -- the run-105 diagnosis could not settle
                # it). Placed after the T9 block, before the act loop.
                if self.turn == 10:
                    self.t10_hp = self.log_t8_hp(friendlies, label="T10")
                if not friendlies:
                    self.log("FAIL: no friendlies readable on turn %d"
                             % self.turn)
                    return 1
                acted = {}
                self.no_enemies_this_turn = False  # run 95: reset
                # each turn; set when the NO-ENEMIES log fires
                fpos.update(friendlies)
                # Run 62 (fd2): a unit marked LOST last turn gets one
                # rescan at this turn start. If the fresh read found
                # it, restore it (fpos already updated above); if
                # not, drop it permanently -- one extra chance, not
                # a permanent drop after a single timeout.
                for _lost in list(lost_units):
                    if _lost in friendlies:
                        self.log("  %s restored by rescan at %s"
                                 % (_lost, friendlies[_lost]))
                        lost_units.discard(_lost)
                    else:
                        self.log("  dropping %s (not found on rescan)"
                                 % _lost)
                        fpos.pop(_lost, None)
                        self.bot.drop_true_pos(_lost)
                        lost_units.discard(_lost)
                # keep the Bot's true_pos current for the friendlies:
                # camera_from_units votes from it, and stale positions
                # corrupt the camera (run 10 turn 3)
                self.bot.set_true_pos(fpos)
                # focus fire: one soldier for the whole turn, the one
                # nearest the hero (recomputed from the live enemy
                # list each turn; falls back inside choose_dest if
                # it is already dead). Run 82: in T8 the hero is
                # displaced to (12,20) and unselectable (invisible in
                # the player phase, status never opens), so the hero
                # reads as None and there would be no focus -- the
                # friend and whiteblue would each pick their own
                # target and spread damage. When the hero is None,
                # anchor the focus on the friend instead (the senior
                # surviving unit), so the two T8 units still converge
                # on one soldier.
                hero_pos = friendlies.get("hero")
                anchor_pos = hero_pos if hero_pos is not None \
                    else friendlies.get("friend")
                soldiers = [v for k, v in enemies.items()
                           if k != "leader"]
                focus = None
                if anchor_pos is not None and soldiers:
                    focus = min(soldiers,
                                key=lambda e: abs(e[0] - anchor_pos[0])
                                + abs(e[1] - anchor_pos[1]))
                self.log("  turn %d focus target: %s" % (self.turn, focus))
                self._focus_hero_pos = hero_pos
                # Iterate the TRACKED friendlies (fpos), not just the
                # turn-start read: a greyed friendly reads as None
                # but is alive on its tracked tile (run 17 turn 6:
                # the friend sat on (9,14) unreadable); acting from
                # fpos lets it fight, and the status-open failure
                # inside act_unit cleanly skips it if it is really
                # gone.
                # Run 104 (coordinator): T10 whiteblue acts first. In
                # runs 102/103 whiteblue's T10 p1 failed 2/2 after the
                # friend's T10 attack (diagnosis
                # S1-WHITEBLUE-T10-P1-102.md) -- test whether the
                # failure is order-dependent: whiteblue acts before the
                # friend in T10 (hero standby order unchanged), so no
                # T10 attack precedes whiteblue's p1 entry.
                _order = list(fpos.keys())
                if self.turn == 10 and "whiteblue" in _order \
                        and "friend" in _order:
                    _order.remove("whiteblue")
                    _order.insert(_order.index("friend"), "whiteblue")
                    self.log("  turn 10: whiteblue acts before friend "
                             "(run 104)")
                for name in _order:
                    # Look the unit up in fpos, not in the turn-start
                    # snapshot: a story cascade (run 16: s5-s8 after
                    # the hero's attack) can move every unit, and
                    # acting from a stale tile fails the status open
                    # and the END. fpos is refreshed from the live
                    # read after each action below.
                    # S1-ANALYSIS §3: the friend MUST hold in turn
                    # 4. It dies 16/16 in the turn-4 enemy phase
                    # when it walks out to attack the soldier at
                    # (5,18) and ends the turn isolated, surrounded
                    # by 3 soldiers. s5-s8 is triggered by the
                    # HERO's attack, so the friend's turn-4 attack
                    # contributes nothing to the story. The only
                    # run it survived to turn 5 (run 42) is the one
                    # where its status window timed out and it never
                    # walked out. So: skip the friend entirely in
                    # turn 4 -- it stays clustered with the party
                    # and keeps its counterattack.
                    # Turn 5 hold added (run 56; coordinator): runs
                    # 54/55 the friend attacked in turn 5, walked
                    # out to (9,13), and died in the turn-5 enemy
                    # phase (after s5-s8); run 53, where it survived
                    # to turn 9, is the only recent run that reached
                    # turn 9. Friend survival to turn 7 is the key
                    # variable, so it holds in turn 5 too.
                    # Turn 6 hold added (run 60; coordinator: attack
                    # the T7 wall): the friend hold worked 4 runs
                    # straight (56-59, friend alive at T7), but the
                    # whole party still died in the T7 enemy phase
                    # -- the problem is T7's troop count/HP, not
                    # friend survival. So the friend holds in turn 6
                    # too, and whiteblue holds in turn 6 as well
                    # (don't chase forward): at the turn-7 start all
                    # three are clustered together, counterattacking
                    # as a group to survive the T7 enemy phase.
                    # T1 friend hold added (run 62; coordinator:
                    # fix a general problem exposed by run 61, not
                    # a direction change): in run 61 the friend
                    # walked from (8,16) to (5,17) in T1 and stood
                    # by (p2 enabled_sel 0.825 but "holding fire",
                    # no attack), and DIED in the T1 enemy phase --
                    # brute-force icon match on turn2-start.png:
                    # hero 1.00, whiteblue 1.00, leader 1.00,
                    # soldier 1.00, but friend 0.34 (noise; the
                    # icon is nowhere on the map). The friend must
                    # not walk forward to the exposed (5,17) in T1;
                    # it holds in T1 and stays clustered at (8,16).
                    # (T1 nobody can hit any enemy anyway -- the
                    # soldiers are out of range -- so holding in T1
                    # loses no attacks.)
                    # Turn 6 hold REVERTED for run 62 (coordinator +
                    # fd2 agreement: run 61's T8 start was not all
                    # three alive, so run 62 tests the T6 whole-team
                    # attack). Friend holds T1+T4+T5 only; whiteblue
                    # and the hero hold nothing and ATTACK in T6 to
                    # thin the wave before T7. Single variable vs
                    # run 60 (plus the T1 friend hold fix above).
                    # Run 96 (coordinator): the friend ALSO holds in
                    # T7 -- it stays at (7,13) (the chest tile) and
                    # does not walk to (7,15) to be the sole closest
                    # target in T8 (run 95 diagnosis: it got focused
                    # and killed there). Holding skips act_unit
                    # entirely, so no choose_dest / safety-net / p2
                    # retry can move it south. The T7 act_unit dest
                    # override (run 96, in act_unit) stays as a backup.
                    # Run 100 (coordinator): the friend ALSO holds in
                    # T8 -- it stays at (7,13) and does not walk to
                    # (7,15) to attack (runs 97/98 diagnosis: it
                    # walked to (7,15) in T8, got focus-fired and
                    # died in the T8 enemy phase). The T8 pre-step
                    # herb (outside the act loop) still runs -- the
                    # hold only skips act_unit, not the pre-step.
                    if self.turn in (1, 4, 5, 7, 8) and name == "friend":
                        if self.turn == 4 and not self.chest_opened:
                            # Chest run (run 94; coordinator): instead
                            # of holding, the friend goes to (7,13) to
                            # open the treasure chest and get the second
                            # herb. The friend is 3 tiles from (7,13)
                            # at the T4 start ((7,16) in run 92), MV 4,
                            # one turn to reach it. Fall through to
                            # act_unit with the chest destination forced
                            # (see the chest_run override after
                            # choose_dest). The chest dialogue triggers
                            # on standby at (7,13); the settle drains
                            # it (Return = YES, run 11 proved the flow).
                            self.log("  turn 4: friend goes to chest "
                                     "(7, 13) instead of holding")
                            self.chest_run = True
                        else:
                            self.log("  turn %d: friend HOLDS (no attack)"
                                     % self.turn)
                            continue
                    # Turn 7 hero hold (run 84; fd2, coordinator
                    # FINAL: test the displacement mechanism, not
                    # the landing tile -- the "land on dirt" path is
                    # dead, no reachable dirt landing). The hero
                    # does not attack, does not move, and standbys
                    # on its turn-7 start tile; it can still
                    # counterattack in the enemy phase. If the hero
                    # is not pushed to (12,20) when it does not
                    # attack, the push is tied to attacking; if it
                    # is still pushed, the push is tied to being
                    # attacked / position. Friend + whiteblue still
                    # attack the T7 locked focus. (The friend p2
                    # fix + 3 focus-fire hits go to run 85.) Do not
                    # change run 84's config again.
                    # DISABLED for run 85 (coordinator): the hero
                    # attacks normally in T7 (no hold); run 85
                    # tests "nobody attacks from (9,18)" instead
                    # (see T7_AVOID_TILES). Run 84 already proved
                    # the hold keeps the hero selectable in T8.
                    # RE-ENABLED for run 86 (coordinator): hold +
                    # avoid (9,18) combined. Run 85 proved avoiding
                    # (9,18) alone costs T7 firepower (2 attacks
                    # -> 1 attack, wiped in T7); run 84 proved the
                    # hold (2 attacks) survives to T8. Run 86 keeps
                    # both: the hero holds (T7 is 2 attacks, friend
                    # + whiteblue, same as run 84) AND nobody
                    # attacks from (9,18) in T7. If the (9,18)
                    # hypothesis is right, all three should be
                    # selectable in T8.
                    if self.turn == 7 and name == "hero":
                        # Run 91 (coordinator): REVERT to the run 88
                        # config -- the hero HOLDS in T7. Runs 89/90
                        # proved the hero attacking in place in T7
                        # (even killing the focus) systematically
                        # wipes the party in the T7 enemy phase
                        # (both runs: 3 attacks, 2 kills, 3 deaths);
                        # run 88 proved the hold (2 attacks, 1 kill)
                        # survives T7 with 0 deaths. Get back to T8
                        # first; work the T8 problem there.
                        self.log("  turn 7: hero HOLDS (no attack; "
                                 "runs 89/90 proved attacking in "
                                 "place wipes in T7)")
                        continue
                    # Turn 7 whiteblue hold (run 100; coordinator):
                    # whiteblue ALSO holds in T7 -- T7 is zero
                    # attacks (hero + friend already hold). Run 99:
                    # whiteblue attacked once in T7 and the party
                    # wiped in the T7 enemy phase; runs 97/98 (T7
                    # zero attacks) survived T7. Tests "T7 attack
                    # -> T7 wipe" vs "T7 zero attacks -> survive T7".
                    if self.turn == 7 and name == "whiteblue":
                        self.log("  turn 7: whiteblue HOLDS (no "
                                 "attack; run 100)")
                        continue
                    # Turn 7 hero hold added (run 74) and whiteblue
                    # hold added (run 75) are REVERTED for run 76
                    # (coordinator: back to the run 71-73 config plus
                    # a T7 safe-attack rule). Run 75 refuted the
                    # "(9,18) exposed tile" hypothesis -- all three
                    # holding still wiped in T7 -- so holding is not
                    # the answer; T7 must thin the wave, but from
                    # safe tiles (see safe_only below).
                    pos = fpos.get(name)
                    if pos is None:
                        self.log("  SKIP %s: no live position" % name)
                        continue
                    if (self.turn == 8 and name == "friend"
                            and self.chest_herb_used):
                        # Chest herb pre-step (run 94) already used
                        # the friend's turn to heal the hero; the
                        # friend is marked as acted (13512). Do not
                        # act it again -- record it as acted at its
                        # current tile and move on.
                        self.log("  turn 8: friend already used chest "
                                 "herb (pre-step); counts as acted")
                        acted[name] = pos
                        continue
                    # Run 100: record the enemy count before this
                    # action, and reset the attack flag -- the
                    # endgame fix uses both to tell a just-confirmed
                    # kill (enemies >0 -> 0 after an attack) from the
                    # run-11 camera drift (no kill, just unreadable).
                    _enemies_before = len(enemies)
                    self._attacked = False
                    # Herb lifeline (run 48; coordinator rule: use the
                    # herb when the hero is dying, HP < 15 -- read the
                    # HP bar before acting, from turn 3 on. The herb
                    # turn costs the hero's attack, and the party
                    # carries only one herb, so this runs once.)
                    herb_done = False
                    if (self.turn >= 3 and name == "hero"
                            and not self.herb_used):
                        frac = self.read_hero_hp_fraction()
                        if frac is not None and frac < 15.0 / 42.0:
                            self.log("  HERB: hero HP frac %.3f < %.3f, "
                                     "using herb instead of attacking"
                                     % (frac, 15.0 / 42.0))
                            if self.use_herb(pos):
                                self.herb_used = True
                                herb_done = True
                                self.log("  HERB USED: hero healed, "
                                         "turn ends")
                            else:
                                self.log("  HERB FAILED: attacking "
                                         "normally")
                    # Fix 5 (run 88): a LOST unit's tracked tile is
                    # stale (its icon is not drawn there), so it must
                    # not block BFS -- run 84 T8 the friend's tracked
                    # (9,18) blocked the hero's south path to (8,18).
                    occupied = (set(v for k, v in fpos.items()
                                    if k not in lost_units
                                    and v is not None)
                                | set(enemies.values()))
                    if herb_done:
                        # Herb used: the hero's turn is over (13512);
                        # treat it as a successful action at the same
                        # tile and let the shared refresh below run.
                        newpos = pos
                    else:
                        newpos = self.act_unit(name, pos, enemies, occupied,
                                               focus,
                                               guard=fpos.get("hero"),
                                               prefer_leader=(name == "friend"),
                                               friendlies=fpos)
                    if newpos is not None:
                        acted[name] = newpos
                        fpos[name] = newpos
                        self.bot.set_true_pos({name: newpos})
                        if (self.turn == 4 and name == "friend"
                                and newpos == (7, 13)
                                and not self.chest_opened):
                            # Chest run (run 94): the friend ended its
                            # T4 action on (7,13), so the chest dialogue
                            # triggered in the settle (Return = YES, run
                            # 11 proved the flow) and the second herb is
                            # now in the friend's inventory. T8 will use
                            # it on the hero (pre-step).
                            self.chest_opened = True
                            self.friend_has_herb = True
                            self.log("  CHEST OPENED: friend got the "
                                     "second herb at (7, 13)")
                    elif name not in friendlies:
                        # Acted from a tracked tile only (the unit
                        # was unreadable at turn start) and failed:
                        # the tracked tile is stale (run 23 turn 7:
                        # the friend is really on (9,14), not the
                        # tracked (6,15)). Run 62 (fd2): do NOT drop
                        # it permanently after a single timeout --
                        # mark it LOST and let the next turn-start
                        # rescan decide (a living unit can be
                        # unreadable at turn start and its tracked
                        # tile stale; dropping it after one failure
                        # leaves the party fighting short-handed, as
                        # in run 61 where the friend was dropped in
                        # turn 2 and never acted again). Keep it in
                        # fpos so the rescan can restore it.
                        # Fix 3 (run 88): this unit's failure may
                        # have lost the cursor (run 84 T8: after the
                        # friend failed, whiteblue's ring could not be
                        # found). Recover it once before marking LOST
                        # so the next unit starts from a visible
                        # cursor instead of inheriting a lost one.
                        self.recover_cursor()
                        self.log("  marking %s LOST (stale tile %s; "
                                 "will rescan at next turn start, "
                                 "drop only if not found)"
                                 % (name, pos))
                        lost_units.add(name)
                    # refresh the unit lists after each action (an
                    # attack may have killed one, a story event may
                    # have added units or MOVED everyone -- run 16)
                    u2 = self.read_units("after-%s-t%d.png"
                                         % (name, self.turn))
                    self.log("  units after %s: %s" % (name, u2))
                    for k, v in u2.items():
                        if k in FRIENDLIES and v is not None:
                            fpos[k] = v
                    self.bot.set_true_pos(fpos)
                    enemies = {k: v for k, v in u2.items()
                               if _is_enemy(k) and v is not None}
                    self.cur_enemies = dict(enemies)
                    # A story cascade (run 40 turn 4: s5-s8 after
                    # the hero's attack) can move every unit, so
                    # the turn-start focus target may no longer be
                    # an enemy at all; recompute it from the live
                    # list, else the next unit picks its own
                    # nearest soldier and walks off alone (the
                    # friend walked to (5,16) and was killed).
                    # Run 83 (coordinator): T7 focus LOCK -- in
                    # turn 7 only, do NOT recompute. Run 82 proved
                    # the recompute spreads fire: T7 opened on
                    # focus (8,18), the recompute after the hero
                    # moved it to (7,18), and the three units hit
                    # three different soldiers (7,18)/(8,18)/
                    # (6,18) and wiped in the T7 enemy phase,
                    # while runs 78-81 (2 attacks, both on (8,19))
                    # survived to T8. In T7 the whole party keeps
                    # the turn-start target (nearest the cluster)
                    # for the full turn; if it dies mid-turn,
                    # choose_dest falls back on its own (focus not
                    # in targets). Other turns keep the recompute.
                    _hp = fpos.get("hero")
                    _sol = [v for k, v in enemies.items()
                            if k != "leader"]
                    if self.turn == 7:
                        self.log("  T7 focus LOCKED: %s (no recompute)"
                                 % (focus,))
                    elif _hp is not None and _sol:
                        focus = min(
                            _sol,
                            key=lambda e: abs(e[0] - _hp[0])
                            + abs(e[1] - _hp[1]))
                        self.log("  focus recomputed: %s" % (focus,))
                    friendlies2 = {k: v for k, v in u2.items()
                                   if k in FRIENDLIES and v is not None}
                    if not enemies and not friendlies2:
                        # nothing readable at all: a camera/read
                        # failure, NOT a victory (run 11 turn 4:
                        # the camera had drifted and the read came
                        # back all-None, which the old code took for
                        # "last enemy fell"). Retry once, then fail
                        # loudly instead of faking a win.
                        self.log("  WARNING: no units readable after %s; "
                                 "recovering camera" % name)
                        # Run 119 (coordinator): the all-None read can
                        # be a LEFTOVER STATUS WINDOW (run 118 T9
                        # whiteblue: the status window never closed,
                        # so the map read came back all-None). Press
                        # Escape once to close a leftover status
                        # window, then settle briefly before the
                        # camera recovery + retry read. On the plain
                        # map Escape is a no-op (or closes a menu),
                        # so this is safe when the all-None read is
                        # really a camera drift.
                        self.bot.key("Escape", 1.0)
                        self.settle(timeout=8,
                                    label="close-leftover-status-%s"
                                          % name)
                        fr = self.grab()
                        if not self.bot.recover_camera(fr, self.enemy_anchors()):
                            self.log("  icon search found nothing; "
                                     "reverting to turn-start camera "
                                     + str(self.turn_start_cam))
                            self.bot.cam = self.turn_start_cam
                        u2 = self.read_units("after-%s-retry-t%d.png"
                                             % (name, self.turn))
                        self.log("  retry: cam=%s units %s"
                                 % (self.bot.cam, u2))
                        for k, v in u2.items():
                            if k in FRIENDLIES and v is not None:
                                fpos[k] = v
                        self.bot.set_true_pos(fpos)
                        enemies = {k: v for k, v in u2.items()
                                   if _is_enemy(k) and v is not None}
                        self.cur_enemies = dict(enemies)
                        friendlies2 = {k: v for k, v in u2.items()
                                       if k in FRIENDLIES
                                       and v is not None}
                    if not enemies and friendlies2:
                        # Run 58 (REA S1-VICTORY-TRIGGER §7.2): do
                        # NOT break out of the act loop here. The
                        # victory hook only runs after a PLAYER
                        # action, so the remaining friendlies must
                        # still act (they standby with no enemies --
                        # a player action that re-triggers the hook)
                        # before the turn is ended below. Breaking
                        # here skipped their actions.
                        self.no_enemies_this_turn = True  # run 95:
                        # the last enemy is gone this turn; a later
                        # all-None read is the endgame read failure,
                        # not a camera drift.
                        self.log("NO-ENEMIES after %s on turn %d "
                                 "(remaining friendlies act/standby "
                                 "to re-trigger the victory hook, "
                                 "then END)" % (name, self.turn))
                        # no break: fall through to the next unit
                    if not enemies and not friendlies2:
                        if _enemies_before > 0 and self._attacked:
                            # Run 100 (coordinator; T9/T10 diagnosis):
                            # this action attacked and the enemy count
                            # went from >0 to 0 -- the last enemy was
                            # just killed, and now no units are readable
                            # (the victory transition of runs 97/98 T10:
                            # whiteblue killed the last soldier, all
                            # unit icons hidden, state still map). Do NOT
                            # fail loudly; treat it as no-enemies, break
                            # out of the act loop, and END the turn so
                            # the no-enemies streak / post_battle s9
                            # check runs. (Without a just-confirmed kill
                            # -- no attack, or no enemies before the
                            # action -- the old behaviour stands: an
                            # all-None read is the run-11 camera drift,
                            # fail loudly instead of faking a win.)
                            self.no_enemies_this_turn = True
                            self.log("  last enemy killed by %s (turn "
                                     "%d); no units readable after "
                                     "(victory transition): treating as "
                                     "no-enemies, ending the turn to "
                                     "check s9" % (name, self.turn))
                            break
                        if self.no_enemies_this_turn:
                            # Run 95 (coordinator; REA §7.5): the
                            # last enemy was already confirmed gone
                            # earlier this turn (NO-ENEMIES fired
                            # after a previous action), and now the
                            # read returns no units at all -- the
                            # endgame read failure of run 94 turn 11
                            # (the camera recover has no enemy icons
                            # to anchor on, so the friendlies read as
                            # None too). Do NOT fail loudly; treat it
                            # as no-enemies, break out of the act
                            # loop, and END the turn so the
                            # no-enemies streak / post_battle s9
                            # check runs. (Without the flag -- no
                            # NO-ENEMIES fired this turn -- the old
                            # behaviour stands: an all-None read is
                            # the run-11 camera drift, fail loudly
                            # instead of faking a win.)
                            self.log("  no units readable after %s "
                                     "(turn %d), but NO-ENEMIES was "
                                     "already confirmed this turn: "
                                     "treating as no-enemies, ending "
                                     "the turn" % (name, self.turn))
                            break
                        self.log("FAIL: no units readable after %s "
                                 "(turn %d)" % (name, self.turn))
                        return 1
                # Run 57: no early break when the act loop ends
                # with no enemies -- the old `if not enemies: break`
                # skipped END and went straight to post_battle, so
                # the enemy phase never ran and a new wave never had
                # a chance to spawn (runs 53/56). Always END the
                # turn; the turn-start streak handles a persistent
                # no-enemies state.
                if not enemies:
                    self.log("  no enemies left after the act loop; "
                             "ending the turn to let the enemy phase "
                             "run (wave-gap test)")
                # Fix 5 (run 88): same as above -- a LOST unit's
                # tracked tile must not block the END ring path.
                occupied = (set(v for k, v in fpos.items()
                                if k not in lost_units
                                and v is not None)
                            | set(enemies.values()))
                if not self.end_turn(occupied):
                    self.log("FAIL: enemy phase did not resolve")
                    return 1
                self.turn += 1
            else:
                self.log("FAIL: exceeded max turns (%d)" % MAX_TURNS)
                return 1
            return self.post_battle()
        finally:
            self.bot.save_events()
            self.bot.stop()

    def post_battle(self):
        """Victory is ONLY confirmed by positive evidence: s9 dialogue
        pages actually drained. Run 53: the bot claimed VICTORY at
        turn 9 with no enemies read, but post-battle drained 0 pages
        and the game stayed on the battle map -- per S1 rules that is
        NOT a confirmed win (same class as the false VICTORYs in runs
        2/11). This method tries to trigger s9: drain passively first
        (it may start on its own after a few seconds), then press
        Return and Space on the map (it may need a keypress), then
        drain again. Returns 0 only when s9 pages were actually
        drained; otherwise returns 1 (victory unconfirmed) so the
        run is not counted as a win."""
        self.log("post-battle: looking for s9 dialogue (positive evidence)")
        total = 0
        deadline = time.time() + 300
        # Phase 1: passive drain for up to ~30 s -- s9 may start on
        # its own after the last enemy falls
        t_end = time.time() + 30
        while time.time() < t_end:
            n = self.drain("post-battle")
            total += n
            if total > 0:
                break
            time.sleep(3)
        # Phase 2: no dialogue yet -- try keypresses to trigger s9
        # (run 54: does victory need a Return/Space, or a few more
        # seconds, before s9 plays? REA S1-VICTORY-TRIGGER §7.5:
        # s9 needs a scene switch and the trigger key is not
        # statically confirmed, so try Return/Space a few rounds.)
        if total == 0:
            for _round in range(3):
                for key in ("Return", "Space"):
                    self.log("  post-battle: no s9 yet, pressing %s "
                             "to trigger (round %d)"
                             % (key, _round + 1))
                    self.bot.key(key, 2.0)
                    self.drain()
                    n = self.drain("post-battle-key")
                    total += n
                    if total > 0:
                        break
                    time.sleep(3)
                if total > 0:
                    break
                self.log("  post-battle: still no s9 after round %d"
                         % (_round + 1,))
        # Phase 3: drain whatever is playing to the end
        while time.time() < deadline:
            n = self.drain("post-battle")
            total += n
            fr = self.grab("postbattle-%d.png" % total)
            st = self.state(fr)
            self.log("  post-battle: drained %d total, state=%s cursor=%s"
                     % (total, st, self.cursor_tile(fr)))
            if n == 0:
                # no dialogue for a while: is the flow over?
                time.sleep(5)
                n2 = self.drain("post-battle-settle")
                if n2 == 0:
                    fr = self.grab("postbattle-final.png")
                    self.log("  post-battle settled: state=%s cursor=%s"
                             % (self.state(fr), self.cursor_tile(fr)))
                    break
        if total > 0:
            self.log("VICTORY CONFIRMED: drained %d s9 pages" % total)
            self.log("POST-BATTLE DONE (drained %d pages)" % total)
            return 0
        self.log("VICTORY UNCONFIRMED: no s9 pages drained "
                 "(no-enemies read is not a win on its own)")
        self.log("POST-BATTLE DONE (drained %d pages)" % total)
        return 1


def main():
    bb = BattleBot(OUT)
    return bb.run()

if __name__ == "__main__":
    sys.exit(main())
