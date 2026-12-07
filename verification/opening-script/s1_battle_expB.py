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
# ExpB: only parse argv when run as a script; importing this module
# from a probe (different argv layout) must not crash on int(":98").
if __name__ == "__main__":
    OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "s1-battle1"
    MAX_TURNS = int(sys.argv[2]) if len(sys.argv) > 2 else 40
else:
    OUT = BASE / "s1-battle1"
    MAX_TURNS = 40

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

class BattleBot:
    # ExpB (herb experiment): own display + own DOSBox conf so the
    # run never touches the mainline's :99 / dosbox-fd2-s1.conf.
    # Usage: BattleBot(out, display=":98").
    def __init__(self, out, display=":99"):
        self.bot = Bot(out, display=display)
        # distinct conf file: Bot.start() rewrites it with our copy
        # dir; sharing dosbox-fd2-s1.conf with the mainline would
        # race the mount line when both sides start DOSBox.
        self.bot.conf = (Path("/home/hatch/workspace/fd2_x86") /
                         "verification" / "opening-script" /
                         "dosbox-fd2-expB.conf")
        self.display = display
        self.out = Path(out)
        self.turn = 1
        self.events = []          # (turn, kind, detail) story triggers
        self.n_dlg_before = 0
        self.turn_start_cam = (0, 312)  # last verified-good camera
        self.cur_enemies = {}     # enemies at the last read, for
        # icon-search camera anchors (soldiers do not move during
        # the player's turn)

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
                    self.log("  settle (%s): no cursor for 3s, "
                             "pressing Space to advance cut-in" % label)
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
    def _confirm_cut_in(self, timeout=20):
        """Confirm a ref138 match is the real battle cut-in, not a
        bare-field frame between dialogue pages (ExpB probe run 1:
        the match fired at dialogue page 88 -- the e1 s2 field
        shares ref138's camera -- and the HUD wait then timed out
        while the game was still in dialogue). Wait up to `timeout`
        for the HUD, draining any dialogue that appears: a dialogue
        page means the match was early (return False, resume
        driving); the HUD within the window confirms the cut-in
        (return True)."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            n = self.drain("cut-in-confirm")
            if n:
                return False
            fr = self.grab()
            if self.state(fr) == "map_hud":
                return True
            time.sleep(0.5)
        return False

    def drive_to_battle(self):
        self.bot.start()
        for _ in range(6):
            self.bot.key("Return", 1.5)
        deadline = time.time() + 900
        while time.time() < deadline:
            self.bot.drain_dialogue()
            fr = self.grab()
            if self.bot.frame_match(fr, self.bot.ref138) > 0.90:
                # Candidate cut-in -- confirm it (see
                # _confirm_cut_in): an early match resumes the
                # drive instead of failing on the HUD wait.
                if self._confirm_cut_in():
                    self.log("battle cut-in confirmed (HUD up)")
                    break
                self.log("early cut-in match (dialogue resumed); "
                         "continuing drive")
                continue
            self.bot.key("Return", 0.8)
        else:
            self.log("FAIL: no battle cut-in")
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

    # -- ring movement (map state and p1 share the same ring) --------------
    def move_ring(self, target, max_steps=12):
        """Move the ring to `target` one tile per key, verifying each
        step. Returns the tile actually reached (or None on failure)."""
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
            cur = self.cursor_tile(fr)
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
        lands on `pos`."""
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

    # -- one unit's action -------------------------------------------------
    def act_unit(self, name, pos, enemies, occupied, focus=None,
                 guard=None, prefer_leader=False):
        """Act with friendly `name` currently at `pos` (true tile).
        enemies: dict of enemy name -> tile. occupied: set of all
        unit tiles (friendlies + enemies). focus: the one soldier
        the whole party is concentrating on this turn (focus fire:
        spreading attacks across three soldiers lets them all survive
        and counterattack, which wiped the party in run 6 turn 2).
        Returns the new tile of the unit, or None if the action
        failed."""
        self.log("turn %d: act %s at %s; enemies %s"
                 % (self.turn, name, pos, enemies))
        # 1. move the map ring to the unit, Return -> status window
        if self.move_ring(pos) != pos:
            self.log("  move_ring missed %s at %s; trying Escape-cycling"
                     % (name, pos))
            if not self.select_unit_by_escape(name, pos):
                self.log("  FAIL: ring did not reach %s at %s" % (name, pos))
                return None
        self.bot.key("Return", 1.0)
        self.drain()
        fr = self.wait_state(lambda fr, st: st == "status_small",
                             timeout=10, label="status-%s" % name)
        if fr is None:
            self.log("  FAIL: status did not open for %s" % name)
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
            return None
        self.log("  status open for %s" % name)
        # 2. Up -> p1 (double-read may land the ring one tile north;
        #    read the actual cursor instead of assuming it). Wait for
        #    the ring to appear instead of a single grab: the game
        #    may still be transitioning out of the status window
        #    when the first frame is read (run 30 turn 2: the
        #    friend's p1 failed on a single None read).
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
            self.log("  FAIL: no cursor in p1 for %s" % name)
            return None
        self.log("  p1 cursor at %s (unit at %s)" % (p1cur, pos))
        # 3. choose a destination: an enemy-adjacent tile reachable
        #    within MV, else walk toward the nearest enemy up to MV
        dest = self.choose_dest(pos, p1cur, enemies, MV.get(name, 4),
                                occupied, focus,
                                rng=RANGE.get(name, 1),
                                guard=guard,
                                prefer_leader=prefer_leader)
        if dest != p1cur:
            reached = self.move_ring(dest, max_steps=10)
            if reached is None:
                self.log("  FAIL: p1 move broke for %s" % name)
                return None
            self.log("  p1 ring at %s (wanted %s)" % (reached, dest))
            dest = reached
        # 4. Return -> walk + p2
        self.bot.key("Return", 2.0)
        self.drain()
        fr = self.wait_no_ring(timeout=10, label="p2-%s" % name)
        # wait_no_ring returns a frame even on timeout, so verify p2
        # really opened: the ring must be gone. If it is still
        # visible, the walk did not happen (e.g. the destination was
        # out of range) -- cancel p1 with Escape (unit stays at its
        # origin) and abort this unit instead of reading a garbage
        # p2 box and attacking blindly (run 5).
        if self.cursor_tile(fr) is not None:
            self.log("  FAIL: p2 did not open for %s (ring still at %s)"
                     % (name, self.cursor_tile(fr)))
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
        elif variant in ("kArt_p2_top_enabled",
                         "kArt_p2_top_enabled_sel"):
            # leader probe: if this unit prefers the leader and
            # the leader is within weapon range of the tile it
            # walked to, aim the TargetSelect cursor at the leader
            # specifically (attack() otherwise walks it to the
            # NEAREST enemy, which would be a soldier).
            target = None
            if prefer_leader and "leader" in enemies:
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

    # -- ExpB: interactive steering (probe UI mapping) ------------------
    def steer_loop(self, tag="item", timeout=900):
        """Interactive steering: wait for steer.txt in the out dir;
        each line is an xdotool key name, 'shot' (screenshot only),
        or 'quit' (resume). Executes the keys, screenshots after
        each, and waits for the next file. Used to map an unknown
        UI (the p2 item flow) step by step from the outside.
        Returns 'quit' or 'timeout'."""
        ready = self.out / "steer-ready.txt"
        ready.write_text("ready %s\n" % tag)
        self.log("STEER (%s): waiting for steer.txt" % tag)
        deadline = time.time() + timeout
        while time.time() < deadline:
            p = self.out / "steer.txt"
            if p.exists():
                try:
                    cmds = [l.strip() for l in p.read_text().splitlines()
                            if l.strip()]
                except Exception:
                    cmds = []
                try:
                    p.unlink()
                except Exception:
                    pass
                ready.write_text("busy\n")
                for c in cmds:
                    if c == "quit":
                        ready.write_text("quit\n")
                        return "quit"
                    if c != "shot":
                        self.bot.key(c, 0.8)
                    self.drain()
                    fr = self.grab("steer-%s-%s.png" % (tag, c))
                    self.log("  STEER %s -> state=%s cursor=%s"
                             % (c, self.state(fr), self.cursor_tile(fr)))
                ready.write_text("ready %s\n" % tag)
            time.sleep(3)
        self.log("STEER (%s): timeout, resuming" % tag)
        return "timeout"

    # -- ExpB: scripted sweep of the item window (run 4) --------------
    def _dosbox_screen(self):
        """DOSBox-X window geometry on this display -> (win_x, win_y,
        scale). Content is 640x400 (2x the 320x200 frame); the title
        bar is win_h-400. Returns None if the window is not found."""
        import subprocess, os
        env = dict(os.environ, DISPLAY=self.bot.display)
        try:
            out = subprocess.run(
                ["xdotool", "search", "--name", "DOSBox",
                 "getwindowgeometry", "%@"], capture_output=True,
                text=True, env=env, timeout=10).stdout
        except Exception as e:
            self.log("  xdotool geometry failed: %s" % e)
            return None
        # "Window <id>\n  Position: x,y (screen: 0)\n  Geometry: WxH"
        import re
        m = re.search(r"Position:\s*(\d+),(\d+)", out)
        g = re.search(r"Geometry:\s*(\d+)x(\d+)", out)
        if not m or not g:
            return None
        wx, wy = int(m.group(1)), int(m.group(2))
        ww, wh = int(g.group(1)), int(g.group(2))
        return (wx, wy + (wh - 400), ww / 320.0)

    def _click_frame(self, fx, fy, clicks=1):
        """Click a frame coordinate (320x200) in the DOSBox window."""
        geo = self._dosbox_screen()
        if geo is None:
            self.log("  click skipped: no window geometry")
            return False
        wx, wy, sc = geo
        sx, sy = int(wx + fx * sc), int(wy + fy * sc)
        import subprocess, os, time
        env = dict(os.environ, DISPLAY=self.bot.display)
        for _ in range(clicks):
            subprocess.run(["xdotool", "mousemove", str(sx), str(sy),
                            "click", "1"], env=env, timeout=10)
            time.sleep(0.4)
        self.log("  clicked frame (%d,%d) -> screen (%d,%d) x%d"
                 % (fx, fy, sx, sy, clicks))
        return True

    def sweep_item_window(self, name):
        """Scripted sweep of the p2-item status window: try the keys
        and mouse actions not yet tried interactively, screenshot
        after each, and stop early if the window changes (the herb
        may have been used). The status window is a fixed full-screen
        layout: herb icon frame ~(23,178), herb text ~(67,178).
        Returns True if the window changed state (not status_full)."""
        actions = [
            ("key-2", "key", "2"),
            ("key-3", "key", "3"),
            ("click-icon", "click", (23, 178, 1)),
            ("click-text", "click", (67, 178, 1)),
            ("dclick-text", "click", (67, 178, 2)),
            ("down-return", "keys", ["Down", "Return"]),
        ]
        for tag, kind, arg in actions:
            if kind == "key":
                self.bot.key(arg, 1.0)
            elif kind == "keys":
                for k in arg:
                    self.bot.key(k, 1.0)
            else:  # click
                fx, fy, n = arg
                self._click_frame(fx, fy, clicks=n)
            self.drain()
            fr = self.grab("sweep-%s-%s-t%d.png" % (tag, name, self.turn))
            st = self.state(fr)
            self.log("  SWEEP %s -> state=%s cursor=%s"
                     % (tag, st, self.cursor_tile(fr)))
            if st != "status_full":
                self.log("  SWEEP %s CHANGED the window (was status_full)"
                         % tag)
                return True
        return False

    # -- ExpB: use an item from p2 --------------------------------------
    def use_item_unit(self, name, pos, enemies, occupied, focus=None,
                      guard=None, target_pos=None, interactive=False,
                      sweep=False):
        """Act with `name` by using an item from p2 (ExpB probe).
        Flow mirrors act_unit steps 1-4 (ring -> status -> p1 -> walk
        -> p2), then Right (item slot, direct-select hotkey) +
        Return, screenshotting every step: the original's item flow
        is unmapped (the port's p2 item is a no-op), so the probe
        records whatever window opens, selects the first item, and
        drives a target cursor if one appears. target_pos: tile to
        heal (None = the acting unit's own tile). Returns the new
        tile, or None if the flow broke (Escape backs out to map).
        """
        self.log("turn %d: %s USE ITEM at %s; enemies %s"
                 % (self.turn, name, pos, enemies))
        if self.move_ring(pos) != pos:
            self.log("  move_ring missed %s at %s; trying Escape-cycling"
                     % (name, pos))
            if not self.select_unit_by_escape(name, pos):
                self.log("  FAIL: ring did not reach %s at %s" % (name, pos))
                return None
        self.bot.key("Return", 1.0)
        self.drain()
        fr = self.wait_state(lambda fr, st: st == "status_small",
                             timeout=10, label="status-%s" % name)
        if fr is None:
            self.log("  FAIL: status did not open for %s" % name)
            self.bot.key("Escape", 1.0)
            self.drain()
            return None
        self.log("  status open for %s" % name)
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
            self.log("  FAIL: no cursor in p1 for %s" % name)
            return None
        self.log("  p1 cursor at %s (unit at %s)" % (p1cur, pos))
        dest = self.choose_dest(pos, p1cur, enemies, MV.get(name, 4),
                                occupied, focus,
                                rng=RANGE.get(name, 1), guard=guard)
        if dest != p1cur:
            reached = self.move_ring(dest, max_steps=10)
            if reached is None:
                self.log("  FAIL: p1 move broke for %s" % name)
                return None
            self.log("  p1 ring at %s (wanted %s)" % (reached, dest))
            dest = reached
        self.bot.key("Return", 2.0)
        self.drain()
        fr = self.wait_no_ring(timeout=10, label="p2-item-%s" % name)
        if self.cursor_tile(fr) is not None:
            self.log("  FAIL: p2 did not open for %s (ring still at %s)"
                     % (name, self.cursor_tile(fr)))
            self.bot.key("Escape", 1.0)
            self.settle(timeout=8, label="cancel-p1-item-%s" % name)
            return None
        fr = self.grab("p2-item-%s-t%d.png" % (name, self.turn))
        self.log("  p2 open for %s at %s (walked from %s)"
                 % (name, dest, pos))
        # Right = item slot (direct-select hotkey, as in the port's
        # p2: Up attack / Left magic / Right item / Down standby).
        self.bot.key("Right", 1.0)
        self.drain()
        fr = self.grab("p2-item-sel-%s-t%d.png" % (name, self.turn))
        self.log("  p2 item slot selected: state=%s cursor=%s"
                 % (self.state(fr), self.cursor_tile(fr)))
        self.bot.key("Return", 1.5)
        self.drain()
        fr = self.grab("item-list-%s-t%d.png" % (name, self.turn))
        self.log("  after item Return: state=%s cursor=%s"
                 % (self.state(fr), self.cursor_tile(fr)))
        # Try selecting the first list entry (the herb, if listed).
        self.bot.key("Return", 1.5)
        self.drain()
        fr = self.grab("item-pick-%s-t%d.png" % (name, self.turn))
        self.log("  after item pick: state=%s cursor=%s"
                 % (self.state(fr), self.cursor_tile(fr)))
        if interactive:
            r = self.steer_loop("item", timeout=900)
            self.log("  steer loop ended: %s" % r)
            # re-read the frame after steering before continuing
            fr = self.grab("item-after-steer-%s-t%d.png"
                           % (name, self.turn))
            self.log("  after steer: state=%s cursor=%s"
                     % (self.state(fr), self.cursor_tile(fr)))
            # If steering left us on the full status window, close it
            # with Escape so the settle below is not pressing Space
            # at a window that never advances on Space.
            if self.state(fr) == "status_full":
                self.bot.key("Escape", 1.0)
                self.drain()
                fr = self.grab("item-after-escape-%s-t%d.png"
                               % (name, self.turn))
                self.log("  after Escape: state=%s cursor=%s"
                         % (self.state(fr), self.cursor_tile(fr)))
        if sweep:
            changed = self.sweep_item_window(name)
            self.log("  sweep ended: window changed=%s" % changed)
            fr = self.grab("item-after-sweep-%s-t%d.png"
                           % (name, self.turn))
            self.log("  after sweep: state=%s cursor=%s"
                     % (self.state(fr), self.cursor_tile(fr)))
            if self.state(fr) == "status_full":
                self.bot.key("Escape", 1.0)
                self.drain()
                fr = self.grab("item-after-sweep-escape-%s-t%d.png"
                               % (name, self.turn))
                self.log("  after sweep Escape: state=%s cursor=%s"
                         % (self.state(fr), self.cursor_tile(fr)))
        # ExpB run 4: after an interactive/sweep Escape we are back on
        # the p2 menu (state map/map_hud, no cursor). Space is a
        # confirm key in p2 (like Return), so the settle() below would
        # press Space and reopen the status window (run 4 FAIL). Close
        # p2 cleanly with standby instead: the item attempt is spent.
        if (interactive or sweep) and self.state(fr) in ("map", "map_hud") \
                and self.cursor_tile(fr) is None:
            self.bot.key("Down", 1.0)
            self.bot.key("Return", 1.5)
            self.drain()
            fr = self.grab("item-standby-%s-t%d.png" % (name, self.turn))
            self.log("  item attempt spent; standby -> state=%s cursor=%s"
                     % (self.state(fr), self.cursor_tile(fr)))
            return dest
        # If a target cursor is showing, drive it to the heal
        # target and confirm. Skip this after interactive steering:
        # the steering session already resolved the UI, and any ring
        # on the map afterwards is the normal map cursor, not an item
        # target (pressing Return on it would just reopen the unit's
        # status window, as happened in run s1-expB-003).
        cur = self.cursor_tile(fr)
        if not interactive and cur is not None and self.state(fr) in ("map", "map_hud"):
            tgt = target_pos if target_pos is not None else dest
            self.log("  target cursor at %s; moving to %s" % (cur, tgt))
            reached = self.move_ring(tgt, max_steps=8)
            fr = self.grab("item-target-%s-t%d.png" % (name, self.turn))
            self.log("  target ring at %s (wanted %s): state=%s"
                     % (reached, tgt, self.state(fr)))
            if reached == tgt:
                self.bot.key("Return", 2.0)
                self.drain()
                fr = self.grab("item-used-%s-t%d.png" % (name, self.turn))
                self.log("  after item confirm: state=%s cursor=%s"
                         % (self.state(fr), self.cursor_tile(fr)))
        self.settle(timeout=30, label="after-item-%s" % name)
        return dest

    # -- ExpB: friend T4 hold (S1-ANALYSIS §3/§7.1) ----------------------
    def act_hold(self, name, pos, enemies, occupied, guard):
        """Hold `name` clustered next to the guard (hero) instead of
        walking out to attack. T4 only: the friend died in the T4
        enemy phase in 16/16 runs by walking out to (5,16)/(6,15)
        to hit a soldier and getting surrounded on three sides;
        the one run it survived to T5 (run 42) is the one where its
        status window failed and it never walked out. The s5-s8
        trigger is the HERO's attack, so the friend's T4 attack
        contributes nothing to the story. Walk to a tile adjacent
        to the guard (choose_dest against the guard as a synthetic
        target) and standby (p2 Down) unconditionally. Returns the
        new tile, or None if the flow broke."""
        self.log("turn %d: %s HOLD at %s (guard %s)"
                 % (self.turn, name, pos, guard))
        if self.move_ring(pos) != pos:
            self.log("  move_ring missed %s at %s; trying Escape-cycling"
                     % (name, pos))
            if not self.select_unit_by_escape(name, pos):
                self.log("  FAIL: ring did not reach %s at %s" % (name, pos))
                return None
        self.bot.key("Return", 1.0)
        self.drain()
        fr = self.wait_state(lambda fr, st: st == "status_small",
                             timeout=10, label="status-%s" % name)
        if fr is None:
            self.log("  FAIL: status did not open for %s" % name)
            self.bot.key("Escape", 1.0)
            self.drain()
            return None
        self.log("  status open for %s" % name)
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
            self.log("  FAIL: no cursor in p1 for %s" % name)
            return None
        self.log("  p1 cursor at %s (unit at %s)" % (p1cur, pos))
        # Destination: a tile adjacent to the guard. choose_dest
        # with the guard as a synthetic target returns the closest
        # reachable tile within range 1 of the guard.
        dest = self.choose_dest(pos, p1cur, {"__guard__": guard},
                                MV.get(name, 4), occupied, focus=None,
                                rng=1, guard=guard)
        if dest != p1cur:
            reached = self.move_ring(dest, max_steps=10)
            if reached is None:
                self.log("  FAIL: p1 move broke for %s" % name)
                return None
            self.log("  p1 ring at %s (wanted %s)" % (reached, dest))
            dest = reached
        self.bot.key("Return", 2.0)
        self.drain()
        fr = self.wait_no_ring(timeout=10, label="p2-hold-%s" % name)
        if self.cursor_tile(fr) is not None:
            self.log("  FAIL: p2 did not open for %s (ring still at %s)"
                     % (name, self.cursor_tile(fr)))
            self.bot.key("Escape", 1.0)
            self.settle(timeout=8, label="cancel-p1-hold-%s" % name)
            return None
        fr = self.grab("p2-hold-%s-t%d.png" % (name, self.turn))
        self.log("  p2 open for %s at %s (walked from %s); standby"
                 % (name, dest, pos))
        self.bot.key("Down", 1.0)
        self.drain()
        self.bot.key("Return", 2.0)
        self.drain()
        fr = self.grab("after-hold-%s-t%d.png" % (name, self.turn))
        self.log("  %s holding at %s; state=%s cursor=%s"
                 % (name, dest, self.state(fr), self.cursor_tile(fr)))
        self.settle(timeout=8, label="after-hold-%s" % name)
        return dest

    def choose_dest(self, pos, p1cur, enemies, mv, occupied,
                    focus=None, rng=1, guard=None, prefer_leader=False):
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
        prefer_leader: when True, attack the leader instead of a
        soldier IF a tile within weapon range of the leader is
        reachable this turn. S1 run 44 probe (main coordinator
        2026-12-04): the friend's range-2 weapon was never tried
        on the leader -- the adjacent p2-disabled check was only
        ever verified for range-1 units, and whether the leader
        is the win condition is unknown. If no in-range leader
        tile is reachable, fall back to the normal soldier
        selection, so the unit never wastes a turn walking at a
        leader it cannot hit."""
        if not enemies:
            return p1cur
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
                    if t in reach or t in occupied:
                        continue
                    reach[t] = step
                    nxt_frontier.append(t)
            frontier = nxt_frontier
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
        # leader and a tile within weapon range of the leader is
        # reachable this turn, aim at the leader instead.
        if prefer_leader and "leader" in enemies:
            lp = enemies["leader"]
            if any(t != pos and abs(t[0] - lp[0]) + abs(t[1] - lp[1])
                   <= rng for t in reach):
                self.log("  %s: leader in range %s, preferring leader"
                         % ("friend", lp))
                et = lp
        # NOTE: do NOT return the unit's own tile when already
        # adjacent. Pressing Return on the current tile in p1
        # cancels back to the map instead of opening p2 (run 29/31
        # turn 8: hero and whiteblue both failed with 'p2 did not
        # open, ring still at (unit tile)'). The BFS below already
        # excludes the start tile, so fall through and let it pick
        # a 1-step move to another enemy-adjacent tile.
        # a reachable tile adjacent to the target: take the closest
        # (fewest steps from the unit, then nearest the guard, so
        # the party stays clustered instead of one unit walking off
        # alone to be killed)
        cands = []
        for t, step in reach.items():
            if t == pos:
                continue
            if abs(t[0] - et[0]) + abs(t[1] - et[1]) <= rng:
                dguard = (abs(t[0] - guard[0]) + abs(t[1] - guard[1])
                          if guard is not None else 0)
                cands.append((step, dguard, t))
        if cands:
            cands.sort()
            return cands[0][2]
        # no reachable adjacent tile: walk as far toward the target
        # as the flood fill allows (excluding the start tile, so
        # Return opens p2 instead of cancelling)
        others = [t for t in reach if t != pos]
        if not others:
            return p1cur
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
        # find an empty tile next to the ring and move there
        fr = self.grab()
        cur = self.cursor_tile(fr)
        if cur is None:
            # A failed unit action (run 42 turn 5: the whiteblue's
            # p1 cursor never appeared) can leave the game with no
            # ring on screen. Escape cancels any open window/menu
            # and returns to the map, where the ring reappears on
            # the current unit; retry a few times before giving up.
            for _ in range(3):
                self.bot.key("Escape", 1.0)
                fr = self.grab()
                cur = self.cursor_tile(fr)
                if cur is not None:
                    self.log("  END cursor recovered at %s" % (cur,))
                    break
        if cur is None:
            self.log("  FAIL: no cursor to start END from")
            return False
        # Try the adjacent tiles in preference order. A tile the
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
        if not cands:
            self.log("  FAIL: no empty tile adjacent to %s" % (cur,))
            return False
        opened = False
        for empty in cands:
            if self.move_ring(empty, max_steps=4) != empty:
                self.log("  ring did not reach empty tile %s; trying "
                         "next" % (empty,))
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
        # ExpB (S1-ANALYSIS §5/§7.3): do NOT call FAIL on the
        # timeout alone -- the banner may have been missed, or the
        # game may be sitting on the map with the phase already
        # over. Re-read the map first: drain any dialogue, resync
        # the camera, rescan units. Only a title screen is a
        # defeat; a readable map with a cursor and live friendlies
        # means the phase resolved late and the battle continues.
        self.drain("enemy-phase-timeout")
        fr = self.grab()
        if is_title(fr):
            self.log("  DEFEAT (recovery read): title screen")
            return False
        self.bot.measure_cam(fr)
        u = self.read_units("enemy-phase-retry-t%d.png" % self.turn)
        friendlies = {k: v for k, v in u.items()
                      if k in FRIENDLIES and v is not None}
        cur = self.cursor_tile(fr)
        self.log("  recovery read: state=%s cursor=%s units=%s"
                 % (self.state(fr), cur, u))
        if (self.state(fr) in ("map", "map_hud") and cur is not None
                and friendlies):
            self.log("  enemy phase resolved late (recovered); "
                     "continuing turn %d" % (self.turn + 1))
            return True
        return False

    # -- ExpB: cut-in resync + victory confirmation (S1-ANALYSIS §7.3)
    def resync(self, label=""):
        """Force a camera resync + full-map unit rescan. Used after
        a story cascade (s5-s8 moves every unit and jumps the
        camera) and whenever a read comes back empty: icon-search
        the camera from enemy anchors first, terrain-measure second,
        then re-read all units. Returns the fresh unit dict."""
        fr = self.grab()
        if not self.bot.recover_camera(fr, self.enemy_anchors()):
            self.bot.measure_cam(fr)
        u = self.read_units("resync-%s.png" % label)
        self.log("  resync (%s): cam=%s units=%s"
                 % (label, self.bot.cam, u))
        return u

    def confirm_victory(self):
        """Victory needs POSITIVE evidence (S1-ANALYSIS §5): the
        runs 2/11 'VICTORY' were false positives from all-None
        reads with 0 post-battle pages. On an apparent
        no-enemies-left: force a resync + full rescan (saved as
        self._victory_rescan); if any enemy reappears it was a read
        failure; if still none, drain post-battle dialogue and
        require >= 1 page (s9) as the positive evidence. Returns
        (confirmed, enemies): confirmed True only with >= 1 page.
        NOTE: a last enemy killed by a COUNTERATTACK in the enemy
        phase would have its s9 pages drained inside
        wait_enemy_phase, so a fresh drain here could read 0 on a
        real win -- that edge is logged, not claimed, until the
        s9-page content check exists."""
        u = self.resync("victory-check")
        self._victory_rescan = u
        enemies = {k: v for k, v in u.items()
                   if _is_enemy(k) and v is not None}
        if enemies:
            self.log("  victory check: enemies reappeared on rescan "
                     "%s -- read failure, NOT victory" % (enemies,))
            self.cur_enemies = dict(enemies)
            return False, enemies
        n = self.drain("post-battle-confirm")
        self.log("  victory check: no enemies on rescan; post-battle "
                 "dialogue drained %d pages" % n)
        if n >= 1:
            self.log("  VICTORY CONFIRMED (s9 dialogue flowing)")
            return True, {}
        self.log("  VICTORY UNCONFIRMED (0 post-battle pages) -- "
                 "not a win, treating as read failure")
        return False, {}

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
            fpos = {}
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
                if not enemies and friendlies:
                    # ExpB: positive evidence only (S1-ANALYSIS §5).
                    confirmed, _resc = self.confirm_victory()
                    if confirmed:
                        break
                    if _resc:
                        enemies = _resc
                        u = self._victory_rescan
                        friendlies = {k: v for k, v in u.items()
                                      if k in FRIENDLIES
                                      and v is not None}
                        self.log("  victory was a read failure; "
                                 "continuing turn %d" % self.turn)
                    else:
                        self.log("FAIL: victory unconfirmed and no "
                                 "enemies on rescan (turn %d)"
                                 % self.turn)
                        return 1
                if not friendlies:
                    self.log("FAIL: no friendlies readable on turn %d"
                             % self.turn)
                    return 1
                acted = {}
                fpos.update(friendlies)
                # keep the Bot's true_pos current for the friendlies:
                # camera_from_units votes from it, and stale positions
                # corrupt the camera (run 10 turn 3)
                self.bot.set_true_pos(fpos)
                # focus fire: one soldier for the whole turn, the one
                # nearest the hero (recomputed from the live enemy
                # list each turn; falls back inside choose_dest if
                # it is already dead)
                hero_pos = friendlies.get("hero")
                soldiers = [v for k, v in enemies.items()
                           if k != "leader"]
                focus = None
                if hero_pos is not None and soldiers:
                    focus = min(soldiers,
                                key=lambda e: abs(e[0] - hero_pos[0])
                                + abs(e[1] - hero_pos[1]))
                self.log("  turn %d focus target: %s" % (self.turn, focus))
                self._focus_hero_pos = hero_pos
                # Iterate the TRACKED friendlies (fpos), not just the
                # turn-start read: a greyed friendly reads as None
                # but is alive on its tracked tile (run 17 turn 6:
                # the friend sat on (9,14) unreadable); acting from
                # fpos lets it fight, and the status-open failure
                # inside act_unit cleanly skips it if it is really
                # gone.
                # ExpB (S1-ANALYSIS §7.2): on leader-only turns
                # (T3/T6) the friend acts FIRST -- the range-2
                # leader test needs the friend on a tile within 2
                # of the leader, and in run 40 the hero took (8,15)
                # first, so the friend never got in range.
                _order = list(fpos.keys())
                if not soldiers and "leader" in enemies:
                    _order = ((["friend"] if "friend" in _order else [])
                              + [n for n in _order if n != "friend"])
                    self.log("  leader-only turn: friend acts first "
                             "(range-2 leader test)")
                for name in _order:
                    # Look the unit up in fpos, not in the turn-start
                    # snapshot: a story cascade (run 16: s5-s8 after
                    # the hero's attack) can move every unit, and
                    # acting from a stale tile fails the status open
                    # and the END. fpos is refreshed from the live
                    # read after each action below.
                    pos = fpos.get(name)
                    if pos is None:
                        self.log("  SKIP %s: no live position" % name)
                        continue
                    occupied = set(fpos.values()) | set(enemies.values())
                    if self.turn == 4 and name == "friend":
                        # ExpB (S1-ANALYSIS §3): T4 friend HOLD --
                        # walking out to attack got the friend
                        # surrounded and killed in the T4 enemy
                        # phase in 16/16 runs; the s5-s8 trigger is
                        # the hero's attack, so the friend's T4
                        # attack contributes nothing.
                        newpos = self.act_hold(name, pos, enemies,
                                               occupied,
                                               guard=fpos.get("hero"))
                    else:
                        # ExpB: the leader test runs ONLY on
                        # leader-only turns (T3/T6). Preferring the
                        # leader on soldier turns walked the friend
                        # north to (8,15)/(9,15) on T1/T2, cost its
                        # focus-fire attacks, and the party wiped
                        # in the T2 enemy phase (probe run 1).
                        _leader_only = not any(
                            k != "leader" for k in enemies)
                        newpos = self.act_unit(name, pos, enemies, occupied,
                                               focus,
                                               guard=fpos.get("hero"),
                                               prefer_leader=(name == "friend"
                                                              and _leader_only))
                    if newpos is not None:
                        acted[name] = newpos
                        fpos[name] = newpos
                        self.bot.set_true_pos({name: newpos})
                    elif name not in friendlies:
                        # Acted from a tracked tile only (the unit
                        # was unreadable at turn start) and failed:
                        # the tracked tile is stale (run 23 turn 7:
                        # the friend is really on (9,14), not the
                        # tracked (6,15)). Drop it so the bot stops
                        # hammering the wrong tile turn after turn;
                        # the END's retry loop still avoids its real
                        # tile if it is picked by mistake.
                        self.log("  dropping %s from tracking (stale "
                                 "tile %s)" % (name, pos))
                        fpos.pop(name, None)
                        self.bot.drop_true_pos(name)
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
                    _hp = fpos.get("hero")
                    _sol = [v for k, v in enemies.items()
                            if k != "leader"]
                    if _hp is not None and _sol:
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
                        # ExpB: positive evidence only (S1-ANALYSIS
                        # §5); a rescan that finds enemies again
                        # means the apparent win was a read failure.
                        confirmed, _resc = self.confirm_victory()
                        if confirmed:
                            break
                        if _resc:
                            enemies = _resc
                            self.cur_enemies = dict(enemies)
                            self.log("  victory was a read failure; "
                                     "continuing turn %d" % self.turn)
                        else:
                            self.log("FAIL: victory unconfirmed and "
                                     "no enemies on rescan after %s "
                                     "(turn %d)" % (name, self.turn))
                            return 1
                    if not enemies and not friendlies2:
                        self.log("FAIL: no units readable after %s "
                                 "(turn %d)" % (name, self.turn))
                        return 1
                if not enemies:
                    break
                occupied = set(fpos.values()) | set(enemies.values())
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
        """Victory: drain the post-battle dialogue (s9-s11), watch the
        son join and the boarding. Returns 0 when the flow settles."""
        self.log("post-battle: draining dialogue")
        deadline = time.time() + 300
        total = 0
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
        self.log("POST-BATTLE DONE (drained %d pages)" % total)
        return 0


def main():
    bb = BattleBot(OUT)
    return bb.run()

if __name__ == "__main__":
    sys.exit(main())
