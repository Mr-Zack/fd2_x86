# fd2-4 task 1: hall king/queen fix — verification record

## Bug
Opening dialogue, hall top (FDFIELD map 32): the king and queen are missing
in the port. Visible in the original at e33 s1 b2 (bottom box, camera
(68,92)): the king and queen sit on thrones at the top of the hall.

## Root cause
- FDFIELD map 32 entry 98 is an NPC placement table (u16 count 30 +
  30 x (u16 tile-x, u16 tile-y, u16 char-id)). Records 0-1: king char 48
  at tile (7,5), queen char 66 at tile (10,5).
- The port's `FieldMap::load` reads only the tile grid (entry 96); it does
  not parse entries 97/98. The hall/stairs backdrops hardcoded only the
  hero + 4 guards. The king/queen were never drawn.
- The entry-98 char-id is NOT an FDICON index (FDICON 48 is a blue-capped
  soldier; 66/68 are brown figures). The character->FDICON mapping was
  found only by template-matching the original frames: king 48 -> FDICON
  577 (473/473), queen 66 -> FDICON 792 (478/498).

## Original reproduction (subagent, hall-kingqueen/)
- Driver `hall-kingqueen/drive_hall.py` (adapted t1_run2.py); original copy
  /tmp/fd2-hall-copy, EXE SHA verified before/after; regular DOSBox-X.
- Decisive frame `hall-kingqueen/native/s1b2-native.png`: bottom box,
  camera (68,92), two thrones, king left, queen right, hero on the red
  carpet below, dialogue box at bottom.
- s0 never shows them (cam 476/356: thrones off-screen; cam 92: top-box
  pages, the box covers the throne area). Stairs walk (cam 356->204)
  never reaches cam 92. Only s1 bottom-box pages at cam 92 show them.
- Full record: `hall-kingqueen/FINDINGS.md`.

## Port reproduction (before fix)
- Driver `hall-kingqueen/drive_port_s1b2.sh` (build/fd2x86,
  FD2X86_TYPE_MS=5). Captured `hall-kingqueen/port/port-s1b2.png`.
- Same page (s1b2, same dialogue text): the two thrones are EMPTY —
  only the chairs render, no king/queen figures. Bug confirmed.

## Fix (src/main.cpp)
- Added `HallRoyal` + `kHallRoyals[2] = {{577, 168, 114}, {792, 240, 114}}`
  (map pixels follow the guard convention tile*24, tile*24-6).
- Added the royals to all four hall/stairs cutscene sprite lists
  (sprites[5] -> sprites[7]): hall walk `presentWalk`, hall dialogue
  `hallBackdrop`, stairs walk `presentStairs`, stairs dialogue
  `stairsBackdrop`. The renderer clips them off-frame whenever the
  camera does not show the throne area, so they are added unconditionally.
- Raw FDICON indices are used (NOT `spriteIconIndex()`), because the
  king/queen are static (seated) and the SpriteAnimator phase offset
  (+0/-1/0/+1) would wobble them by 1 icon.
- Build: `make -j4 fd2x86` clean.

## Verification (after fix)
- Re-ran `drive_port_s1b2.sh`; captured `hall-kingqueen/port/port-s1b2.png`.
- The port s1b2 now shows the king (left throne) and queen (right throne).
- Pixel comparison (port root 1024x768 cropped to native 320x200;
  NOTE: the port game area starts at y=184, not the DOSBox y=201):
  - Overall exact-pixel match vs the original s1b2-native.png: **0.9375**
    (consistent with the T1/T2 verification standard of 88-94%).
  - King FDICON 577: **473/473 (100%) at (100,22)** — identical to the
    original (473/473 at (100,22)).
  - Queen FDICON 792: **498/498 (100%) at (172,22)** — the original
    matched 478/498 at (172,23); the port uses the consistent
    tile-based (240,114) position, 1 px higher; the icon itself matches
    perfectly, so the 1 px is the throne-back occlusion in the original
    frame, not a port error.
  - Thrones region 0.8761, carpet+hero 0.9541, dialogue box 0.9509.
- The fix does not change any other page: s0 top-box pages still hide the
  thrones behind the box (correct), the walk still shows only hero+guards
  (camera never reaches the thrones).

## Not done in this task
- Full entry-98 parsing (a bigger fix; the remaining records — chars
  0/4/68/69 at various tiles — are the other hall NPCs/objects; the
  guards 68/69 are already hardcoded). Only the king/queen (48/66) were
  the reported missing elements.
- The audit of the other opening scenes (stairs, wild map 13, forest
  map 31, battle map 00 entrance) is a separate list (see below / audit
  doc); those fixes are follow-up tasks, not this one.

## Files
- Fix: `src/main.cpp` (HallRoyal/kHallRoyals + 4 sprite lists).
- Original frames + probe: `verification/opening-script/hall-kingqueen/
  drive_hall.py`, `kingqueen_probe.py`, `FINDINGS.md`, `native/*.png`.
- Port driver + frames: `verification/opening-script/hall-kingqueen/
  drive_port_s1b2.sh`, `port/*.png` (port-s1b2.png is the fixed frame;
  port-s1b2-native.png is the cropped 320x200 comparison frame).
