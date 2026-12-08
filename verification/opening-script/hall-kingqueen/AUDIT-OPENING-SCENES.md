# fd2-4 task 1: opening-scene audit — missing-element list

Audit of the OTHER opening scenes (stairs, wild map 13, forest map 31,
battle map 00 entrance), original vs port, same scene same inputs.
Listing only; no fixes made in this task. (The hall king/queen fix is
separate and already done by the parent.)

Method: existing frames first (run2 native original frames, hall-kingqueen
native/port, start-flow port shots, decoded dialogue_bg.inc images).
Template-matching vs all 1680 FDICON icons (guard_probe.py method) where
a sprite was in question. Pixel exact-match on the visible strip
(excluding the dialogue box) where applicable.

## 1. STAIRS (e33 s1, map 32) — NO missing elements (beyond king/queen, fixed)

- s1 pages b0–b12 (original run2 step-009..030) all use the same backdrop:
  thrones + king/queen, red carpet, hero, staircase, side tables, drapes.
  The port's fixed stairsBackdrop (hero + 4 guards + king/queen) matches.
  Top-box pages hide the thrones behind the box (correct, verified in
  original step-014 s1b4); bottom-box pages show them (step-013 s1b3,
  step-020 s1b7, step-030 s1b12 — all consistent).
- Stairs walk (original hall-kingqueen stairs-00..05): hero + 4 guards +
  stairs/carpet only; no other NPCs. The port draws the same.
- Entry-98 cross-check: chars 0/4 are HERO sprites (FDICON 0/4, front
  facings), not separate NPCs; chars 68/69 are the guards (already drawn);
  records 21–29 are (0,0,96) padding. Nothing else to draw on map 32.
- Unverified (timing, not an element): the port's stairs-walk phase 3
  pans to camera 92 with no box (thrones briefly visible before the s1
  box appears). The original's captured walk frames only reach camera
  204; whether the original has a no-box moment at camera 92 was not
  captured. If it cuts directly to the box, the port shows the thrones
  ~1 s early. Needs a focused capture to confirm.

## 2. WILD FIELD (e33 s2–s5, map 13) — NO missing elements

- Port uses static kDialogueBg_wild (imageBackdrop) for all of s2–s5.
- Original wild pages are mutually consistent: s2b3 vs s5b0 = 0.9728,
  s5b0 vs s5b10 = 1.0000 (visible strip). Hero + friend do NOT move
  across s2–s5.
- Port vs original: 0.9744–0.9831 (visible strip). Hero (left) + friend
  (right) present in the correct positions.
- No missing characters, NPCs, terrain, or UI elements.

## 3. FOREST (e32, map 31) — NO missing elements; one animation/facing discrepancy

### 3a. Forest A (e32 s0–s2) — no missing elements
- Port uses static kDialogueBg_forestA. Matches the original at **1.0000**
  on all 5 sampled pages (step-064/065/066/068/070, both strips).

### 3b. Forest C (e32 s3) — no missing elements; minor animation-phase note
- Port uses forestBackdrop + kForestCSprites (2 sprites at map x120).
- Original step-076/077: figure at (28,70) is FDICON 900 in both pages
  (matches port). Figure at (28,46) is 361 in step-076 and 360 in
  step-077 (port frozen at 360). 360/361 are adjacent phases of the same
  character. The figure is present and correctly positioned; it just
  cycles phase in the original.

### 3c. Forest B (e32 s4–s9) — no missing elements; REAL animation/facing discrepancy
- Port uses forestBackdrop + kForestBSprites (4 sprites, noAnim — frozen):
  {118,120,1050}, {367,168,1050}, {1,192,1050}, {52,216,1050}.
- All 4 figures ARE present in the port, correctly positioned (verified:
  original step-080 clusters at x28–51, x77–96, x101–122, x127–144,
  y71–93; port sprites at screen (28,70), (76,70), (100,70), (124,70)).
  Simulated port forestB vs original step-080 visible strip: 0.9005.
- BUT the original ANIMATES the 4 figures (they turn/walk through
  different facings); the port freezes them in ONE pose:
  - Fig 1 (red-haired girl): original cycles 900 → 118 → 117 across
    pages (step-080/085/087/096/101); port frozen at 118 (front-facing).
  - Fig 2 (white-helmeted): original cycles 370 → 367 → 366; port frozen
    at 367 (front-facing).
  - Fig 3 (hero): original uses side-facing 4 (step-080/085/087/096) and
    3 (step-101); port uses **1 (front-facing)**, which never appears in
    the sampled original forestB pages. Wrong facing.
  - Fig 4: original cycles 52 → 51; port frozen at 52.
  - The port's icons (118/367/1) are FRONT-facing; the original's
    forestB figures are mostly SIDE-facing (facing right, walking
    direction). So the port's forestB party faces the wrong way and does
    not animate. This is a genuine replication gap (animation/facing),
    not a missing sprite. Follow-up task: wire the forestB sprites to
    the shared SpriteAnimator (or measure the turn cycle) instead of
    noAnim + fixed icons.
