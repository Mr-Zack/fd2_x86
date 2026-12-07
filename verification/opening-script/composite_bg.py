#!/usr/bin/env python3
"""T3: composite the 6 non-hall dialogue-scene backgrounds from the
original's screenshots, as palette-index images for the port.

Backgrounds (SCRIPT.md + T1 clustering):
  wild    : e33 s2-s5 (one field background). Primary source: the clean
            no-box key shot 08-field-no-box.png (s2->s3 gap frame);
            verified against the s2-s5 dialogue pages' visible regions.
  forestA : e32 s0-s1 (forest cluster A).
  forestB : e32 s4-s9 (forest cluster B).
  e1s0    : e1 s0 (rest point).
  e1s1    : e1 s1 (bandits A). Only top-box pages exist, so rows 4-87
            (always hidden behind the top box during s1) are filled
            from the e1s2 background as a stand-in; rows 0-3 and
            88-199 come from s1's own pages.
  e1s2    : e1 s2 (bandits B).

Method: each dialogue page shows the background except where the
dialogue box covers it (top box y4-87, bottom box y100-187). So
rows 0-99 come from a bottom-box page and rows 100-199 from a
top-box page of the same background. Every frame is converted
RGB -> palette index (nearest FDOTHER entry 0 colour, x255/63);
per pixel the MODE across the background's frames is taken, which
removes palette-cycling variation (a cycled entry maps to different
indices per frame; the mode picks the most frequent one). The
overlap rows 88-99 (visible in both box types) are used to check
that the two source frames agree.

Sprites (hero/friend/child/bandits) are baked into the backgrounds
at the phase of the source frames; they do not idle-animate in the
port (residual, documented in the T3 log). The hall/stairs
background is NOT composited here -- it is rendered from FDFIELD
map 32 (T2).

Outputs:
  verification/opening-script/backgrounds/<name>.npy  (200x320 uint8)
  src/dialogue_bg.inc  (C++ static arrays, 6 x 64000 bytes)
"""
import json
import struct
import collections
import numpy as np
from PIL import Image
from pathlib import Path

REPO = Path("/home/hatch/workspace/fd2_x86")
DATA = REPO / "data"
OPEN = REPO / "verification" / "opening-script"
OUT = OPEN / "backgrounds"
OUT.mkdir(exist_ok=True)

# --- palette: FDOTHER entry 0, 6-bit VGA -> 8-bit ---
raw = (DATA / "FDOTHER.DAT").read_bytes()
first = struct.unpack_from("<I", raw, 6)[0]
n = (first - 6) // 4
offs = list(struct.unpack_from("<%dI" % n, raw, 6))
pal = np.frombuffer(raw[offs[0]:offs[0] + 768], dtype=np.uint8)
pal = pal.reshape(256, 3).astype(np.float32) * 255 / 63
pal = np.round(pal).astype(np.int16)  # 256x3


def rgb_to_index(img):
    """img: HxWx3 uint8/int. Returns HxW uint8 palette indices (nearest)."""
    h, w, _ = img.shape
    flat = img.reshape(-1, 3).astype(np.int16)
    # chunked nearest-neighbour over 256 palette entries
    out = np.empty(flat.shape[0], dtype=np.uint8)
    CH = 8192
    for s in range(0, flat.shape[0], CH):
        c = flat[s:s + CH]
        d = np.abs(c[:, None, :] - pal[None, :, :]).sum(axis=2)
        out[s:s + CH] = np.argmin(d, axis=1).astype(np.uint8)
    return out.reshape(h, w)


def load_frame(run, step):
    d = "run2" if run == "run2" else ""
    p = OPEN / d / "native" / ("step-%03d-native.png" % step) if d \
        else OPEN / "native" / ("step-%03d-native.png" % step)
    return np.asarray(Image.open(p).convert("RGB")).astype(np.int16)


tl = json.load(open(OPEN / "timeline.json"))

# (entry, sub) -> background name
BG_OF = {}
for e, subs, name in [(33, [2, 3, 4, 5], "wild"),
                      (32, [0, 1, 2], "forestA"),
                      (32, [3], "forestC"),
                      (32, [4, 5, 6, 7, 8, 9], "forestB"),
                      (1, [0], "e1s0"),
                      (1, [1], "e1s1"),
                      (1, [2], "e1s2")]:
    for s in subs:
        BG_OF[(e, s)] = name

pages_by_bg = collections.defaultdict(list)
for p in tl:
    e, s, b = p["block"]
    if (e, s) in BG_OF:
        pages_by_bg[BG_OF[(e, s)]].append(p)

# --- verify the clean wild key shot against the s2-s5 pages ---
wild_key = np.asarray(Image.open(
    OPEN / "key-shots" / "08-field-no-box.png").convert("RGB")).astype(np.int16)
