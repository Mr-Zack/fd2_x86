#!/usr/bin/env python3
"""T3 comparison: port full opening dialogue chain vs the original.

Drives the port live on Xvfb :99 (title -> START -> hall walk -> the
whole dialogue chain e33 -> e32 -> e1 s0-s2 -> battle trigger) with a
fast typewriter (FD2X86_TYPE_MS=5), captures every dialogue page as a
320x200 native frame, and compares each against the matching T1
original frame (verification/opening-script/native/ for run1,
run2/native/ for run2, per timeline.json).

Per page it reports:
  full    full-frame exact match
  portrait  the portrait region (top box (232,5)-(311,84), bottom
            box (8,115)-(87,194)) -- the key T3 check
  text    the dialogue-box text rows
  frame   the dialogue-box border rows/columns
  bg      the visible scene (outside the box); for the hall/stairs
          (map 32) the hero/guard sprite boxes are excluded, like T2;
          for the image backgrounds the baked-in sprites are part of
          the background, so they are compared as-is
Also verifies, per block, that the portrait the port shows is the one
the measured (entry, header, speaker) table says it should be, by
template-matching the port's portrait region against the 7 DATO
portraits decoded from DATO.DAT.

Exits 0 only if every page's portrait is the expected one, text >=
0.90, frame >= 0.80 and bg >= 0.80. The full-frame figure is reported
but not gated (palette shimmer caps it).

Run from the repo root: python3 verification/opening-script/t3_compare.py
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path("/home/hatch/workspace/fd2_x86")
DATA = REPO / "data"
OPENING = REPO / "verification" / "opening-script"
TIMELINE = json.load(open(OPENING / "timeline.json"))
NATIVE = OPENING / "native"            # run1 originals
RUN2 = OPENING / "run2" / "native"     # run2 originals
OUT = OPENING / "t3-compare"
sys.path.insert(0, str(OPENING))

# --- palette: FDOTHER entry 0, 6-bit VGA -> 8-bit (map_portraits.py) --
import struct
_raw = (DATA / "FDOTHER.DAT").read_bytes()
_first = struct.unpack_from("<I", _raw, 6)[0]
_n = (_first - 6) // 4
_offs = list(struct.unpack_from("<%dI" % _n, _raw, 6))
PAL = np.frombuffer(_raw[_offs[0]:_offs[0] + 768], dtype=np.uint8)
PAL = PAL.reshape(256, 3).astype(np.float32) * 255 / 63
PAL = np.round(PAL).astype(np.uint8)

# --- DATO chunk-0 decode (FUN_0004ec66 RLE, map_portraits.py) --------
_d = (DATA / "DATO.DAT").read_bytes()
_doffs = list(struct.unpack_from("<137I", _d, 6))


def decode_chunk(payload):
    w, h = struct.unpack_from("<HH", payload, 0)
    src = 4
    ah = 0
    al = 0
    out = bytearray(w * h)
    for i in range(w * h):
        if ah != 0:
            ah = (ah - 1) & 0xFF
        else:
            al = payload[src]
            src += 1
            if al > 0xC0:
                ah = (al - 0xC1) & 0xFF
                al = payload[src]
                src += 1
            else:
                ah = 0
        out[i] = al
    return w, h, bytes(out), src


def decode_dato_entry(ei, chunk=0):
    s = _doffs[ei]
    hdr = struct.unpack_from("<4I", _d, s)
    bounds = [0] + list(hdr[1:4]) + [_doffs[ei + 1] - s]
    cs, ce = s + bounds[chunk], s + bounds[chunk + 1]
    raw_e = _d[cs + 16:ce] if chunk == 0 else _d[cs:ce]
    w, h, px, used = decode_chunk(raw_e)
    assert (w, h) == (80, 80) and used == len(raw_e), (ei, w, h, used,
                                                       len(raw_e))
    return np.frombuffer(px, dtype=np.uint8).reshape(80, 80)

# Expected (entry, header, speaker) -> DATO portrait entry, per the
# measured speaker-portrait-map.json. Used to check the portrait the
# port shows on each page is the right one.
PORTRAIT_TABLE = {
    (33, 0xFFEE, 0): 0, (33, 0xFFED, 0): 48, (33, 0xFFED, 1): 66,
    (33, 0xFFED, 3): 0, (33, 0xFFED, 4): 4, (33, 0xFFEC, 3): 0,
    (32, 0xFFEC, 0): 0, (32, 0xFFEC, 1): 4, (32, 0xFFED, 1): 4,
    (32, 0xFFED, 3): 30, (32, 0xFFED, 4): 9,
    (1, 0xFFEE, 0): 0, (1, 0xFFEE, 4): 4, (1, 0xFFEE, 9): 9,
    (1, 0xFFEF, 4): 4, (1, 0xFFEF, 9): 9, (1, 0xFFEF, 30): 30,
    (1, 0xFFED, 9): 96, (1, 0xFFED, 10): 96, (1, 0xFFED, 11): 96,
}
# (entry, sub, block) -> (header, speaker), from fdtext-dump.json
# (entries is a list indexed by entry number; each sub has blocks).
BLOCK_HEADER = {}
FDUMP = json.load(open(OPENING / "fdtext-dump.json"))
for _e in (33, 32, 1):
    for _si, _sub in enumerate(FDUMP["entries"][_e]["subs"]):
        if _e == 1 and _si > 2:
            continue
        for _b, _blk in enumerate(_sub["blocks"]):
            BLOCK_HEADER[(_e, _si, _b)] = (_blk["header"],
                                           _blk["speaker"])

# Pages per block, in story order (timeline order, offset ascending).
PAGES_BY_BLOCK = {}
for p in TIMELINE:
    PAGES_BY_BLOCK.setdefault(tuple(p["block"]), []).append(p)
for k in PAGES_BY_BLOCK:
    PAGES_BY_BLOCK[k].sort(key=lambda p: p.get("offset", 0))

# Thresholds (see module docstring).
MIN_TEXT = 0.90
MIN_FRAME = 0.80
MIN_BG = 0.80


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True,
                          text=True, **kw)


def win_geom(name_pat):
    r = sh(f"DISPLAY=:99 xdotool search --onlyvisible --name '{name_pat}'")
    wid = r.stdout.split()
    if not wid:
        return None
    r = sh(f"DISPLAY=:99 xdotool getwindowgeometry {wid[0]}")
    m = re.search(r"Position: (\d+),(\d+)", r.stdout)
    g = re.search(r"Geometry: (\d+)x(\d+)", r.stdout)
    if not m or not g:
        return None
    return (int(m.group(1)), int(m.group(2)),
            int(g.group(1)), int(g.group(2)))


def win_id(name_pat):
    """First visible window id matching name_pat, or None.
    name_pat is a regex; use a raw string with single-backslash
    escaped parens, e.g. r"FD2 \\(native port\\) - title". (T3 audit
    R2: the key_return helper used a double-backslash regex, which
    xdotool could not match, so no key ever landed at START.)"""
    r = sh(f"DISPLAY=:99 xdotool search --onlyvisible --name '{name_pat}'")
    wid = r.stdout.split()
    return wid[0] if wid else None


def key_return(wid):
    """Send Return directly to the window id (no name search)."""
    assert wid, "no window id for key_return"
    sh(f"DISPLAY=:99 xdotool key --window {wid} Return")


def grab_native(path, geom):
    x, y, w, h = geom
    raw = OUT / "raw-root.png"
    sh(f"DISPLAY=:99 import -window root {raw}")
    root = np.asarray(Image.open(raw).convert("RGB"))
    game = root[y:y + h, x:x + w]
    assert game.shape[0] == 400 and game.shape[1] == 640, game.shape
    Image.fromarray(game[::2, ::2]).save(path)
    return path


BLOCK_RE = re.compile(
    r"dialogue entry (\d+) sub (\d+) block (\d+)/(\d+) "
    r"\(header=0x([0-9a-f]+) speaker=(\d+)")
TRANSITION_RES = ("stairs walk: hard cut", "fade through black",
                  "night walk (dark forest hold")


def parse_log(text):
    """Latest block (entry, sub, block0, header, speaker), where block0
    is 0-based (the port's log prints the block 1-based, the timeline
    is 0-based), and whether a transition line appears AFTER that
    block line (meaning the sub ended and a walk/fade is in progress)
    and whether the chain is done. Returns
    (block, transition_after, done)."""
    block = None
    block_end = -1
    for m in BLOCK_RE.finditer(text):
        block = (int(m.group(1)), int(m.group(2)),
                 int(m.group(3)) - 1,  # log is 1-based; timeline 0-based
                 int(m.group(5), 16), int(m.group(6)))
        block_end = m.end()
    transition_after = False
    if block is not None:
        tail = text[block_end:]
        transition_after = any(s in tail for s in TRANSITION_RES)
    done = "opening dialogue complete" in text
    return block, transition_after, done


def drive():
    """Drive the port through the whole chain, capturing every page.
    Returns the list of captured pages:
    [{entry, sub, block, page_in_block, path}]."""
    OUT.mkdir(parents=True, exist_ok=True)
    # A stale port window from an earlier run would swallow the
    # xdotool keys (search finds the first match) and break the
    # drive. Close any pre-existing FD2 window first.
    stale = sh("DISPLAY=:99 xdotool search --name 'FD2'")
    for wid in stale.stdout.split():
        sh(f"DISPLAY=:99 xdotool windowclose {wid}")
        print("closed stale FD2 window", wid)
    time.sleep(0.5)
    log_path = OUT / "t3-port-run.log"
    logf = open(log_path, "w")
    env = dict(os.environ, DISPLAY=":99", FD2X86_TYPE_MS="5")
    proc = subprocess.Popen(
        ["stdbuf", "-oL", "-eL", str(REPO / "build" / "fd2x86"),
         "--quit-after-ms", "900000"],
        stdout=logf, stderr=subprocess.STDOUT, env=env, cwd=str(REPO))
    captured = []
    try:
        # Title window.
        geom = None
        for _ in range(15):
            geom = win_geom(r"FD2 \(native port\) - title")
            if geom:
                break
            time.sleep(1)
        assert geom, "title window did not appear"
        print("title window geometry:", geom)
        # Capture the window id once: the whole chain runs in this
        # one window, and keys go straight to it (audit R2).
        wid = win_id(r"FD2 \(native port\) - title")
        assert wid, "title window id not found"
        print("title window id:", wid)
        t0 = time.time()
        while time.time() - t0 < 15:
            if "window 640x400 open" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("title window never opened (log)")
        # The audio init (ALSA, fails here) runs after the window
        # opens and before the title loop polls keys; a Return sent
        # in that gap is lost. Wait for the audio init to finish
        # ("audio init failed" on this VM) before pressing Return.
        # If audio ever succeeds, the line never appears, so fall
        # through after a bounded wait.
        t0 = time.time()
        while time.time() - t0 < 10:
            if "audio init failed" in log_path.read_text():
                break
            time.sleep(0.5)
        time.sleep(1)
        key_return(wid)
        t0 = time.time()
        while time.time() - t0 < 10:
            if "menu action: START" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("START confirm never registered")
        print("START confirmed")
        # Hall walk (~7 s) + idle to the dialogue (~9 s).
        t0 = time.time()
        while time.time() - t0 < 25:
            if "dialogue entry 33 sub 0" in log_path.read_text():
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("hall dialogue never started")
        print("hall dialogue started")
        # Capture loop. current = (entry, sub, block0) of the block
        # being captured (0-based, matching the timeline);
        # page_in_block counts the pages of that block captured so
        # far. A transition line after the latest block line means
        # the sub ended and a walk/fade is in progress: wait for the
        # next sub's first block instead of capturing.
        current = None
        page_in_block = 0
        deadline = time.time() + 900
        while time.time() < deadline:
            log = log_path.read_text()
            block, trans_after, done = parse_log(log)
            if done:
                print("chain complete (battle trigger)")
                break
            if block is None or trans_after:
                # No block yet (walk) or a transition is in progress.
                time.sleep(1)
                continue
            if current is None or block[:3] != current:
                # A new block started. Wait for it to finish typing
                # (fast typewriter: 5 ms/glyph, 0.9 s is plenty),
                # then capture its first page.
                current = block[:3]
                page_in_block = 0
                time.sleep(0.9)
            else:
                # Same block: the previous Return resumed a pause
                # (0xFFFD); wait for the resumed typing to finish.
                time.sleep(0.9)
            geom = win_geom(r"FD2 \(native port\) - title")
            assert geom, "title window vanished"
            idx = len(captured)
            p = OUT / ("port-%03d.png" % idx)
            grab_native(p, geom)
            captured.append({
                "entry": current[0], "sub": current[1],
                "block": current[2], "page_in_block": page_in_block,
                "path": str(p)})
            page_in_block += 1
            print("captured page %d: entry %d sub %d block %d "
                  "page %d (header=0x%04x speaker=%d)" % (
                      idx, current[0], current[1], current[2],
                      page_in_block - 1, block[3], block[4]))
            key_return(wid)
            # Let the Return land and the port advance/resume/start
            # the transition; the next loop iteration re-reads the
            # log and decides.
            time.sleep(0.4)
        else:
            raise RuntimeError("capture loop timed out (900 s)")
    finally:
        try:
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
        logf.close()
    print("program exit code:", proc.returncode)
    print("captured %d pages" % len(captured))
    return captured


def load_dato_portraits():
    """Decode the 7 opening portraits (chunk 0) to RGB via the
    FDOTHER entry-0 palette, and the flipped versions for the
    bottom box. Returns {dato: (rgb, flipped_rgb)} as int16 arrays."""
    out = {}
    for dato in (0, 4, 9, 30, 48, 66, 96):
        idx = decode_dato_entry(dato, 0)  # 80x80 palette indices
        rgb = PAL[idx].astype(np.int16)
        out[dato] = (rgb, rgb[:, ::-1].copy())
    return out


def compare(captured):
    """Compare every captured page against its original. Returns the
    number of failures."""
    portraits = load_dato_portraits()
    fails = 0
    rows = []
    for cap in captured:
        key = (cap["entry"], cap["sub"], cap["block"])
        pages = PAGES_BY_BLOCK.get(key, [])
        if cap["page_in_block"] >= len(pages):
            print("NO ORIGINAL for %s page %d (block has %d pages)" % (
                key, cap["page_in_block"], len(pages)))
            fails += 1
            continue
        orig_page = pages[cap["page_in_block"]]
        orig_dir = NATIVE if orig_page["run"] == "run1" else RUN2
        orig_path = orig_dir / ("step-%03d-native.png" % orig_page["step"])
        port = np.asarray(Image.open(cap["path"]).convert("RGB")
                          ).astype(np.int16)
        orig = np.asarray(Image.open(orig_path).convert("RGB")
                          ).astype(np.int16)
        full = float((np.all(port == orig, axis=2)).mean())
        side = orig_page["box"]  # "top" or "bottom"
        if side == "top":
            prow, pcol = slice(5, 85), slice(232, 312)
            trows, tcols = slice(9, 63), slice(15, 224)
            frows = [slice(2, 5), slice(85, 88)]
            vrows = slice(88, 200)
        else:
            prow, pcol = slice(115, 195), slice(8, 88)
            trows, tcols = slice(119, 173), slice(95, 304)
            frows = [slice(112, 115), slice(195, 199)]
            vrows = slice(0, 112)
        portrait = float((np.all(port[prow, pcol] == orig[prow, pcol],
                                 axis=2)).mean())
        text = float((np.all(port[trows, tcols] == orig[trows, tcols],
                             axis=2)).mean())
        # Box frame: the border rows (top+bottom) and the side
        # columns, over the box x range.
        frame_px = []
        for fr in frows:
            frame_px.append((port[fr, 4:316] == orig[fr, 4:316]).all(axis=2))
        frame_px.append((port[:, 4:8] == orig[:, 4:8]).all(axis=2))
        frame_px.append((port[:, 312:316] == orig[:, 312:316]).all(axis=2))
        frame = float(np.concatenate([f.ravel() for f in frame_px]).mean())
        # Visible background: the half opposite the box. For the
        # hall/stairs (entry 33 s0/s1) exclude the hero/guard
        # sprite boxes (T2 method); for the image backgrounds the
        # sprites are baked in, so compare as-is.
        bg_port = port[vrows, :, :]
        bg_orig = orig[vrows, :, :]
        if cap["entry"] == 33 and cap["sub"] in (0, 1):
            # Map 32 background: compare against the static render
            # at the page's camera (the original shimmers, so the
            # port-vs-original figure is the honest one; report
            # both). Here we use port-vs-original with the sprite
            # boxes masked out.
            mask = np.ones(bg_port.shape[:2], dtype=bool)
            # Sprite boxes in screen coords for this page: the hero
            # (24x24) and the 4 guards, from the T2 camera table.
            # Rather than recomputing them, mask the union of the
            # known sprite screen positions per scene.
            if cap["sub"] == 0:
                cam_y = [476, 92, 356, 92, 92, 356][cap["block"]]
            else:
                cam_y = 92
            # Hero at map (192,498) [s0] / (192,186) [s1].
            hero_map_y = 498 if cap["sub"] == 0 else 186
            hero_sy = hero_map_y - cam_y
            for (sx, sy) in [(124, hero_sy),
                             (52, 498 - cam_y), (220, 498 - cam_y),
                             (52, 378 - cam_y), (220, 378 - cam_y)]:
                y0 = max(0, sy - vrows.start)
                y1 = min(mask.shape[0], sy + 24 - vrows.start)
                x0 = max(0, sx)
                x1 = min(mask.shape[1], sx + 24)
                if y1 > y0 and x1 > x0:
                    mask[y0:y1, x0:x1] = False
            bg = float(((np.all(bg_port == bg_orig, axis=2)) & mask
                        ).sum() / max(1, mask.sum()))
        else:
            bg = float((np.all(bg_port == bg_orig, axis=2)).mean())
        # Portrait identity: which of the 7 DATO portraits best
        # matches the port's portrait region (forward for a top
        # box, flipped for a bottom box)?
        header, speaker = BLOCK_HEADER.get(key, (None, None))
        expect = PORTRAIT_TABLE.get((key[0], header, speaker))
        region = port[prow, pcol]
        best, best_frac = None, -1.0
        for dato, (rgb, flipped) in portraits.items():
            cand = rgb if side == "top" else flipped
            frac = float((np.all(region == cand, axis=2)).mean())
            if frac > best_frac:
                best, best_frac = dato, frac
        ok_portrait = (best == expect)
        ok = ok_portrait and text >= MIN_TEXT and frame >= MIN_FRAME \
            and bg >= MIN_BG
        if not ok:
            fails += 1
        rows.append((cap, orig_page, full, portrait, text, frame, bg,
                     best, expect, ok_portrait))
        print("e%d s%d b%d p%d (%s step-%03d): full=%.3f portrait=%.3f "
              "text=%.3f frame=%.3f bg=%.3f portrait=%s (expect %s) %s"
              % (key[0], key[1], key[2], cap["page_in_block"], side,
                 orig_page["step"], full, portrait, text, frame, bg,
                 best, expect, "OK" if ok else "FAIL"))
    # Summary.
    print("--- summary ---")
    print("pages compared: %d, failures: %d" % (len(rows), fails))
    if rows:
        for name, i in (("full", 2), ("portrait", 3), ("text", 4),
                        ("frame", 5), ("bg", 6)):
            vals = [r[i] for r in rows]
            print("%s: min=%.3f mean=%.3f" % (name, min(vals),
                                              sum(vals) / len(vals)))
    return fails


def main():
    captured = drive()
    print("expected pages (timeline): %d" % len(TIMELINE))
    print("captured pages: %d" % len(captured))
    if len(captured) != len(TIMELINE):
        print("PAGE COUNT MISMATCH: captured %d, timeline has %d"
              % (len(captured), len(TIMELINE)))
    fails = compare(captured)
    print("T3-COMPARE: %s (%d failures)"
          % ("PASS" if fails == 0 and len(captured) == len(TIMELINE)
             else "FAIL", fails))
    return 0 if (fails == 0 and len(captured) == len(TIMELINE)) else 1


if __name__ == "__main__":
    sys.exit(main())