- The T3 note already flagged the 4th sprite (icon 52) at 135/361 low
  confidence; re-measured here it is a perfect 361/361 in step-080, so
  icon 52 itself is correct — the low score was the animation phase.

### 3d. Night walk (e32 s9 → e1 s0) — known documented simplification
- Port holds static kDialogueBg_forestB darkened to 50%, figures baked in
  at their s9 positions (spread in a row). The walking animation is NOT
  reproduced (documented in main.cpp: "the walking animation itself is
  not reproduced (the 4 sprites' movements were not measured in T1)").
- Original step-113 (night): the 4 figures are WALKING — clustered
  together around x62–148, y69–123, different positions from the static
  s9 row. Mean brightness matches (31.5 vs 31.4) but pixel match is only
  0.0712 because the figures have moved.
- The figures are present in the port (not missing) but frozen at s9
  positions instead of walking. Follow-up task if the night walk is to
  be replicated: measure the 4 figures' walk path (positions over the
  ~11 s) and animate them.

## 4. BATTLE MAP 00 ENTRANCE (e1 s0–s2 → first battle) — NO missing elements

### 4a. Rest point (e1 s0, map 0) — no missing elements
- Port uses restBackdrop (real map-0 rendering) + kRestSprites (4).
- Template-matched in the original: (76,46)=icon 0 (449/449), (148,70)=
  icon 114 (400/400), (100,94)=icon 54 (386/461; port uses 55 — 54/55
  are the same blue-capped friend, 1–2 px phase difference), (172,118)=
  icon 367 (430/430; cycles 367↔366 in step-119, port frozen at 367).
- All 4 figures present, correctly positioned. Only minor animation-phase
  differences.

### 4b. Bandits (e1 s1–s2) — no missing elements
- Port uses static kDialogueBg_e1s1 / kDialogueBg_e1s2.
- Matches: e1s1 step-121 0.8793, step-122 0.9591; e1s2 step-124 0.9802,
  step-127 0.9846, step-131 0.9877, step-136 0.9949 (visible strip).
- The step-121 lower score is the beach water palette-cycling shimmer
  (diff clusters at the bottom-left water/sand area, x4–104 y152–188) —
  a known frozen-shimmer limitation (dialogue_bg.inc header), not a
  missing element.

### 4c. Battle entrance (map 00, 7 units) — no missing elements
- Original step-138 (cut-in, no HUD yet) vs port shot-05-battle-hud.png
  (cropped to native 320x200 with the correct port origin y=184):
  overall exact 0.9241; map excluding HUD 0.9588.
- All 7 units present in the correct positions (hero, friend, whiteblue,
  leader, 3 soldiers); terrain matches. HUD present in the port (correct
  — it appears ~5 s after the cut-in; the port shot was taken 6 s after).
  The S1 work already validated the battle map extensively.

## Summary list (follow-up tasks)

1. **Forest B animation/facing (real gap)**: wire the 4 forestB sprites
   to the animator (or measure the turn cycle) instead of noAnim + fixed
   front-facing icons 118/367/1/52. The hero icon 1 (front) never appears
   in the original forestB pages — it should be side-facing 3/4. Evidence:
   run2 step-080/085/087/096/101 template matches; kForestBSprites in
   src/main.cpp.
2. **Night-walk figure movement (documented simplification)**: measure the
   4 figures' walk path over the ~11 s night walk and animate them;
   currently frozen at s9 positions. Evidence: run2 step-113 vs
   kDialogueBg_forestB at 50%.
3. **Forest C phase cycle (trivial)**: figure at (28,46) cycles 360↔361;
   port frozen at 360. Same class as (1) but a single-phase wobble.
4. **Stairs-walk phase-3 camera timing (unverified)**: confirm whether the
   original has a no-box moment at camera 92 at the end of the stairs
   walk, or cuts directly to the s1 box. Needs a focused capture.
5. Everything else audited (stairs, wild, forest A, rest point, bandits,
   battle entrance) has **no missing elements**.

## Frames / evidence used
- Original: run2/native step-009..030 (s1), step-032..062 (wild),
  step-064..112 (forest), step-113 (night), step-114..137 (rest/bandits),
  step-138 (battle cut-in); hall-kingqueen/native stairs-00..07, s1b0/b1/b2.
- Port: hall-kingqueen/port port-s1b0/b1/b2 (+fixed s1b2); start-flow
  shot-05-battle-hud.png; decoded dialogue_bg.inc images (/tmp/
  kDialogueBg_*.png); simulated forestB render (/tmp/forestB-sim.png).
- No port code was modified; no live runs were needed (existing frames
  covered all four scenes).
