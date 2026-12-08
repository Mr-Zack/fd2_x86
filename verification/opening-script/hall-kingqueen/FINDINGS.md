# Hall king/queen — original reproduction findings (fd2-4 task 1)

Driver: `hall-kingqueen/drive_hall.py` (adapted from `t1_run2.py`).
Original copy: `/tmp/fd2-hall-copy` (diff clean, EXE SHA verified before/after).
DOSBox: regular build `~/workspace/tools/dosbox-x/bin/dosbox-x` via
`/lib64/ld-linux-x86-64.so.2`, Xvfb :99. Memory available at launch: 621 MB.
Run: 2026-12-07 ~09:14–09:15 CST. 41 native frames in `hall-kingqueen/native/`.

## Result: the king and queen ARE visible in the original — only in e33 s1

The king and queen sit on thrones at the top of the hall (FDFIELD map 32),
visible as map sprites in exactly one kind of moment: camera (68,92) with
a BOTTOM dialogue box (or no box). That is e33 s1 b2 (and any later s1
bottom-box page at the same camera).

- **s1b2** (`native/s1b2-native.png`): bottom box, camera (68,92).
  Two thrones at the top, king seated left, queen seated right.
  Hero on the red carpet strip below the thrones; dialogue box at bottom
  with the hero portrait. This is the definitive frame.
- s0 (e33 s0) never shows them: b0 (cam 476) and b2/b5 (cam 356) have the
  thrones off-screen above; b1/b3/b4 (cam 92) are TOP-box pages, so the
  dialogue box covers the throne area.
- Stairs walk (cam 356→204) never reaches cam 92, so the thrones stay
  off-screen; the walk frames (`stairs-00`–`stairs-05`) show only the
  hero + guards + stairs/carpet.
- s0b2 (`native/s0b2-native.png`, cam 356, bottom box) confirms: only the
  2 guards + staircase + carpet are visible; no thrones, no royalty.

## Identified FDICON indices (template-matched, guard_probe.py method)

Probe: `hall-kingqueen/kingqueen_probe.py` — diff s1b2 vs the static
map32 render at viewport (68,92), clusters in the visible top region,
`match_crop` against all 1680 FDICON icons.

| Figure | FDICON | Screen top-left (cam 68,92) | Score | Map pixel (screen+cam) | Entry-98 tile |
|---|---|---|---|---|---|
| King | **577** | (100, 22) | 473/473 (100%) | (168, 114) | (7,5) -> (168,120) |
| Queen | **792** | (172, 23) | 478/498 (96%) | (240, 115) | (10,5) -> (240,120) |

- FDICON 577 renders as the king: dark blue hair, gold headband, moustache,
  red robe with gold trim and blue sash. FDICON 792 renders as the queen:
  long purple hair, gold headband/crown, orange/gold robe.
- Placement convention (same as the port's guards): sprite top-left =
  (tile_x*24, tile_y*24 - 6). King: (7*24, 5*24-6) = (168,114) -> screen
  (100,22) at cam (68,92), exact match. Queen: (10*24, 5*24-6) = (240,114)
  -> screen (172,22); the template match found (172,23), 1 px lower
  (probably the throne back occludes the top row, or a 1 px anchor
  difference). The port fix should use (240,114) for consistency and
  verify visually; a 1 px adjustment is acceptable if the screenshot
  comparison says so.
- The entry-98 sprite-id field (48 king / 66 queen) is a CHARACTER number
  (same numbering as the DATO dialogue portraits), NOT an FDICON index.
  FDICON 48 is a blue-capped soldier; FDICON 66/68 are brown figures.
  The character->FDICON mapping for the king/queen is 48->577, 66->792
  (found only by template matching the original frames).

## Frames (hall-kingqueen/native/)

- `walk-00`–`walk-23`: hall walk (hero climbs, ~7 s) + idle.
- `s0b0`–`s0b5`: e33 s0 dialogue, 7 pages (b3 is 2 pages).
- `stairs-00`–`stairs-05`: stairs walk, no box (key: thrones NOT visible).
- `stairs-06`–`stairs-07`: s1 dialogue box appears (top).
- `s1b0` (top), `s1b1` (top), `s1b2` (bottom): e33 s1 first 3 pages.
  **s1b2 is the frame that shows the king and queen.**
- `final.png`: last still.

## Notes for the port fix (parent)

- The port's hall/stairs backdrops (`main.cpp` hallBackdrop / stairsBackdrop)
  draw only hero + 4 guards. The fix is to add the king (FDICON 577) at map
  (168,114) and the queen (FDICON 792) at map (240,114) to the cutscene
  sprite list for the hall/stairs scenes (map 32, camera 92). They are
  behind the dialogue box on top-box pages (correct) and visible on
  bottom-box pages (s1b2) and no-box moments at cam 92.
- The king/queen are static (seated); no animation phase is expected, but
  the port's SpriteAnimator phase offset (+0/-1/0/+1) applies to
  `spriteIconIndex` — if the fix routes them through it, the icon will
  wobble by 1; use the raw icon index (like the hero pose icon) or verify
  the phase does not shift them. (The original s1b2 match is exact at a
  single phase; whether the original animates them is untested.)
- The other entry-98 records (icons 0/4/68/69 at various tiles) are the
  remaining hall NPCs/objects; the guards (68/69) are already hardcoded
  in the port. A full entry-98 parse is a bigger fix; for this task the
  king/queen (48/66) are the reported missing elements.
