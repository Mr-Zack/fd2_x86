# fd2-4 task 3: s6 white-helm animation frames 360/362 — verification record

## Bug (audit t2 §4.1)
s6 three bottom-box pages: the original white helm is 360 (s6b1, s6b5)
and 362 (s6b3), not the idle set 366/367/368; the port (task 2) showed
368. Position (76,46) and facing (front) were correct; only the
animation frame differed.

## Root cause
Task 2 assumed the white helm keeps its front-facing idle base 367 in
s6. In fact he steps north 1 tile in s6 and turns to face north, so
his idle base becomes 361 (north-facing set 360/361/362). The port's
`s6` stagger config kept base 367.

## Original measurement (t3_helm_probe.py)
- Rendered FDICON 360/361/362 vs 366/367/368 (/tmp/t3-icons.png):
  360-362 are the white helm facing north (back of head, no face);
  366-368 face front/south. The two sets are different poses.
- Template-matched the white helm at (76,46) and the hero at (76,70)
  on 6 original frames (run2 step-085/087/089 + audit orig
  p073/p075/p077), all full-score matches:
  - run2: helmN 361 / hero 4 on all three pages.
  - audit: helmN 360 / hero 3 (s6b1), 362 / hero 5 (s6b3),
    360 / hero 3 (s6b5).
- Phase consistency: with the shared idle bob [base, base-1, base,
  base+1], hero 4 <-> helm 361 (phase 0/2), hero 3 <-> helm 360
  (phase 1), hero 5 <-> helm 362 (phase 3). All six frames are exactly
  consistent with white-helm base 361 on the SAME shared phase as the
  hero. This is not a separate 2-frame animation: it is the standard
  idle bob with a different base, because the sprite turned north.

## Fix (src/main.cpp, one constant)
- `kForestBStagger` white helm: `{367, 168, 1026}` ->
  `{361, 168, 1026}`. No other code changed; the existing
  `forestBackdropB` + `forestTick` machinery resolves
  [361, 360, 361, 362] phase-locked with the other figures.
- Comment updated (fig2 note + stagger note) with the measurement.
- Build: `make -j4 fd2x86` clean.

## Verification (port, after fix)
- Re-drove the port through e32 s4-s9
  (`forestb/drive_port_forestb.sh`, exit 0, frames in `forestb/port/`).
- `t3_verify_port.py` matched the s6 bottom-box pages (3 shots each):
  - s6b1: helmN 361/360/361, hero 4/3/4 -- phase-lock OK.
  - s6b3: helmN 361/361/362, hero 4/4/5 -- phase-lock OK.
  - s6b5: helmN 362/361/361, hero 5/4/4 -- phase-lock OK.
  - helmN is in {360,361,362} on all 9 shots, never 366/367/368.
- Regression spot-checks (same run): s8b2 hero 5/4/3 (side-facing,
  correct); s9b1 hero 2/1/0 (front-facing, correct); s9 fig4 hidden
  on all 3 shots (best match 67-68/451, noise only).
- Visual check: port s6b3 vs audit original p075 -- same staggered
  formation, same north-facing white helm (back of head), same hero
  pose, same dialogue text.
- Result: `TASK3 PORT VERIFY: PASS`.
- Not re-run here: f6 / accept_f4 / accept_f7 (unchanged flows; the
  audit re-runs them from a fresh build, as in task 2).

## Not done in this task
- Forest C phase wobble (360<->361, frozen at 360): follow-up task.
  Note: the s3 forestC figure uses icon 360 statically; it is a
  different sprite/pose from the s6 white helm and is untouched.
- Night-walk figure movement, stairs phase-3 camera timing, s4-s5
  early walking frames: follow-up tasks, as before.

## Files
- Fix: `src/main.cpp` (`kForestBStagger`, one base 367 -> 361).
- Probes: `verification/opening-script/t3_helm_probe.py`,
  `t3_verify_port.py`; icon render `/tmp/t3-icons.png` (regenerable
  by the probe).
- Port frames: `verification/opening-script/forestb/port/`
  (re-driven for this task).
