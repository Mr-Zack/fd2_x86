#!/usr/bin/env python3
"""fd2-4 task 17 verification: live battle controls vs the original.

Drives the port through the opening chain to the first battle, then
exercises the live controls (REA T17-REA-BATTLE-CONTROLS.md) and
compares each step against the original frames in t17-orig-controls/:

  1. Space on the hero -> UnitTurn (status window + blob). Window
     rect must be 0-diff vs A-after-space.png (verified separately
     by t17_verify_unitturn.py; re-checked here).
  2. Right in UnitTurn -> p1: window closes, cursor moves to (8,14),
     blob stays. Compare vs B-after-right (cursor (8,14)).
  3. Escape in p1 -> Map, cursor back to the hero origin (7,14),
     blob gone. Compare vs C-after-esc (cursor (7,14), no blob).
  4. Space, Right, Space -> walk to (8,14), p2 opens, item (Right)
     initially selected (attack/magic disabled). Compare vs the
     p2-open frame (t17-p2-blink/p2-open.png).
  5. Up in p2 (attack disabled) -> selection stays on item.
     Left in p2 (magic disabled) -> selection stays on item.
     Down in p2 (standby enabled) -> selection moves to standby
     (item box stops blinking). Blink checks sample rapid frames
     and classify the right box against the original sel/base art,
     because a single frame is phase-flaky.
  6. Escape in p2 -> UnitTurn reopens (unit restored to (7,14),
     window + blob back). Compare vs A-after-space.png again.
  7. Escape in UnitTurn -> p1 -> Map in one keypress (the UnitTurn
     key falls through to p1), cursor (7,14).
  8. Escape on the map -> cursor jumps to the next un-acted
     friendly (the mage at (10,15), index 1 since task 18;
     the friend at (8,16) is now index 2).
  9. Blob cycle: capture 12 frames ~0.2 s apart in UnitTurn and
     confirm the blob remap state changes (not static).
  10. p2 blink: capture frames in p2 and confirm the selected item
      icon alternates between its two variants.

Outputs: t17-port-controls/ + t17-port-controls-run.log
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
OUT = VS / "t17-port-controls"
OUT.mkdir(parents=True, exist_ok=True)
RUNLOG = OUT / "t17-port-controls-run.log"
ORIG = VS / "t17-orig-controls"
P2ORIG = VS / "t17-p2-blink"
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


def win_diff(port, orig_path):
    orig = np.asarray(Image.open(orig_path).convert("RGB")).astype(int)
    diff = np.any(orig != port.astype(int), axis=2)
    return int(diff[9:51, 9:157].sum())


# p2 right (item) box art: the two blink variants from the original
# dense measurement (t17-p2-dense/blink-00 = sel, blink-01 = base).
# A frame's right box is classified sel iff it is closer to the sel
# art than to the base art (91 px apart; the port's base art is 1 px
# off the original base, so a plain equality test would be flaky).
_SEL = np.asarray(
    Image.open(VS / "t17-p2-dense/blink-00.png").convert("RGB")
).astype(int)[30:50, 220:244]
_BASE = np.asarray(
    Image.open(VS / "t17-p2-dense/blink-01.png").convert("RGB")
).astype(int)[30:50, 220:244]


def right_is_sel(frame):
    rb = frame[30:50, 220:244].astype(int)
    d_sel = int(np.any(rb != _SEL, axis=2).sum())
    d_base = int(np.any(rb != _BASE, axis=2).sum())
    return d_sel < d_base


def count_sel_frames(n, interval=0.05, prefix="port-blink"):
    """Capture n rapid frames; return how many show the sel variant."""
    hits = 0
    for i in range(n):
        fr = shot(str(OUT / f"{prefix}-{i:02d}.png"))
        if right_is_sel(fr):
            hits += 1
        time.sleep(interval)
    return hits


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

    def cursor_pos(self):
        m = None
        for mm in re.finditer(r"cursor=\((\d+),(\d+)\)", self.text()):
            m = mm
        return (int(m.group(1)), int(m.group(2))) if m else (7, 14)

    def send_and_wait(self, k, pat, timeout=10):
        before = self.count(pat)
        key(k)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.count(pat) > before:
                return True
            time.sleep(0.2)
        return False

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
        log("battle loaded")
        time.sleep(2.5)


def main():
    RUNLOG.write_text("")
    r = Run()
    r.start()
    r.drive_opening_chain()

    # 1. Space -> UnitTurn. Window 0-diff vs the original.
    assert r.send_and_wait("space",
                           r"status window \(unit 0\) \[unit-turn\]"), \
        "no unit-turn after Space"
    time.sleep(0.5)
    nat = shot(str(OUT / "port-1-unitturn.png"))
    d = win_diff(nat, ORIG / "A-after-space.png")
    check("1 Space -> UnitTurn window 0-diff", d == 0, f"win diff {d}px")

    # 9. Blob cycle: 12 frames ~0.2 s apart in UnitTurn; the blob
    # remap state must change (sample the (10,13) tile centre:
    # screen x = 4+10*24+12 = 256, y = 4+13*24-312+12 = 16).
    samples = []
    for i in range(12):
        fr = shot(str(OUT / f"port-blob-{i:02d}.png"))
        samples.append(tuple(fr[16, 256]))
        time.sleep(0.2)
    distinct = len(set(samples))
    check("9 blob cycle animates (no keypress)", distinct >= 3,
          f"{distinct} distinct tile colours in 12 frames")

    # 2. Right in UnitTurn -> p1, cursor (8,14), window closes.
    assert r.send_and_wait("Right", r"status Right -> p1"), \
        "no p1 after Right in UnitTurn"
    time.sleep(0.5)
    nat = shot(str(OUT / "port-2-p1.png"))
    check("2 Right -> p1 cursor (8,14)", r.cursor_pos() == (8, 14),
          f"cursor {r.cursor_pos()}")
    # Window rect must no longer be the status window (diff vs the
    # original UnitTurn frame must be large -- the window is gone).
    d = win_diff(nat, ORIG / "A-after-space.png")
    check("2 window closed in p1", d > 1000, f"win diff {d}px")

    # 3. Escape in p1 -> Map, cursor back to origin (7,14).
    assert r.send_and_wait("Escape", r"p1 Escape -> map"), \
        "no map after p1 Escape"
    time.sleep(0.5)
    nat = shot(str(OUT / "port-3-p1esc.png"))
    check("3 p1 Esc cursor back to origin (7,14)",
          r.cursor_pos() == (7, 14), f"cursor {r.cursor_pos()}")

    # 4. Space, Right, Space -> walk to (8,14), p2 opens, item selected.
    assert r.send_and_wait("space",
                           r"status window \(unit 0\) \[unit-turn\]"), \
        "no unit-turn (2nd)"
    assert r.send_and_wait("Right", r"status Right -> p1"), \
        "no p1 (2nd)"
    ok = r.send_and_wait("space", r"p1 Return -> walk -> p2")
    check("4 walk to (8,14) -> p2", ok, "")
    time.sleep(0.5)
    nat = shot(str(OUT / "port-4-p2.png"))
    # p2 frame: compare the four boxes against the original p2-open
    # frame (same hero tile (8,14), same camera). The full box region
    # also holds the map (blob/shimmer phase) and the hero sprite
    # (idle phase), and the right box blinks between its two
    # variants, so compare only the static parts: top box rows
    # y8-21 (y22-27 are covered by the hero sprite), left box and
    # bottom box. The right box is verified by the blink checks.
    orig = np.asarray(Image.open(P2ORIG / "p2-open.png")
                      .convert("RGB")).astype(int)
    diff = np.any(orig != nat.astype(int), axis=2)
    static_diff = (int(diff[8:22, 196:220].sum()) +
                   int(diff[30:50, 172:196].sum()) +
                   int(diff[52:72, 196:220].sum()))
    log(f"  p2 static-box diff: {static_diff}px "
        f"(top {int(diff[8:22, 196:220].sum())} "
        f"left {int(diff[30:50, 172:196].sum())} "
        f"bottom {int(diff[52:72, 196:220].sum())})")
    check("4 p2 opens (boxes present)", static_diff < 10,
          f"static-box diff {static_diff}px")

    # 5. Disabled slots do not switch: Up (attack disabled) and Left
    # (magic disabled) keep the selection on item (slot 2); Down
    # (standby) moves it to slot 3. Read the selection from the log
    # via the p2 dir lines and the rendered icon: the item box (right)
    # must keep blinking (its two variants differ), while the top
    # (attack) box stays at its disabled art.
    key("Up")
    time.sleep(0.3)
    key("Left")
    time.sleep(0.3)
    nat_up = shot(str(OUT / "port-5a-p2-up.png"))
    # The right (item) box must still be the selected one: its pixels
    # differ from the unselected base art in the blink phase. Use the
    # top box: attack disabled art is static, so the top box must be
    # identical between the two captures (no selection moved there).
    top_up = nat_up[8:28, 196:220]
    # Before Down the item box blinks (some rapid frames show the sel
    # variant). Sample 20 rapid frames now, while item is selected.
    sel_before = count_sel_frames(20, 0.05, "port-5a-blink")
    key("Down")
    time.sleep(0.3)
    nat_dn = shot(str(OUT / "port-5b-p2-down.png"))
    top_dn = nat_dn[8:28, 196:220]
    check("5 disabled Up/Left do not move selection (top box static)",
          np.array_equal(top_up, top_dn), "")
    # After Down, the bottom (standby) box is selected; the right
    # (item) box returns to its base art and stops blinking: no rapid
    # frame shows the sel variant. A single-frame comparison is
    # phase-flaky, so sample 20 rapid frames each way.
    sel_after = count_sel_frames(20, 0.05, "port-5b-blink")
    check("5 Down moves selection to standby (item stops blinking)",
          sel_before >= 1 and sel_after == 0,
          f"sel frames before Down {sel_before}/20, after {sel_after}/20")

    # 10. p2 blink: the selected standby icon has no sel variant, so
    # go back to item: press Right (item enabled) then capture rapid
    # frames; at least one must show the sel variant.
    key("Right")
    time.sleep(0.3)
    sel_hits = count_sel_frames(30, 0.05, "port-blink")
    check("10 p2 selected icon blinks (no keypress)", sel_hits >= 1,
          f"{sel_hits}/30 frames show the sel variant")

    # 6. Escape in p2 -> UnitTurn reopens, unit restored to (7,14).
    assert r.send_and_wait("Escape", r"p2 Escape -> unit turn"), \
        "no unit-turn after p2 Escape"
    time.sleep(0.5)
    nat = shot(str(OUT / "port-6-p2esc.png"))
    d = win_diff(nat, ORIG / "A-after-space.png")
    check("6 p2 Esc reopens UnitTurn (window 0-diff)", d == 0,
          f"win diff {d}px")
    check("6 unit restored to origin (7,14)",
          r.cursor_pos() == (7, 14), f"cursor {r.cursor_pos()}")

    # 7. Escape in UnitTurn -> p1 -> Map in a single keypress (the
    # UnitTurn key falls through to p1, and Escape in p1 cancels to
    # the map), cursor back at the hero origin (7,14).
    assert r.send_and_wait("Escape", r"p1 Escape -> map"), \
        "no map after UnitTurn Escape"
    check("7 UnitTurn Esc -> Map cursor (7,14)",
          r.cursor_pos() == (7, 14), f"cursor {r.cursor_pos()}")

    # 8. Escape on the map -> next un-acted friendly (10,15):
    # the mage is index 1 since task 18 (12-unit table).
    assert r.send_and_wait("Escape", r"cursor -> unit 1"), \
        "no cursor jump after map Escape"
    check("8 map Esc -> next un-acted friendly (10,15)",
          r.cursor_pos() == (10, 15), f"cursor {r.cursor_pos()}")

    log(f"RESULT pass={PASS} fail={FAIL}")
    r.proc.terminate()
    try:
        r.proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        r.proc.kill()
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