wild_key_idx = rgb_to_index(wild_key)
print("wild key shot shape:", wild_key.shape)
for p in pages_by_bg["wild"][:6]:
    fr = load_frame(p["run"], p["step"])
    idx = rgb_to_index(fr)
    if p["box"] == "bottom":
        vis = np.s_[:100, :]      # rows 0-99 visible
    else:
        vis = np.s_[88:, :]       # rows 88-199 visible
    agree = (idx[vis] == wild_key_idx[vis]).mean()
    print(f"  wild page e{p['block'][0]}s{p['block'][1]}b{p['block'][2]} "
          f"({p['box']}, {p['run']} step {p['step']}): "
          f"visible-region agreement with key shot = {agree:.3f}")

results = {}

# --- composite each background from its pages (mode across frames) ---
for name in ["wild", "forestA", "forestC", "forestB", "e1s0", "e1s1",
             "e1s2"]:
    pages = pages_by_bg[name]
    bottom = [p for p in pages if p["box"] == "bottom"]
    top = [p for p in pages if p["box"] == "top"]
    print(f"\n{name}: {len(pages)} pages "
          f"({len(bottom)} bottom, {len(top)} top)")
    # Convert every page to indices; stack per row-band.
    # Top band (rows 0-99) from bottom-box pages; bottom band (rows
    # 100-199) from top-box pages. Overlap rows 88-99 from both.
    def mode_stack(frames_idx):
        """Per-pixel mode across frames. frames_idx: list of HxW uint8."""
        st = np.stack(frames_idx)  # F x H x W
        F, H, W = st.shape
        s = np.sort(st, axis=0)
        best_val = s[0].copy()
        best_len = np.ones((H, W), dtype=np.int32)
        cur_val = s[0].copy()
        cur_len = np.ones((H, W), dtype=np.int32)
        for k in range(1, F):
            same = (s[k] == cur_val)
            cur_len = np.where(same, cur_len + 1, 1)
            cur_val = s[k]
            better = cur_len > best_len
            best_len = np.where(better, cur_len, best_len)
            best_val = np.where(better, cur_val, best_val)
        return best_val.astype(np.uint8)

    top_band = None
    bot_band = None
    if bottom:
        idxs = [rgb_to_index(load_frame(p["run"], p["step"]))[:100]
                for p in bottom]
        top_band = mode_stack(idxs)
    if top:
        idxs = [rgb_to_index(load_frame(p["run"], p["step"]))[100:]
                for p in top]
        bot_band = mode_stack(idxs)
    if name == "wild":
        # Prefer the clean key shot (no box at all); it already covers
        # the whole frame including sprites.
        bg = wild_key_idx.copy()
        results[name] = bg
        np.save(OUT / (name + ".npy"), bg)
        print(f"  using clean key shot 08-field-no-box.png as the "
              f"whole background")
        continue
    if top_band is None or bot_band is None:
        print(f"  !! missing a band (top={top_band is not None}, "
              f"bottom={bot_band is not None}); partial composite")
        if name == "e1s1":
            # Only top-box pages: rows 88-199 from them; rows 0-87
            # are never visible during s1 (top box covers y4-87).
            # Fill rows 0-87 from e1s2 (stand-in, documented).
            bot = bot_band  # rows 100-199
            top_rows = np.zeros((100, 320), dtype=np.uint8)
            # rows 88-99 visible in top-box pages: take from the top
            # pages directly.
            idxs = [rgb_to_index(load_frame(p["run"], p["step"]))
                    for p in top]
            top_rows[88:100] = mode_stack([a[88:100] for a in idxs])
            bg = np.vstack([top_rows, bot])
            results[name] = bg
            np.save(OUT / (name + ".npy"), bg)
            print(f"  e1s1: rows 88-199 from its own top-box pages; "
                  f"rows 0-87 filled with 0 (never visible, top box "
                  f"covers y4-87) -- replaced below from e1s2")
            continue
        if name == "forestC":
            # Only bottom-box pages (e32 s3, 2 pages): rows 0-111 are
            # visible in them (bottom box top border is y112); rows
            # 112-199 are hidden behind the bottom box during s3 and
            # are borrowed from forestB (stand-in, documented).
            idxs = [rgb_to_index(load_frame(p["run"], p["step"]))[:112]
                    for p in bottom]
            top_rows = mode_stack(idxs)  # rows 0-111
            bot_rows = np.zeros((88, 320), dtype=np.uint8)
            bg = np.vstack([top_rows, bot_rows])
            results[name] = bg
            np.save(OUT / (name + ".npy"), bg)
            print(f"  forestC: rows 0-111 from its own bottom-box "
                  f"pages; rows 112-199 filled with 0 (never visible,"
                  f" bottom box covers y112-198) -- replaced below "
                  f"from forestB")
            continue
        print(f"  !! unhandled partial background {name}")
        continue
    bg = np.vstack([top_band, bot_band])
    # Overlap check: rows 88-99 from bottom pages vs top pages.
    b_idx = [rgb_to_index(load_frame(p["run"], p["step"]))[88:100]
             for p in bottom]
    t_idx = [rgb_to_index(load_frame(p["run"], p["step"]))[88:100]
             for p in top]
    b_mode = mode_stack(b_idx)
    t_mode = mode_stack(t_idx)
    print(f"  overlap rows 88-99 agreement (bottom-src vs top-src): "
          f"{(b_mode == t_mode).mean():.3f}")
    results[name] = bg
    np.save(OUT / (name + ".npy"), bg)
    print(f"  saved {name}.npy, unique indices: "
          f"{len(np.unique(bg))}")

