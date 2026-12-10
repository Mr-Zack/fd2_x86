#!/usr/bin/env python3
"""T17-fix3 verification (port), on the post-fix build (SHA b6764f24):
leak fix, overview dot colours, p1 top-row probe, PgUp overview,
p2 static-box rects.

Drives the PORT through the opening chain to the first battle (same Run
pattern as t17_verify_fix2_port.py) and checks:

  0. p2 static boxes at (8,14) after a 1-step walk: settled p2 frame,
     12-frame blink-min vs the original
     t17-orig-controls/D-after-confirm.png -- whole frame and each
     box rect separately. The reference is p2 centred on (8,14)
     (border x172..243, tile origin (196,28)), so the port must
     walk there first; comparing a (7,14) case-A p2 against it
     compares box art against terrain/sprite (first fix3 run:
     ~478px rect diffs, driver bug, not a port bug). The top box
     is compared on its art rows only (y8..21): its bottom rows
     are covered by the acting unit's sprite (idle animation).
     p2 Escape restores the hero to (7,14), so sections 1-2 are
     unaffected.
  1. p1 top-row probe (T19-corrected 2026-12-10: the original DOES move
     (4,14)->(4,13) with the camera scrolling (0,312)->(0,288);
     MEMDUMP ground truth + REA 0x11b48. The old "original stays at
     (4,14)" note was a stale-camera misread -- the ring's screen
     position is identical for (4,14)@cam312 and (4,13)@cam288.
     The probe now CHECKS cursor (4,13) + cam (0,288). Hero
     UnitTurn, Left x3, Up; the battle step log's cursor/cam after
     the Up key decides it; the walk-start path confirms it.
  2. Item-target state leak (fix A), over two turns: T1 walk the
     hero to (5,16), standby, END the turn; T2 walk to (5,18)
     (adjacent to soldier (5,19)), p2 Right (item) -> item menu
     Right (EQUIP) -> picker Space (equip sword) -> Escape -> item
     menu -> Escape -> p2 -> Up (attack) -> Space (target select)
     -> Escape must log "target select Escape -> p2" (before the
     fix it returned to the picker), then Space -> Space must log
     "combat: unit 0 -> unit" (attack resolves, no GIVE branch).
     Two turns are needed: in T1 no attackable enemy is adjacent
     to any hero-reachable tile -- the only adjacent enemy at
     (9,15) is the leader, who is unattackable (task 14:
     attackTargets skips !targetable, so the attack slot is
     disabled and Space reopens the item menu; the fifth fix3 run
     died at "no attack target select" on exactly this). Walk
     paths are the DFS-first model (t17_compare_path_order.py):
     T1 (6,14)(5,14)(5,15)(5,16), T2 (5,17)(5,18); all tiles
     cat 0 cost 1. The walk-path regex uses greedy (.*), NOT
     non-greedy (.*?): (.*?) stops at the first ')' of the first
     tile, so the fifth run reported got=(8,14 although the port
     log has the full (8,14)(9,14)(9,15) path.
  3. Overview colours (fix C): F1 and PgUp each open the overview;
     the 96x96 rect at (112,52) vs the original
     t17-orig-overview/ov-open-00.png, 4-frame blink-min. The dot
     colours were wrong (BGR channel values used as palette indices:
     101/60/117/65/142/69); they are now reverse-looked-up
     (27/30, 75/78, 35/38).

Outputs: t17-fix3-port/ + t17-fix3-port-run.log
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
VS = REPO / "verification" / "opening-script"
OUT = VS / "t17-fix3-port"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t17-fix3-port-run.log"
XDOTOOL = "/home/hatch/workspace/tools/xdotool/xdotool"
IMPORT = "/home/hatch/workspace/tools/imagemagick/bin/import"
T0 = time.time()
PASS = 0
FAIL = 0


def log(msg):
    line = f"[{time.time() - T0:7.1f}] {msg}"
    print(line, flush=True)
    with open(RUNLOG, "a") as f:
        f.write(line + "\n")


def check(name, ok, detail=""):
    global PASS, FAIL
    if ok:
        PASS += 1
        log(f"PASS {name} {detail}")
    else:
        FAIL += 1
        log(f"FAIL {name} {detail}")


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def key(k):
    sh(f"DISPLAY=:99 {XDOTOOL} search --onlyvisible --name "
       f"'FD2 \\(native port\\) - title' key {k}")
    sh(f"DISPLAY=:99 {XDOTOOL} search --onlyvisible --name "
       f"'FD2 \\(native port\\) - battle' key {k}")


def shot(path):
    sh(f"DISPLAY=:99 {IMPORT} -window root {path}")
    root = np.asarray(Image.open(path).convert("RGB"))
    nat = root[184:584, 192:832][::2, ::2]
    Image.fromarray(nat.astype("uint8")).save(path)
    return nat


def framediff(a, b):
    return int(np.any(a.astype(int) != b.astype(int), axis=2).sum())


def rectdiff(a, b, x0, y0, x1, y1):
    return framediff(a[y0:y1, x0:x1], b[y0:y1, x0:x1])


class Run:
    def __init__(self):
        self.dir = OUT
        self.logpath = self.dir / "port-run.log"
        self.logpath.write_text("")
        self.proc = None

    def text(self):
        return self.logpath.read_text(errors="replace")

    def waitfor(self, pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(pat, self.text()):
                return True
            time.sleep(0.5)
        return False

    def count(self, pat):
        return len(re.findall(pat, self.text()))

    def waitfor_new(self, pat, timeout=10):
        before = self.count(pat)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

    def send_and_wait(self, k, pat, timeout=10):
        before = self.count(pat)
        key(k)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

    def wait_walk_done(self, before, timeout=10):
        # Same race as waitfor_new, one step later: the walk-done line
        # can land before a post-keypress baseline is taken. A 1-step
        # walk is 100 ms; send_and_wait("space", walk start) only
        # returns after the walk-start line is seen, by which time the
        # walk is already done (fourth fix3 run: "no walk done 0"
        # although port-run.log line 169 has the walk-done line).
        # Caller captures `before = count(...)` BEFORE the Space.
        pat = r"battle walk done: p1 Return -> walk -> p2"
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

    def wait_for_cycler(self, target=5, timeout=5):
        # T17-fix (audit NC 7): the overview freezes the palette
        # cycler, so the overview test is only meaningful at a known
        # counter. The original's ov-open-00 is counter 5 (verified by
        # synthesis: terrain diff 0 at counter 5, 332 at 6, 538 at 7).
        # Poll the log tightly (20 ms) so the F1 key lands while the
        # counter is still 5 (one step is ~110 ms); landing on 6
        # still passes (<600), 7 is marginal.
        pat = r"palette cycler counter=(\d+)"
        t0 = time.time()
        while time.time() - t0 < timeout:
            ms = re.findall(pat, self.text())
            if ms and int(ms[-1]) == target:
                return True
            time.sleep(0.02)
        return False

    def last_step_cursor(self, keyname):
        """Cursor (x, y) from the latest battle step log for keyname."""
        ms = re.findall(rf"battle step \d+: key={keyname} state=\d+ "
                        rf"turn=\d+ cursor=\((\d+),(\d+)\)", self.text())
        return (int(ms[-1][0]), int(ms[-1][1])) if ms else None

    def last_step_cam(self, keyname):
        """Camera (x, y) from the latest battle step log for keyname."""
        ms = re.findall(rf"battle step \d+: key={keyname} state=\d+ "
                        rf"turn=\d+ cursor=\(\d+,\d+\) cam=\((\d+),(\d+)\)",
                        self.text())
        return (int(ms[-1][0]), int(ms[-1][1])) if ms else None

    def kill_stale_port(self):
        r = sh(f"DISPLAY=:99 {XDOTOOL} search --name 'FD2' "
               f"getwindowpid %@ 2>/dev/null")
        for pid in r.stdout.split():
            if pid.isdigit():
                sh(f"kill -9 {pid} 2>/dev/null")
        time.sleep(1)

    def start(self):
        self.kill_stale_port()
        env = dict(os.environ, DISPLAY=":99",
                   PATH="/home/hatch/workspace/tools/xdotool:"
                        "/home/hatch/workspace/tools/imagemagick/bin:"
                        "/home/hatch/workspace/tools/uv/python/"
                        "cpython-3.12-linux-x86_64-gnu/bin:" +
                        os.environ.get("PATH", ""))
        args = ["stdbuf", "-oL", "-eL", "./build/fd2x86",
                "--quit-after-ms", "900000"]
        self.proc = subprocess.Popen(
            args, stdout=open(self.logpath, "w"),
            stderr=subprocess.STDOUT,
            env={**env, "FD2X86_TYPE_MS": "5"}, cwd=str(REPO))
        assert self.waitfor(r"window 640x400 open", 15), "no window"
        time.sleep(1)
        key("Return")
        assert self.waitfor(r"opening walk complete", 20), "no walk"

    def advance_to(self, entry, sub, target, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(rf"dialogue entry {entry} sub {sub} block "
                         rf"{target}/", self.text()):
                return True
            key("Return")
            time.sleep(1.0)
        return False

    def finish_sub(self, next_pat, timeout=40):
        t0 = time.time()
        while time.time() - t0 < timeout:
            if re.search(next_pat, self.text()):
                return True
            key("Return")
            time.sleep(0.6)
        return False

    def block_total(self, entry, sub, timeout=30):
        t0 = time.time()
        while time.time() - t0 < timeout:
            m = re.search(rf"dialogue entry {entry} sub {sub}: (\d+) blocks",
                          self.text())
            if m:
                return int(m.group(1))
            time.sleep(0.5)
        return 0

    def advance_sub(self, entry, sub, next_pat):
        total = self.block_total(entry, sub)
        assert total, f"no block count e{entry} s{sub}"
        assert self.advance_to(entry, sub, total), \
            f"no e{entry} s{sub}b{total}"
        time.sleep(1.0)
        assert self.finish_sub(next_pat), \
            f"no next after e{entry} s{sub}"

    def drive_opening_chain(self):
        assert self.waitfor(r"dialogue entry 33 sub 0 block 1/6", 20)
        assert self.advance_to(33, 0, 6), "no s0b6"
        time.sleep(2)
        key("Return")
        assert self.waitfor(r"stairs walk complete", 20)
        assert self.waitfor(r"dialogue entry 33 sub 1 block 1/13", 20)
        self.advance_sub(33, 1, r"fade through black")
        time.sleep(1.0)
        assert self.waitfor(r"fade complete", 40), "no fade"
        for sub, nxt in [(2, 3), (3, 4), (4, 5)]:
            assert self.waitfor(
                rf"dialogue entry 33 sub {sub} block 1/", 20), \
                f"no wild s{sub}"
            self.advance_sub(
                33, sub, rf"dialogue entry 33 sub {nxt} block 1/")
        assert self.waitfor(r"dialogue entry 33 sub 5 block 1/", 20), \
            "no wild s5"
        self.advance_sub(33, 5, r"dialogue entry 32 sub 0 block 1/")
        for sub in [0, 1, 2]:
            assert self.waitfor(
                rf"dialogue entry 32 sub {sub} block 1/", 30), \
                f"no forestA s{sub}"
            self.advance_sub(
                32, sub, rf"dialogue entry 32 sub {sub + 1} block 1/")
        for sub in [3, 4, 5, 6, 7, 8]:
            assert self.waitfor(
                rf"dialogue entry 32 sub {sub} block 1/", 30), \
                f"no forest s{sub}"
            self.advance_sub(
                32, sub, rf"dialogue entry 32 sub {sub + 1} block 1/")
        assert self.waitfor(r"dialogue entry 32 sub 9 block 1/", 30), \
            "no forest s9"
        self.advance_sub(32, 9, r"dialogue entry 1 sub 0 block 1/")
        for sub in [0, 1]:
            self.advance_sub(
                1, sub, rf"dialogue entry 1 sub {sub + 1} block 1/")
        self.advance_sub(1, 2, r"opening battle loaded")


def main():
    r = Run()
    try:
        r.start()
        r.drive_opening_chain()
        log("battle loaded")
        time.sleep(2.5)  # HUD is delayed ~2 s after cut-in; keys sent before
        # the live loop starts accepting input are swallowed (fix2 sleeps
        # the same 2.5 s in its start()).

        # ---- 0. p2 static boxes, at (8,14) after a 1-step walk.
        # The reference D-after-confirm.png is p2 centred on (8,14)
        # (border x172..243, tile origin (196,28)), so walk there
        # first; a (7,14) case-A p2 compared against it compares box
        # art against terrain/sprite (first fix3 run: rect diffs
        # ~478px, whole-frame min 4036px -- driver bug, not a port
        # bug; cross-checked: port boxes at (7,14) rects vs the
        # reference boxes at (8,14) rects match at left 1px, right
        # 0px, bottom 1px, top art rows 0-13 0px).
        assert r.send_and_wait("space", r"status window \(unit 0\)", 10), \
            "no UnitTurn"
        key("Right")  # UnitTurn -> p1, cursor (8,14)
        time.sleep(0.6)
        cur = r.last_step_cursor("Right")
        assert cur == (8, 14), f"p1 cursor not (8,14): {cur}"
        done0 = r.count(r"battle walk done: p1 Return -> walk -> p2")
        assert r.send_and_wait("space", r"p1 Return -> walk start", 10), \
            "no walk start 0"
        assert r.wait_walk_done(done0, 10), "no walk done 0"
        time.sleep(1.0)  # let the spread settle
        orig_p2 = np.asarray(
            Image.open(VS / "t17-orig-controls" / "D-after-confirm.png")
            .convert("RGB"))
        # (8,14) tile origin (196,28): top (196,8), left (172,30),
        # right (220,30), bottom (196,52). The top box's bottom rows
        # (box rows 14-19, y22..27) are covered by the acting unit's
        # sprite (idle animation: the original's own two burst
        # frames differ by 88px, all in those rows), so the top box
        # is compared on its art rows only (y8..21).
        boxes = {"top-art": (196, 8, 220, 22),
                 "left": (172, 30, 196, 50),
                 "right": (220, 30, 244, 50),
                 "bottom": (196, 52, 220, 72)}
        whole = []
        rects = {name: [] for name in boxes}
        for i in range(12):
            f = shot(str(OUT / f"fix3-p2a-{i}.png"))
            whole.append(framediff(f, orig_p2))
            for name, (x0, y0, x1, y1) in boxes.items():
                rects[name].append(rectdiff(f, orig_p2, x0, y0, x1, y1))
            time.sleep(0.25)
        log(f"p2 (8,14) whole-frame diffs={whole} min={min(whole)}")
        for name in boxes:
            log(f"p2 (8,14) box {name} diffs={rects[name]} "
                f"min={min(rects[name])}")
        check("p2 (8,14) whole-frame blink-min < 250px", min(whole) < 250,
              f"min={min(whole)}")
        for name in boxes:
            check(f"p2 (8,14) box {name} blink-min == 0px",
                  min(rects[name]) == 0, f"min={min(rects[name])}")
        assert r.send_and_wait("Escape", r"p2 Escape -> unit turn", 10), \
            "no p2 Esc reopen"
        assert r.send_and_wait("Escape", r"p1 Escape -> map", 10), \
            "no UnitTurn Esc"

        # ---- 1. p1 top-row probe: Left x3, Up; read the step-log cursor.
        assert r.send_and_wait("space", r"status window \(unit 0\)", 10), \
            "no UnitTurn 2"
        for k in ("Left", "Left", "Left"):
            key(k)
            time.sleep(0.6)
        key("Up")
        time.sleep(0.8)
        cur = r.last_step_cursor("Up")
        cam = r.last_step_cam("Up")
        log(f"PROBE p1 top-row: cursor after Up from (4,14) = {cur}, "
            f"cam={cam}")
        # T19 (2026-12-10): the original DOES move (4,14)->(4,13) with
        # the camera scrolling (0,312)->(0,288) -- MEMDUMP ground truth
        # (t19_measure_orig_cursor.py s2) + REA step functions
        # (0x11b48: screenRow 1 < 2, cameraY != 0 -> cursor AND camera
        # both -1). The old "original stays at (4,14)" note was a
        # stale-camera misread: the ring's screen position is identical
        # for (4,14)@cam312 and (4,13)@cam288. See T19-INVESTIGATION.md.
        check("PROBE p1 top-row: cursor (4,13) + cam (0,288)",
              cur == (4, 13) and cam == (0, 288),
              f"got cursor={cur} cam={cam}")
        # NOTE: send_and_wait, NOT key()+waitfor_new: waitfor_new takes
        # its baseline AFTER the keypress, and the port logs the walk
        # start within milliseconds, so the baseline already contains
        # the line and the wait times out (first fix3 run reported
        # "no walk start" although the port log shows the walk did
        # start, step 10, path (6,14)(5,14)(4,14)(4,13)).
        # (walk-done baseline must be taken BEFORE the Space too:
        # wait_walk_done, see Run.wait_walk_done.)
        done1 = r.count(r"battle walk done: p1 Return -> walk -> p2")
        assert r.send_and_wait("space", r"p1 Return -> walk start", 10), \
            "no walk start"
        m = re.findall(r"p1 Return -> walk start \(case C, unit 0, "
                       r"(\d+) steps (.*)\)", r.text())
        log(f"PROBE walk path: steps={m[-1][0] if m else '?'} "
            f"path={m[-1][1] if m else '?'}")
        assert r.wait_walk_done(done1, 10), "no walk done"
        assert r.send_and_wait("Escape", r"p2 Escape -> unit turn", 10), \
            "no p2 Esc reopen 2"
        assert r.send_and_wait("Escape", r"p1 Escape -> map", 10), \
            "no UnitTurn Esc 2"

        # ---- 2. Leak fix, two turns (see docstring): T1 walk to
        # (5,16), standby, END; T2 p2 in place (the hero is
        # surrounded -- the south soldiers act from T1 now, so
        # the (5,18) walk is impossible), EQUIP pick, Esc out,
        # attack -> TargetSelect -> Escape must return to p2.
        assert r.send_and_wait("space", r"status window \(unit 0\)", 10), \
            "no UnitTurn 3"
        for k, want in (("Left", (6, 14)), ("Left", (5, 14)),
                        ("Down", (5, 15)), ("Down", (5, 16))):
            key(k)
            time.sleep(0.6)
            cur = r.last_step_cursor(k)
            assert cur == want, f"T1 p1 cursor not {want}: {cur}"
        done2a = r.count(r"battle walk done: p1 Return -> walk -> p2")
        assert r.send_and_wait("space", r"p1 Return -> walk start", 10), \
            "no walk start 2a"
        m = re.findall(r"p1 Return -> walk start \(case C, unit 0, "
                       r"\d+ steps (.*)\)", r.text())
        check("leak T1 walk path (5,16) DFS-first",
              m and m[-1] == "(6,14)(5,14)(5,15)(5,16)",
              f"got={m[-1] if m else ''}")
        assert r.wait_walk_done(done2a, 10), "no walk done 2a"
        # p2 at (5,16): Down -> standby, Space confirms.
        assert r.send_and_wait("Down", r"p2 dir Down", 10), "no p2 Down"
        assert r.send_and_wait("space", r"p2 standby -> map", 10), \
            "no standby"
        # MenuA on an empty tile: cursor is on the acted hero
        # (5,16); move Left to (4,16), Space opens MenuA.
        key("Left")
        time.sleep(0.6)
        cur = r.last_step_cursor("Left")
        assert cur == (4, 16), f"menu cursor not (4,16): {cur}"
        assert r.send_and_wait("space", r"menu A \(empty tile\)", 10), \
            "no MenuA"
        key("Down")
        time.sleep(0.6)
        assert r.send_and_wait("space", r"menu A Down -> END confirm", 10), \
            "no END confirm"
        # Confirm state: Space is a no-op there; Return confirms
        # YES (enterConfirm sets confirmYes_ = true).
        assert r.send_and_wait("Return", r"END YES -> enemy phase", 10), \
            "no END YES"
        # Enemy phase runs (banner + advanceEnemies; T1 nothing
        # moves), then turn 2 starts: camera (0,312), cursor
        # (7,14). Poll with a harmless map Escape: its step line
        # shows the new turn and the cursor after cycling.
        turn2 = False
        for _ in range(10):
            time.sleep(2.0)
            before = r.count(r"battle step \d+: key=Escape state=0 turn=2")
            key("Escape")
            time.sleep(0.6)
            if r.count(r"battle step \d+: key=Escape state=0 turn=2") \
                    > before:
                turn2 = True
                break
        assert turn2, "turn 2 never started"
        cur = r.last_step_cursor("Escape")
        log(f"T2 cursor after Escape cycle: {cur}")
        # Cycle until the cursor is on the hero at (5,16).
        for _ in range(3):
            if cur == (5, 16):
                break
            key("Escape")
            time.sleep(0.6)
            cur = r.last_step_cursor("Escape")
        assert cur == (5, 16), \
            f"T2 cursor never reached hero (5,16): {cur}"
        # T2: the hero is SURROUNDED at (5,16) -- the 3 south
        # soldiers closed in during the T1 enemy phase (task 18:
        # they act from T1 now) and stand on (4,16)/(5,17)/
        # (6,16), so he cannot walk anywhere. Open p2 IN PLACE
        # (case A) instead of walking to (5,18): the soldiers
        # are already adjacent, so the attack has targets.
        assert r.send_and_wait("space", r"status window \(unit 0\)", 10), \
            "no UnitTurn 4"
        assert r.send_and_wait("space", r"p1 Return -> p2", 10), \
            "no p2 in place (case A)"
        assert r.send_and_wait("Right", r"p2 dir Right", 10), "no p2 Right"
        assert r.send_and_wait("space", r"p2 item -> item menu", 10), \
            "no item menu"
        assert r.send_and_wait("Right", r"item menu dir Right", 10), \
            "no item Right"
        assert r.send_and_wait("space", r"item menu EQUIP -> picker", 10), \
            "no EQUIP picker"
        assert r.send_and_wait("space", r"item picker EQUIP equipped item 0",
                               10), "no EQUIP confirm"
        assert r.send_and_wait("Escape", r"item picker Escape -> item menu",
                               10), "no picker Esc"
        assert r.send_and_wait("Escape", r"item menu Escape -> p2", 10), \
            "no item menu Esc"
        assert r.send_and_wait("Up", r"p2 dir Up", 10), "no p2 Up"
        assert r.send_and_wait("space", r"p2 attack -> target select", 10), \
            "no attack target select"
        ok = r.send_and_wait("Escape", r"target select Escape -> p2", 10)
        check("leak: attack TargetSelect Escape -> p2 (not picker)", ok)
        assert r.send_and_wait("space", r"p2 attack -> target select", 10), \
            "no attack target select 2"
        ok = r.send_and_wait("space", r"combat: unit 0 -> unit", 10)
        check("leak: attack confirm resolves combat (no GIVE branch)", ok)

        # ---- 3. Overview colours: F1 then PgUp, blink-min rect diff.
        orig_ov = np.asarray(
            Image.open(VS / "t17-orig-overview" / "ov-open-00.png")
            .convert("RGB"))

        def ov_rect_diff(tag, nframes=4):
            diffs = []
            for i in range(nframes):
                f = shot(str(OUT / f"fix3-ov-{tag}-{i}.png"))
                diffs.append(rectdiff(f, orig_ov, 112, 52, 208, 148))
                time.sleep(0.25)
            return min(diffs), diffs

        # T17-fix: wait for cycler counter 5 before opening the
        # overview (the original's ov-open-00 is counter 5; the
        # overview freezes the counter, so the phase must be aligned
        # before the key lands). Same wait again before PgUp, since
        # the counter resumes while the map is shown.
        assert r.wait_for_cycler(5), "cycler never reached 5 (F1)"
        assert r.send_and_wait("F1", r"F1 -> overview", 10), "no F1 overview"
        dmin, ds = ov_rect_diff("f1")
        log(f"F1 overview rect diffs={ds} min={dmin}")
        check("F1 overview rect blink-min < 600px", dmin < 600, f"min={dmin}")
        assert r.send_and_wait("space", r"overview -> map", 10), \
            "no overview close"
        assert r.wait_for_cycler(5), "cycler never reached 5 (PgUp)"
        assert r.send_and_wait("Page_Up", r"PgUp -> overview", 10), \
            "no PgUp overview"
        dmin2, ds2 = ov_rect_diff("pgup")
        log(f"PgUp overview rect diffs={ds2} min={dmin2}")
        check("PgUp overview rect blink-min < 600px", dmin2 < 600,
              f"min={dmin2}")
        assert r.send_and_wait("space", r"overview -> map", 10), \
            "no overview close 2"

        log(f"RESULT pass={PASS} fail={FAIL}")
    finally:
        if r.proc is not None:
            r.proc.terminate()
            try:
                r.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                r.proc.kill()
    sys.exit(0 if FAIL == 0 else 1)


if __name__ == "__main__":
    main()
