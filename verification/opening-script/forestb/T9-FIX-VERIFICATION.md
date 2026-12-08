# fd2-4 task 9: Hero turn logic — verification record

## Question
After the night walk the hero turns from back (north walk) to
front (dialogue). Dev's original run showed 4→9→5→0; the audit's
independent original run showed 9→4→0. Is the turn a fixed icon
sequence, or phase-dependent? The port used the fixed icons
`kHeroTurn = {4,9,5}` (0.55 s/step, then 0).

## REA result (T9-TURN-REA.md, subagent, offline only)
- The turn's FACING (base) sequence is FIXED: `[4, 10, 4, 1]`
  (east, west, east, south), ~0.55 s/step, then base 1 into the
  e1 s0 dialogue. Two independent original runs (dev t5, audit
  t5) give the same base sequence; only the sampled icons differ.
- Displayed icon = base + shared phase offset. The audit run
  missed step 1 (its night-07 was still the walk-in) and its
  arrival phase differed, so it showed 9→4→0 — fully compatible
  with the same fixed base sequence.
- Three independent decompilations agree the phase→frame map is
  phase 3 → frame 1, i.e. the idle cycle is `[A,B,C,B]`
  (offsets `{0,-1,+1,-1}`), NOT the port's `[A,B,A,C]`
  (`{0,-1,0,+1}`). The port's animator table was wrong; the
  turn fix requires the correct table (see below).

## Empirical cross-check (this task, 3 new original runs)
- Run 1 (0.55 s sampling): turn 3→11→4→1. Run 2: 4→4→1→2
  (base-10 step missed by the 0.55 s sampling; it lasts ~0.28 s).
- Dense run (0.28 s sampling): 3→4→10→5→4→0→1, then frozen
  at 1. Night-03 is icon **10** (402/402 full score); run 1's
  night-13 is icon **11** (419/419). Base 10 is real, not a
  misread: icon 9 = base 10 − 1, icon 11 = base 10 + 1.
- All runs are consistent with base `[4,10,4,1]` + phase offset.
  The base-10 step is the shortest (~0.28 s in the dense run),
  which is why coarse sampling sometimes misses it.

## Fix (src/sprite.h, src/main.cpp)
- `SpriteAnimator::iconIndex` offset table `{0,-1,0,1}` →
  `{0,-1,1,-1}` (cycle `[A,B,C,B]`). Icon SET unchanged
  ({base−1, base, base+1}); phase-locking unchanged (one shared
  animator). Tasks 2/6/8 acceptance (set + lock + freeze) is
  therefore unaffected; only which icon shows at phases 2/3
  changes, to the original's mapping. (The wild phase rate,
  ~2 ticks/step vs the port's 5, is left alone: the turn's
  observed icon-change rate is ~0.28 s ≈ 5 ticks, and the rate
  is a separate timing question.)
- Turn: `kHeroTurn = {4,9,5}` (fixed icons) →
  `kHeroTurnBase = {4,10,4,1}` (facing bases); each frame the
  icon is `viewRest.spriteIconIndex(base)` — base + the shared
  animator's CURRENT phase offset, taken live (the icon changes
  within a step as the phase advances, as in the original).
  After the steps the hero stays base 1 (front, icon 0/1/2 by
  phase) into the e1 s0 dialogue. Step 0.55 s unchanged.
- SDL2 dev packages were re-installed (VM restart had wiped
  them) and the stale CMakeCache cleared before rebuilding.

## Verification (port, after fix)
Driver `t9_drive_port_turn.py`: full opening to s9b7, dense
capture (~0.22 s) from the walk-in end. 16 frames
`t9-turn-port/turn-*.png`.

- Base sequence from the port, derived per frame as
  hero_icon − shared offset (offset read from friend + helm,
  full-score): **4, 4, 10, 10, 4, 4, 4, 1, 1, 1** — i.e.
  steps `[4, 10, 4, 1]`, exactly the original's.
- Icons (hero): 3, 4, 9, 11, 5, 3, 4, 0, 0, 2 — all
  base + offset, all in-set; the base-10 step shows 9 then 11
  (offsets −1, +1), as in the original's runs.
- Phase-locked on all 10 turn frames: the hero's implied offset
  equals the friend's and helm's offset in every frame.
- End state: hero frozen at 0 once the e1 s0 dialogue box is up
  (frames turn-11..15), dialogue handoff unchanged.
- Regression: t8 freeze driver re-run after the animator-table
  change (see below).

## Regression (animator-table change)
- `t8_drive_port_freeze.py` re-run after the fix: driver exit 0,
  30 pages, 90 frames; **within-page diff still 0 px on all 30
  pages**. The task-8 freeze is unaffected by the offset-table
  change (the freeze caches the icon per block; the cached icon
  is still in-set).

## Not done in this task
- The turn driver function itself (which function sets base
  `[4,10,4,1]`, and the 0.55 s/step timing source) is still
  unlocated in the original (REA §6). The base sequence and
  icon rule are verified empirically; the driver is not needed
  to reproduce the behaviour.
- e1 s3–s11: follow-up task.

## Files
- Fix: `src/sprite.h` (offset table), `src/main.cpp` (turn).
- REA: `forestb/T9-TURN-REA.md`, `analysis/decompile-t9*.txt`.
- Probes: `t9_turn_orig.py` (3 original runs: run1, run2,
  dense), `t9_drive_port_turn.py`, `t9-turn/run1|run2`,
  `t9-turn-dense/run1`, `t9-turn-port/turn-*.png`.
