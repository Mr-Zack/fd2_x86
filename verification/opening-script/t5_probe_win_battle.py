"""T5 win-battle probe (original): drive to the first battle on DISPLAY
:98 (separate Xvfb, so it never touches the reviewer's :99 audit),
play the battle with a scripted bot until victory/defeat, then capture
the post-battle flow (dialogue? map? second battle?) frame by frame.

Bot: each player phase, for each friendly (hero/friend/whiteblue),
move toward the nearest enemy (BFS, MV=4 conservative) and attack an
adjacent enemy; then END the turn. Enemy phase runs on its own.
State is re-read from the screen after every enemy phase via
t5_battle_bot.read_units. Frames/log in t5-probe6/.
"""
import hashlib, os, subprocess, sys, time
from pathlib import Path
from collections import deque
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from t5_battle_bot import read_units

REPO = Path("/home/hatch/workspace/fd2_x86")
OUT = REPO / "verification" / "opening-script" / "t5-probe6"
ORIG = Path("/home/hatch/workspace/fd2")
COPY = Path("/tmp/fd2-t5-probe6")
CONF = REPO / "verification" / "opening-script" / "dosbox-fd2-t1.conf"
DISPLAY = ":98"
EXE_SHA = "8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b"
SAV_SHA = "1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af"
REF138 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-138-native.png"
REF140 = REPO / "verification" / "opening-script" / "run2" / "native" / "step-140-native.png"
LOG = None

def log(*a):
    msg = " ".join(str(x) for x in a)
    print(msg, flush=True)
    if LOG is not None:
        LOG.write(msg + "\n"); LOG.flush()

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def find_window():
    for _ in range(15):
        r = sh(f"DISPLAY={DISPLAY} xdotool search --name 'DOSBox'")
        for w in r.stdout.split():
            n = sh(f"DISPLAY={DISPLAY} xdotool getwindowname {w}").stdout
            if "FD2" in n and "Quit" not in n:
                return w
        time.sleep(1)
    return None

