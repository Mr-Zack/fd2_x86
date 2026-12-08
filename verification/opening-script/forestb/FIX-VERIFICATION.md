# fd2-4 task 2: Forest B animation/facing fix — verification record

## Bug
Forest B (e32 s4-s9): the original's 4 figures animate (idle bob) and the
hero faces sideways (right, walking direction) in s4-s8; the port froze
all 4 in fixed front-facing icons (118/367/1/52) via `noAnim`. The hero
icon 1 (front) never appears in the original s4-s8 pages.

## Root cause
- `playOpeningDialogue` called `playDialogueSub` for e32 s4-s9 with
  `noAnim` and a fixed `kForestBSprites` array (118/367/1/52).
- The hero's icon 1 is front-facing; the original uses side-facing
  3/4/5 in s4-s8 and only turns front (0/1/2) in s9.

## Original measurement (probes)
- `forestb_probe_fast.py`: per-page template match of the 4 figures
  at their nominal screen positions over run2 step-079..112.
- `forestb_walk_probe.py`: cluster diff vs the static map-31 render
  at viewport (92,980), to find figures at unexpected positions.
- Icon facing confirmed by rendering the icons
  (/tmp/forestb-icons.png): fig1 (red girl) always side-facing right;
  fig2 (white helm) always front-facing; hero side-facing right
  (3/4/5) in s4-s8, front-facing (0/1/2) in s9; fig4 always
  front-facing.
- Idle sets (the [A,B,A,C] bob, base in parens): fig1 117/118/119
  (118), fig2 366/367/368 (367), hero 3/4/5 (4) in s4-s8 and 0/1/2
  (1) in s9, fig4 51/52/53 (52).
- Per-sub formations: s4/s5/s7/s8 row at map y 1050; s6 staggered
  (white helm north 1 tile to map (168,1026), hero west 1 tile to
  map (168,1050)); s9 hero turns front and fig4 walks south off-screen
  (hidden for the whole sub).
- Top-box pages hide the figures behind the tall top box (covers
  y0-~125) in BOTH the original and the port -- not a discrepancy.
- Early s4-s5 pages show fig1 900/109/108 and fig2 370/369 (walking
  poses, same facing); the idle bob covers s6+ exactly. The fix uses
  the idle bob for all of s4-s9 (facing and position correct; the
  specific early walking frame is not reproduced).

## Fix (src/main.cpp)
- New `ForestBSprite` struct (iconBase + mapX + mapY) and three
  per-sub configs: `kForestBRow` (s4/s5/s7/s8),
  `kForestBStagger` (s6), `kForestBS9` (s9: hero base 1, fig4 omitted).
- New `forestBackdropB`: resolves each figure's icon through
  `viewForest.spriteIconIndex(base)` at render time (idle bob), like
  the hall guard backdrops.
- New `forestTick`: ticks `viewForest`'s own SpriteAnimator
  (`viewForest.tickSprites(SDL_GetTicks()/55)`).
- The `kForestSubs` loop now passes `forestBackdropB` + `forestTick`
  for s4-s9; s3 (forestC) keeps `forestBackdrop` + `noAnim` (its
  360/361 phase wobble is a follow-up task, not this one).
- Build: `make -j4 fd2x86` clean.

## Verification (port, after fix)
- Driver `forestb/drive_port_forestb.sh` drove build/fd2x86 through
  e32 s4-s9, capturing each page 3x (~1.2 s apart):
  `forestb/port/port-sNbM-{a,b,c}.png` (s4b1-s9b7).
- `forestb_verify_port.py` template-matched the 4 figures in every
  port frame (crop origin x=192,y=184). Results (full table in the
  probe output):
  - Hero side-facing (3/4/5) on every bottom-box page in s4-s8;
    front-facing (0/1/2) on every bottom-box page in s9. The facing
    bug is fixed.
  - Idle bob works: the icons change across the a/b/c shots of a
    single page (e.g. s4b2: 118/367/4/52 -> 117/366/3/51 ->
    118/367/4/52; s8b2: 119/368/5/53 -> 118/367/4/52 ->
    117/366/3/51). All four figures cycle their correct idle sets.
  - s6 staggered formation correct: white helm at screen (76,46)
    (icon 367), hero at (76,70) (icon 4), fig1/fig4 in place.
  - s9 fig4 hidden on every page; hero front-facing.
  - Top-box pages hide the figures behind the box (same as original).
- Visual check: port s8b2 vs original step-096 (s8b1) -- same row,
  same facings (hero side-facing right), same dialogue. Confirmed by
  eye.

## Not done in this task
- Forest C phase wobble (360<->361, frozen at 360): follow-up task.
- Night-walk figure movement (figures frozen at s9 positions, darkened
  50%): follow-up task (documented simplification).
- Stairs-walk phase-3 camera timing (unverified whether the original
  has a no-box moment at camera 92): follow-up task.
- The early s4-s5 walking frames for fig1 (900/109/108) and fig2
  (370/369) are not reproduced; the idle bob is used instead (same
  facing and position). If a strict per-frame match on those 3 pages
  is required, that is a further follow-up.

## Files
- Fix: `src/main.cpp` (ForestBSprite, kForestBRow/kForestBStagger/
  kForestBS9, forestBackdropB, forestTick, kForestSubs loop).
- Probes: `verification/opening-script/forestb_probe.py` (slow,
  superseded), `forestb_probe_fast.py`, `forestb_walk_probe.py`.
- Port driver + frames: `verification/opening-script/forestb/
  drive_port_forestb.sh`, `forestb/port/*.png`, `forestb/port/run.log`.
- Port verification: `verification/opening-script/forestb_verify_port.py`.
