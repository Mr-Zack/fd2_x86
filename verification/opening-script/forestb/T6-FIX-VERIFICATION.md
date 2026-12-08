# fd2-4 task 6: Forest C phase — verification record

## Bug
Forest C (e32 s3): the figure at screen (28,46) (white helm facing
north, map (120,1026)) cycles 360<->361 in the original; the port
froze it at 360 on every page.

## Original measurement (t6_forestc_orig.py, 60 native frames)
Drove the original to e32 s3b1 (fingerprint = run2 step-076),
captured 40 frames ~0.55 s apart over ~22 s WITHOUT advancing,
then advanced to s3b2 (fingerprint = run2 step-077) and captured
20 frames over ~11 s. Icon at (28,46) matched exactly against
{360,361,362}; control figure at (28,70) against {900}.

Result — the figure does NOT cycle over time within a page:
- s3b1 (40 frames, t=402.73-425.14): 360 in ALL 40 frames,
  full score 435/435. Red girl 900 in all frames.
- s3b2 (20 frames, t=430.61-441.35): 361 in ALL 20 frames,
  full score 430/430. Red girl 900 in all frames.

Cross-run comparison (same pages, different runs):
- This run: s3b1=360, s3b2=361.
- run2 (audit): step-076 (=s3b1)=361, step-077 (=s3b2)=360.

Conclusion: the icon is sampled from the animation phase when the
page is displayed and then FROZEN for the page (same mechanism as
the Forest B finding in task 4: "原版每页图标由翻页时相位决定，
同一页不同运行会抓到不同帧"). There is no time-based 360<->361
cycle within a page to reproduce; the "cycle" is per-page
sampling. The underlying character is the white helm facing north,
whose idle set is {360,361,362} (task 3: s6 white helm base 361).

## Fix (src/main.cpp)
- New `kForestC` table (ForestBSprite): white helm base 361 at
  map (120,1026) (idle-bobbing via the shared viewForest animator,
  [361,360,361,362], same as s6), red girl frozen at 900 at map
  (120,1050) (same as s4, task 4).
- kForestSubs entry for sub 3 now routes through
  `forestBackdropB` + `forestTick` (was frozen `forestBackdrop`).
- Removed the now-dead `forestBackdrop` lambda, the old
  `kForestCSprites` table, and the `sprites`/`spriteCount` fields
  of `ForestSub` (no sub uses them any more).
- Build: `make -j4 fd2x86` (from build/) clean.

## Verification (port, after fix)
- Re-drove the port to s3 (`t6_drive_port_forestc.sh`, 40 root
  shots, native crops `port-s3-nat-b1/b2-*.png`).
- s3b1 (20 frames): 361x11, 362x5, 360x4 -- all full-score
  (430/430, 435/435). s3b2 (20 frames): 361x9, 360x5, 362x6 --
  all full-score. Red girl 900 in all 40 frames, full score.
- The port now shows 360 AND 361 (before: frozen at 360 on every
  page). The set {360,361,362} is the white helm's north idle set
  (task 3), so every sampled frame is in-set.
- Visual: side-by-side original s3b1 vs port s3b1-04 (both 360)
  -- background, figures, dialogue text and portrait all match
  (`cmp-forestc.png`).
- Not re-run here: f6 / accept_f4 / accept_f7 (unchanged flows;
  the audit re-runs them from a fresh build, as in tasks 2-5).

## Known difference (not a task-6 blocker)
The port bobs the figure continuously within the page (shared
animator, as Forest B does), while the original freezes the icon
for the page. This is the known per-page freeze difference, already
accepted for Forest B in tasks 2/4 and listed as a separate
follow-up task (fd2: after night walk, Forest C, stairs). It is
not introduced by task 6 and does not change the set of icons
shown.

## Not done in this task
- Stairs phase-3 camera timing, per-page freeze behaviour, hero
  turn reverse-engineering: follow-up tasks.
- No per-page icon hardcoding (s3b1=360/s3b2=361): the assignment
  is run-dependent (run2 had the opposite), so the port reproduces
  the set via the animator instead.

## Files
- Fix: `src/main.cpp` (kForestC table, kForestSubs sub 3,
  dead-code removal).
- Probes: `verification/opening-script/t6_forestc_orig.py`,
  `t6-forestc/s3b1-*.png` + `s3b2-*.png` + `t6-forestc.jsonl`,
  `t6_drive_port_forestc.sh`,
  `t6-forestc/port-s3b1-*.png` + `port-s3b2-*.png` (+ native crops).