def grab_native(path):
    raw = OUT / "probe-root.png"
    sh(f"DISPLAY={DISPLAY} import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    if root.shape[:2] != (768, 1024):
        log("WARN root shape", root.shape)
        return None
    game = root[201:601, 192:832]
    Image.fromarray(game[::2, ::2]).save(path)
    return path

def key(wid, k, wait=0.5):
    sh(f"DISPLAY={DISPLAY} xdotool key --window {wid} {k}")
    if wait:
        time.sleep(wait)

def frame_match(p, ref):
    a = np.asarray(Image.open(p).convert("RGB")).astype(int)
    b = np.asarray(Image.open(ref).convert("RGB")).astype(int)
    return float(np.mean(np.all(a == b, axis=2)))

def stable(frames=3, interval=1.0, thresh=0.995):
    """True if the screen is stable (no animation running)."""
    prev = None
    for _ in range(frames):
        p = OUT / "probe-stab.png"
        grab_native(p)
        a = np.asarray(Image.open(p).convert("RGB")).astype(int)
        if prev is not None:
            m = float(np.mean(np.all(a == prev, axis=2)))
            if m < thresh:
                return False
        prev = a
        time.sleep(interval)
    return True

def wait_stable(timeout=30):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if stable(2, 0.8):
            return True
    return False

# --- battle geometry ---
MV = 4  # conservative for all friendlies (hero verified MV 4)

def bfs_reachable(sx, sy, mv, blocked):
    """Tiles reachable within mv steps (Manhattan, 4-dir), avoiding blocked."""
    seen = {(sx, sy): 0}
    q = deque([(sx, sy)])
    while q:
        x, y = q.popleft()
        d = seen[(x, y)]
        if d >= mv:
            continue
        for nx, ny in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
            if not (0 <= nx < 24 and 0 <= ny < 24):
                continue
            if (nx, ny) in blocked or (nx, ny) in seen:
                continue
            seen[(nx, ny)] = d + 1
            q.append((nx, ny))
    return seen

def manhattan(a, b):
    return abs(a[0]-b[0]) + abs(a[1]-b[1])

def plan_move(unit_pos, enemies, occupied):
    """Return (dest_tile, target_tile_or_None). dest is reachable within MV,
    adjacent to an enemy if possible (attack), else closest to an enemy."""
    blocked = set(occupied) - {unit_pos}
    reach = bfs_reachable(unit_pos[0], unit_pos[1], MV, blocked)
    # attack: a reachable tile adjacent to an enemy
    best = None
    for (tx, ty), d in reach.items():
        for e in enemies:
            if manhattan((tx, ty), e) == 1:
                # prefer the closest enemy, then the shortest walk
                score = (manhattan(e, unit_pos), d)
                if best is None or score < best[0]:
                    best = (score, (tx, ty), e)
    if best:
        return best[1], best[2]
    # approach: reachable tile minimising distance to nearest enemy
    best = None
    for (tx, ty), d in reach.items():
        nd = min(manhattan((tx, ty), e) for e in enemies)
        score = (nd, d)
        if best is None or score < best[0]:
            best = (score, (tx, ty), None)
    return best[1], None

def move_cursor(wid, cur, dest):
    """Arrow-key the cursor from cur tile to dest tile. Returns new pos."""
    x, y = cur
    dx, dy = dest
    while x < dx:
        key(wid, "Right", 0.35); x += 1
    while x > dx:
        key(wid, "Left", 0.35); x -= 1
    while y < dy:
        key(wid, "Down", 0.35); y += 1
    while y > dy:
        key(wid, "Up", 0.35); y -= 1
    return (x, y)

def act_unit(wid, uname, upos, enemies, occupied, cur):
    """Move+attack (or approach+standby) one friendly. Returns (new_cursor, acted)."""
    dest, target = plan_move(upos, enemies, occupied)
    log(f"  {uname} at {upos} -> dest {dest} target {target}")
    cur = move_cursor(wid, cur, upos)
    key(wid, "Return", 1.0)   # status window
    key(wid, "Up", 1.0)       # p1
    cur = move_cursor(wid, cur, dest)
    key(wid, "Return", 1.5)   # walk -> p2 (or p2 in place)
    if target is not None:
        key(wid, "Up", 0.8)   # select attack
        key(wid, "Return", 1.0)  # target select
        key(wid, "Return", 2.5)  # confirm attack
        wait_stable(15)
        log(f"  {uname} attacked {target}")
        return dest, True
    # no adjacent enemy: standby in p2 (Down) if we moved, else Escape
    if dest != upos:
        key(wid, "Down", 0.8)  # standby
        key(wid, "Return", 1.0)
        wait_stable(10)
        log(f"  {uname} moved to {dest}, standby")
    else:
        key(wid, "Escape", 0.8)
        log(f"  {uname} no move, escape p1")
    return dest, True

def end_turn(wid, cur):
    """Cursor to an empty tile -> MenuA -> Down (END) -> Return x2."""
    # find an empty tile near the cursor (use (7,15) if free, else (0,13))
    cur = move_cursor(wid, cur, (7, 15))
    key(wid, "Return", 1.0)  # MenuA (or status if a unit is there)
    grab_native(OUT / "end-menua.png")
    key(wid, "Down", 0.8)    # END
    key(wid, "Return", 1.0)  # confirm dialog
    grab_native(OUT / "end-confirm.png")
    key(wid, "Return", 1.0)  # confirm YES
    log("  END pressed, waiting for enemy phase")
    wait_stable(20)

def main():
    global LOG
    OUT.mkdir(parents=True, exist_ok=True)
    LOG = open(OUT / "bot.log", "w")
    sh(f"rm -rf {COPY}")
    sh(f"cp -a {ORIG} {COPY}")
    assert sha256(COPY / "FD2.EXE") == EXE_SHA
    assert sha256(COPY / "FD2.SAV") == SAV_SHA
    CONF.write_text(
        "[sdl]\nfullscreen=false\nfulldouble=false\nfullresolution=original\n"
        "windowresolution=1024x768\noutput=surface\nautolock=false\nwaitonerror=true\n\n"
        "[dosbox]\nmachine=svga_s3\nmemsize=16\n\n[cpu]\ncore=auto\ncycles=auto\n\n"
        "[mixer]\nnosound=false\nrate=44100\n\n[sblaster]\nsbtype=sb16\nsbbase=220\nirq=7\ndma=1\nhdma=5\n\n"
        "[autoexec]\nmount c %s\nc:\nFD2.EXE\n" % COPY)
    logf = open(OUT / "probe-dosbox.log", "w")
    proc = subprocess.Popen(
        ["/lib64/ld-linux-x86-64.so.2", "/usr/bin/dosbox-x", "-conf", str(CONF)],
        stdout=logf, stderr=subprocess.STDOUT,
        env=dict(os.environ, DISPLAY=DISPLAY), cwd=str(REPO))
    try:
        wid = find_window()
        assert wid, "DOSBox window did not appear"
        log("DOSBox window:", wid, "on", DISPLAY)
        time.sleep(3)
        for _ in range(6):
            key(wid, "Return", 1.5)
        deadline = time.time() + 900
        cut_path = OUT / "probe-cut-in.png"
        found = False
        while time.time() < deadline:
            key(wid, "Return", 0.8)
            grab_native(cut_path)
            if frame_match(cut_path, REF138) > 0.90:
                log("battle cut-in detected"); found = True; break
        if not found:
            log("FAIL: no battle cut-in"); return 1
        hud_path = OUT / "probe-hud.png"
        for i in range(40):
            time.sleep(0.5)
            grab_native(hud_path)
            if frame_match(hud_path, REF140) > 0.90:
                log("HUD up"); break
        # ---- battle loop ----
        cur = (7, 14)  # cursor starts on hero
        for turn in range(1, 16):
            grab_native(OUT / f"turn{turn:02d}-start.png")
            units = read_units(str(OUT / f"turn{turn:02d}-start.png"))
            log(f"turn {turn} units: {units}")
            friendlies = {k: (v[0], v[1]) for k, v in units.items()
                          if v and k in ("hero", "friend", "whiteblue")}
            enemies = [(v[0], v[1]) for k, v in units.items()
                       if v and k not in ("hero", "friend", "whiteblue")]
            if not enemies:
                log("VICTORY: no enemies left")
                break
            if not friendlies:
                log("DEFEAT: no friendlies left")
                break
            occupied = set(friendlies.values()) | set(enemies)
            for uname in ("hero", "friend", "whiteblue"):
                if uname not in friendlies:
                    continue
                upos = friendlies[uname]
                cur, _ = act_unit(wid, uname, upos, enemies, occupied, cur)
                # refresh enemy list (an attack may have killed one)
                occupied.discard(upos)
                occupied.add(cur if cur != upos else upos)
                # re-read to see if the target died (cheap: only if attacked)
                grab_native(OUT / f"turn{turn:02d}-{uname}.png")
                u2 = read_units(str(OUT / f"turn{turn:02d}-{uname}.png"))
                enemies = [(v[0], v[1]) for k, v in u2.items()
                           if v and k not in ("hero", "friend", "whiteblue")]
                if not enemies:
                    break
            if not enemies:
                log("VICTORY after actions")
                break
            end_turn(wid, cur)
            wait_stable(25)
            cur = (7, 14)  # cursor resets to hero at player phase (approx)
        # ---- post-battle observation ----
        log("post-battle: capturing frames for 60 s")
        for i in range(12):
            time.sleep(5)
            grab_native(OUT / f"post-{i:02d}.png")
            log(f"  post frame {i} saved")
        log("RESULT: battle loop done; inspect post-*.png for the next scene")
        return 0
    finally:
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
        if LOG:
            LOG.close()
        print("original FD2.EXE SHA still:", sha256(ORIG / "FD2.EXE") == EXE_SHA, flush=True)

if __name__ == "__main__":
    sys.exit(main())
