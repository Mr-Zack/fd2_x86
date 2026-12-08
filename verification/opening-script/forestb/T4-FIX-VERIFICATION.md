# fd2-4 task 4: s4-s5 early walking frames — verification record

## Bug
Forest B (e32 s4-s5): the original shows the red girl and the white
helm in walking poses (fig1 900/108/109, fig2 371/369/370); the port
(task 2) showed their idle sets (fig1 117/118/119, fig2 366/367/368).
Facing and positions were already correct.

## Original measurement (time series, t3b_timeseries_orig.py)
Drove the original to e32 s4-s5 and captured each bottom-box page
every ~0.3 s for ~12 s (40 frames per page), matched offline with
t3b_match_series.py. Frames in `t3b-timeseries/`.

- s4b2: fig1=900, fig2=370, hero=4, fig4=52 on ALL 40 frames.
- s5b2: fig1=109, fig2=370, hero=4, fig4=52 on ALL 40 frames.
- s5b3: fig1=108, fig2=369, hero=3, fig4=51 on ALL 40 frames.
- Pixel diff: s4b2/s5b2 frame00 vs frame20/39 = 0 px; s5b3 differs
  by 93 px only at x40-53,y141-144 (the blinking dialogue cursor).
- Cross-checked against the two earlier independent runs (run2 +
  audit t2, 6 samples): fig2 = walk base 370 [370,369,370,371] fits
  all samples phase-locked to the hero (hero 5 -> 371 seen in audit
  s4b2); fig1 s5 = walk base 109 [109,108,109,110] fits all s5
  samples; fig1 s4 = 900 at hero phases 5 AND 4 (phase-independent).

## Semantics (the two questions fd2 asked)
1. **Is s4b2's 900 frozen for the whole page? YES.** 40/40 frames
   over 12 s, plus both earlier runs at different hero phases, all
   show 900. There is no bob set for fig1 in s4.
2. **Is s5's phase-3 frame 110?** Not directly observed in the
   original (no hero-5 sample on s5 yet), but the shared-bob model
   [base, base-1, base, base+1] predicts it, and the model held for
   every other figure (incl. fig2 phase 3 = 371, confirmed). The
   port's s5b2-c shot shows fig1=110 at hero 5, as predicted.

## A note on what the original does during a settled page
The time series shows the original FREEZES all four figures once a
dialogue page has settled (only the text cursor blinks); the icon
shown is set by the phase at page start and changes only when the
page turns. The port (tasks 2/3, accepted by audit) instead bobs
continuously through the phase cycle during the page. The two models
agree on the icon SET and the phase-lock, but differ within a page.
This task keeps the port's accepted bob mechanism and only changes
the s4-s5 bases to the walking sets; it does NOT re-litigate tasks
2/3. Whether the port should also freeze per page is a separate
decision for fd2/the audit (it would change the task-2 accepted
behaviour -- the audit's "4 人全部轮换，无冻结" check).

## Fix (src/main.cpp)
- `ForestBSprite` gains `frozen` (default false); `forestBackdropB`
  uses `iconBase` as-is for frozen sprites.
- New `kForestBS4`: fig1 {900, frozen}, fig2 base 370, hero base 4,
  fig4 base 52.
- New `kForestBS5`: fig1 base 109, fig2 base 370, hero base 4,
  fig4 base 52.
- `kForestSubs`: s4 -> kForestBS4, s5 -> kForestBS5; s6 (stagger,
  task 3), s7/s8 (row), s9 unchanged.
- Build: `make -j4 fd2x86` clean. (Note: a VM restart during this
  task left a stale CMakeCache with SDL2_DIR-NOTFOUND; deleting the
  cache and reconfiguring fixed it -- SDL2 itself was intact.)

## Verification (port, after fix)
- Re-drove the port through e32 s4-s9
  (`forestb/drive_port_forestb.sh`, exit 0, frames in `forestb/port/`).
- `t4_verify_port.py`: `TASK4 PORT VERIFY: PASS`.
  - s4b2: fig1=900 on all 3 shots (frozen, as in the original);
    fig2 369/370/371 phase-locked to hero 3/4/5.
  - s5b2: fig1 108/109/110, fig2 369/370/371, phase-locked.
  - s5b3: fig1 108/109/109, fig2 369/370/370, phase-locked.
  - Hero stays side-facing 3/4/5, fig4 51/52/53; positions unchanged.
- Regression spot-checks (same run): s6 helmN 360/362/362
  phase-locked (task 3 intact); s8b2 hero side-facing 3; s9b1 hero
  front-facing 1; s9 fig4 hidden (67/451).
- Visual check: port s5b2-a vs audit original p071 -- same row, same
  walking poses (fig1 108, fig2 369, hero 3, fig4 51), same dialogue
  text. The port's s5b2-a is item-for-item identical to the original
  frame.
- Not re-run here: f6 / accept_f4 / accept_f7 (unchanged flows; the
  audit re-runs them from a fresh build, as in tasks 2/3).

## Not done in this task
- Forest C phase wobble (360<->361, frozen at 360), night-walk
  figure movement, stairs phase-3 camera timing: follow-up tasks.
- The per-page freeze behaviour of the original (see note above):
  not implemented; flagged for fd2/audit to decide.

## Files
- Fix: `src/main.cpp` (ForestBSprite.frozen, kForestBS4/kForestBS5,
  kForestSubs s4/s5).
- Probes: `verification/opening-script/t3b_timeseries_orig.py`,
  `t3b_match_series.py`, `t3b-timeseries/` (120 frames + log),
  `t4_verify_port.py`.
- Port frames: `verification/opening-script/forestb/port/`
  (re-driven for this task).