# e1s1 stand-in rows 0-87: copy from e1s2 (same rest-point area).
if "e1s2" in results and "e1s1" in results:
    s1 = results["e1s1"]
    s1[:88] = results["e1s2"][:88]
    results["e1s1"] = s1
    np.save(OUT / "e1s1.npy", s1)
    print("\ne1s1 rows 0-87 filled from e1s2 (stand-in, never visible "
          "during s1's top-box pages)")

# forestC stand-in rows 112-199: copy from forestB (same forest area).
# e32 s3 has only bottom-box pages, so rows 112-199 are hidden behind
# the bottom box during s3 and are never visible.
if "forestB" in results and "forestC" in results:
    fc = results["forestC"]
    fc[112:] = results["forestB"][112:]
    results["forestC"] = fc
    np.save(OUT / "forestC.npy", fc)
    print("forestC rows 112-199 filled from forestB (stand-in, never "
          "visible during s3's bottom-box pages)")

# --- sprite bounding boxes: pixels that differ between frames of the
# same background (animated sprites / palette shimmer) ---
print("\n--- per-background frame variation (sprite/shimmer regions) ---")
for name in ["wild", "forestA", "forestC", "forestB", "e1s0", "e1s1",
             "e1s2"]:
    pages = pages_by_bg[name]
    idxs = [rgb_to_index(load_frame(p["run"], p["step"])) for p in pages]
    st = np.stack(idxs)
    # visible mask per frame (exclude the dialogue-box region)
    vis = np.ones((200, 320), dtype=bool)
    for i, p in enumerate(pages):
        if p["box"] == "bottom":
            vis[100:188, :] = False
        else:
            vis[4:88, :] = False
    # a pixel varies if not all frames agree on its index
    varies = (st != st[0]).any(axis=0) & vis
    ys, xs = np.where(varies)
    print(f"{name}: {varies.sum()} varying px in visible area; "
          f"bbox y {ys.min() if len(ys) else '-'}"
          f"-{ys.max() if len(ys) else '-'} "
          f"x {xs.min() if len(xs) else '-'}-{xs.max() if len(xs) else '-'}")

# --- emit the C++ include file ---
order = ["wild", "forestA", "forestC", "forestB", "e1s0", "e1s1", "e1s2"]
with open(REPO / "src" / "dialogue_bg.inc", "w") as f:
    f.write("// Dialogue-scene backgrounds, composited from the original's\n"
            "// screenshots (see verification/opening-script/composite_bg.py).\n"
            "// Each is a 320x200 palette-index image (FDOTHER entry 0\n"
            "// palette), row-major, 64000 bytes. Sprites are baked in.\n"
            "// The hall/stairs background is NOT here -- it is rendered\n"
            "// from FDFIELD map 32 (T2). Regenerate with composite_bg.py;\n"
            "// do not hand-edit.\n"
            "// NOTE: screenshot-derived, not a FDFIELD map render. The\n"
            "// field/forest/rest-point map IDs are still UNLOCATED (T1\n"
            "// item 1); the palette-cycling shimmer is frozen at the\n"
            "// mode phase. See logs/2026-12-03-t3-dialogue.log.\n\n")
    for name in order:
        bg = results[name]
        assert bg.shape == (200, 320), (name, bg.shape)
        f.write(f"// {name}: {len(pages_by_bg[name])} source pages\n"
                f"static const std::uint8_t kDialogueBg_{name}[64000] = {{\n")
        flat = bg.reshape(-1)
        for r in range(200):
            row = flat[r * 320:(r + 1) * 320]
            f.write("    " + ",".join(str(int(v)) for v in row) + ",\n")
        f.write("};\n\n")
print("\nwrote src/dialogue_bg.inc")
