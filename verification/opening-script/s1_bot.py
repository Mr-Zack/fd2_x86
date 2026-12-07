"""S1 state-driven bot for the original FD2 first battle (DOSBox-X).

Drives the original to the battle and through it, verifying the
screen state from every frame before sending the next key. Any
dialogue that appears is drained (Return per page) and recorded
with a timestamp and screenshot. The cursor bracket is located by
template matching (s1_state.find_cursor); unit positions come from
t5_battle_bot.read_units.

States (s1_state.classify): dialogue_top, dialogue_bottom,
status_full, banner, map_hud, map. The cursor ring is visible in
Map/P1/TargetSelect and hidden in Status/P2/menus/dialogue/banner.
"""
import fcntl, hashlib, os, pty, subprocess, sys, termios, time
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from s1_state import (classify, find_cursor, load_frame,
                      measure_camera, camera_from_units)
import t5_battle_bot
from t5_battle_bot import read_units

REPO = Path("/home/hatch/workspace/fd2_x86")
ORIG = Path("/home/hatch/workspace/fd2")
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"
REF138 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-138-native.png"
REF140 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-140-native.png"

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

class Bot:
    def __init__(self, out_dir, display=":99", copy_dir=None):
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.display = display
        self.copy = Path(copy_dir or ("/tmp/fd2-s1-" + self.out.name))
        self.conf = REPO / "verification" / "opening-script" / "dosbox-fd2-s1.conf"
        self.hud_ref = load_frame(str(REF140))
        self.ref138 = load_frame(str(REF138))
        self.wid = None
        self.proc = None
        self.logf = None
        self.t0 = time.time()
        self.n_dlg = 0
        self.events = []
        self.frame_i = 0
        # Camera (camx, camy) and the units' known true tiles.
        # The camera moves when entering p1 (312 -> 288); tile reads
        # must use the current camera or they are off by a tile.
        self.cam = (0, 312)
        self.true_pos = {
            'hero': (7, 14), 'friend': (8, 16), 'whiteblue': (11, 17),
            'leader': (10, 15), 'soldier1': (2, 18), 'soldier2': (3, 18),
            'soldier3': (5, 19)}

    def log(self, msg):
        line = "[%7.2f] %s" % (time.time() - self.t0, msg)
        print(line, flush=True)
        self.events.append(line)
        # Run 125 (coordinator, 2026-12-07, Zack): flush every
        # line to events.log as it is logged, so a hard kill (VM
        # restart) cannot lose the buffered log -- the seventh
        # attempt died in the T11 enemy phase with no events.log
        # at all, and the T11 start state was unrecoverable.
        # Opening in append mode and closing per line flushes to
        # disk immediately. save_events() still rewrites the full
        # file at the end (same content, idempotent).
        try:
            with open(self.out / "events.log", "a") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def start(self):
        sh(f"rm -rf {self.copy}")
        sh(f"cp -a {ORIG} {self.copy}")
        assert sha256(self.copy / "FD2.EXE") == EXE_SHA
        assert sha256(self.copy / "FD2.SAV") == SAV_SHA
        # Run 125 (coordinator): live memory read. The DOSBox-X binary
        # and MCP port are overridable by env var so the mainline path
        # is untouched when they are unset (default = system binary,
        # no MCP). Set S1_DOSBOX_BIN to a debugger-enabled build and
        # S1_MCP_PORT=58991 for a memory-read run only; revert by
        # unsetting them. Never point the mainline at the debug build.
        dosbox_bin = os.environ.get("S1_DOSBOX_BIN", "/usr/bin/dosbox-x")
        mcp_port = os.environ.get("S1_MCP_PORT")
        dosbox_section = "[dosbox]\nmachine=svga_s3\nmemsize=16\n"
        if mcp_port:
            dosbox_section += "mcp_server=%s\n" % mcp_port
        self.conf.write_text(
            "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
            "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
            + dosbox_section + "\n[cpu]\ncore=auto\ncycles=auto\n\n"
            "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
            "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % self.copy)
        self.logf = open(self.out / "dosbox.log", "w")
        # Run 125 (coordinator): PTY mode for the live memory read.
        # The 2024.03.01 debug build has NO MCP protocol, so the
        # debugger (ncurses UI) must run on a terminal. When
        # S1_DOSBOX_PTY=1, spawn DOSBox-X on a PTY slave (new session,
        # slave as controlling terminal) and start a separate
        # pty_bridge.py helper that owns the PTY master and forwards
        # debugger commands from a Unix socket (self.out /
        # "dosbox-pty.sock"). The bridge is a SEPARATE process so that
        # SIGSTOPping the bot (during the memory read) does not stop
        # the control path. Unset S1_DOSBOX_PTY for the normal path.
        self.pty_bridge = None
        self.pty_sock = None
        if os.environ.get("S1_DOSBOX_PTY"):
            master_fd, slave_fd = pty.openpty()
            self.pty_sock = str(self.out / "dosbox-pty.sock")
            bridge = (Path(__file__).parent / "pty_bridge.py")
            self.pty_bridge = subprocess.Popen(
                [sys.executable, str(bridge), str(master_fd),
                 self.pty_sock, str(self.out / "dosbox-pty.log")],
                pass_fds=(master_fd,), close_fds=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            def _preexec():
                os.setsid()
                fcntl.ioctl(slave_fd, termios.TIOCSCTTY, 0)
            self.proc = subprocess.Popen(
                ["/lib64/ld-linux-x86-64.so.2", dosbox_bin,
                 "-conf", str(self.conf)],
                stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
                preexec_fn=_preexec, close_fds=True,
                # The debugger is an ncurses UI on the PTY; it needs
                # a real TERM (the shell here has TERM=dumb, which
                # makes ncurses fail with "Error opening terminal:
                # unknown" and kills DOSBox-X on Alt+Pause).
                env=dict(os.environ, DISPLAY=self.display, TERM="xterm"),
                cwd=str(REPO))
            os.close(slave_fd)
            self.log("DOSBox (PTY mode) pid %s, bridge pid %s, sock %s"
                     % (self.proc.pid, self.pty_bridge.pid, self.pty_sock))
        else:
            self.proc = subprocess.Popen(
                ["/lib64/ld-linux-x86-64.so.2", dosbox_bin,
                 "-conf", str(self.conf)],
                stdout=self.logf, stderr=subprocess.STDOUT,
                env=dict(os.environ, DISPLAY=self.display), cwd=str(REPO))
        self.wid = self._find_window()
        assert self.wid, "DOSBox window did not appear"
        self.log("DOSBox window %s on %s" % (self.wid, self.display))
        time.sleep(3)

    def _find_window(self):
        for _ in range(15):
            r = sh(f"DISPLAY={self.display} xdotool search --name 'DOSBox'")
            for w in r.stdout.split():
                n = sh(f"DISPLAY={self.display} xdotool getwindowname {w}").stdout
                if "FD2" in n and "Quit" not in n:
                    return w
            time.sleep(1)
        return None

    def grab(self, name=None):
        """Grab the 320x200 native frame; optionally save it."""
        raw = self.out / "_root.png"
        sh(f"DISPLAY={self.display} import -window root {raw}")
        root = np.asarray(Image.open(raw).convert("RGB"))
        game = root[201:601, 192:832]
        fr = np.asarray(Image.fromarray(game[::2, ::2]).convert("RGB")).astype(int)
        if name:
            Image.fromarray(fr.astype(np.uint8)).save(self.out / name)
        return fr

    def frame_match(self, fr, ref):
        return float(np.mean(np.all(fr == ref, axis=2)))

    def state(self, fr):
        return classify(fr, self.hud_ref)

    def cursor(self, fr):
        """Cursor (score, tx, ty) using the current camera."""
        return find_cursor(fr, *self.cam)

    def set_true_pos(self, pos):
        """Sync the known true tiles of the friendlies (the BattleBot
        tracks them in fpos as units walk/act). camera_from_units
        votes from these, so they must stay current; the battle-start
        layout alone goes stale as soon as anyone moves."""
        self.true_pos.update(pos)

    def drop_true_pos(self, name):
        """Forget a unit's tracked tile (its position is stale and
        the bot keeps failing to act it from there)."""
        self.true_pos.pop(name, None)

    def units(self, frame_path):
        """read_units with the current camera; also refresh the camera
        from the friendlies' reported positions (their true tiles are
        kept current via set_true_pos). The reported tiles are
        re-expressed in true tiles before returning."""
        t5_battle_bot.CAMX, t5_battle_bot.CAMY = self.cam
        u = read_units(frame_path)
        cam = camera_from_units(u, self.true_pos, assumed=self.cam)
        if cam != self.cam:
            self.log("camera %s -> %s" % (self.cam, cam))
            self.cam = cam
            # re-read with the corrected camera so the caller gets
            # true tiles
            t5_battle_bot.CAMX, t5_battle_bot.CAMY = self.cam
            u = read_units(frame_path)
        return u

    def measure_cam(self, fr):
        """Terrain-based camera measurement (Map/p2 states only)."""
        cam = measure_camera(fr)
        if cam != self.cam:
            self.log("camera %s -> %s (terrain)" % (self.cam, cam))
            self.cam = cam
        return cam

    def search_camera(self, fr, max_tiles=6, extra=None):
        """Recover the camera by matching unit icons at their known
        tiles, searching candidate cameras around the current one.
        extra: optional {(name): (icon_idx, (tx, ty))} for enemy
        anchors (soldiers do not move during the player's turn, so
        their turn-start tiles are current; with 8 soldiers on the
        map in the late battle they are the most numerous anchors,
        and the friendly-only search starves in TargetSelect where
        only the attacker is still coloured -- run 37/38 turn 10:
        the whiteblue alone could not meet the >= 2 threshold)."""
        icons = t5_battle_bot.load_icons()
        ICON = {"hero": 1, "friend": 49, "whiteblue": 361}
        # candidate anchors: (icon_idx, (tx, ty))
        anchors = []
        for name, pos in self.true_pos.items():
            if name in ICON and pos is not None:
                anchors.append((ICON[name], pos))
        if extra:
            for name, (idx, pos) in extra.items():
                if pos is not None:
                    anchors.append((idx, pos))
        best = (0, None)
        cx, cy = self.cam
        for dty in range(-max_tiles, max_tiles + 1):
            for dtx in range(-max_tiles, max_tiles + 1):
                camx, camy = cx + dtx * 24, cy + dty * 24
                hits = 0
                for base, pos in anchors:
                    tx, ty = pos
                    sx = 4 + tx * 24 - camx
                    matched = False
                    # try the base icon and its +-1 neighbours, as
                    # match_unit does: the frame's sprite is usually
                    # base-1 (turn4-start: hero icon 0 not 1, friend
                    # 48 not 49, whiteblue 360 not 361, all frac 1.0)
                    for idx in (base - 1, base, base + 1):
                        if idx < 0 or idx >= len(icons):
                            continue
                        rgb, mask = icons[idx]
                        rgb = np.asarray(rgb).astype(int)
                        mask = np.asarray(mask)
                        n = int(mask.sum())
                        if n == 0:
                            continue
                        for dy in (-1, 0, 1):
                            sy = 24 * ty - camy - 2 + dy
                            if (sx < 0 or sx + 24 > 320
                                    or sy < 0 or sy + 24 > 200):
                                continue
                            crop = fr[sy:sy + 24, sx:sx + 24]
                            if crop.shape != (24, 24, 3):
                                continue
                            eq = np.all(crop == rgb, axis=2)
                            if int((eq & mask).sum()) / n >= 0.9:
                                matched = True
                                break
                        if matched:
                            break
                    if matched:
                        hits += 1
                if hits > best[0]:
                    best = (hits, (camx, camy))
        if best[0] >= 2:
            return best[1]
        return None

    def recover_camera(self, fr, extra=None):
        """Try the unit-icon camera search; on success set self.cam
        and return True. Falls back to the terrain measure_cam
        only when the icon search finds nothing."""
        cam = self.search_camera(fr, extra=extra)
        if cam is not None and cam != self.cam:
            self.log("camera %s -> %s (icon search)"
                     % (self.cam, cam))
            self.cam = cam
            return True
        return False

    def key(self, k, wait=0.3):
        sh(f"DISPLAY={self.display} xdotool key --window {self.wid} {k}")
        if wait:
            time.sleep(wait)

    def wait_for(self, pred, timeout=20, poll=0.3, label=""):
        """Poll frames until pred(fr, state) is true. Returns the frame
        or None on timeout. Dialogues are NOT auto-drained here."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            fr = self.grab()
            st = self.state(fr)
            if pred(fr, st):
                return fr
            time.sleep(poll)
        self.log("TIMEOUT waiting for %s" % label)
        return None

    def drain_dialogue(self, max_pages=40):
        """While a dialogue box is showing, record each page and press
        Return to advance. Returns the number of pages drained."""
        pages = 0
        while pages < max_pages:
            fr = self.grab()
            st = self.state(fr)
            if st not in ("dialogue_top", "dialogue_bottom"):
                return pages
            self.n_dlg += 1
            name = "dlg-%02d-%s.png" % (self.n_dlg, st)
            Image.fromarray(fr.astype(np.uint8)).save(self.out / name)
            self.log("dialogue page %d: %s -> %s" % (self.n_dlg, st, name))
            pages += 1
            prev = fr
            self.key("Return", 0.5)
            # wait for the page to change (typewriter finishes first)
            for _ in range(20):
                time.sleep(0.3)
                fr2 = self.grab()
                if not np.array_equal(fr2, prev):
                    break
        return pages

    def stop(self):
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        if self.logf:
            self.logf.close()
        self.log("original FD2.EXE SHA still: %s"
                 % (sha256(ORIG / "FD2.EXE") == EXE_SHA))

    def save_events(self):
        (self.out / "events.log").write_text("\n".join(self.events) + "\n")
