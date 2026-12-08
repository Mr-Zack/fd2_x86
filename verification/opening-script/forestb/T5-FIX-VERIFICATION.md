# fd2-4 task 5: night-walk figure movement — verification record

## Bug
After Forest B (e32 s9), the original plays a scripted night-walk
transition (~7.4 s) in which the 4 figures move; the port held a
static darkened forestB composite (figures baked in at the s9 row)
for 11 s, with no movement at all.

## Original measurement (t5_nightwalk_orig.py, 14 native frames)
Drove the original to e32 s9b7, pressed Return, captured the
night-walk scene every ~0.55 s until the e1 s0 dialogue appeared.
Frames in `t5-nightwalk/night-*.png` (+ `t5-nightwalk.jsonl`).

Timeline from the Return on s9b7 (probe t=542.7 -> dialogue 550.14,
~7.4 s total):
- 0.0-0.5 s: dark forest (forestB background, same viewport as s9),
  figures CLUSTERED, bobbing, palette ~50% (mean 33.3).
- 0.5-1.8 s: fade to black (mean 11.3 -> 1.9 -> 0.3).
- 1.8-3.2 s: black hold (mean 0.0-0.3).
- 3.2-3.6 s: fade in to the bright rest-point map (mean 67.6).
- 3.6-5.9 s: walk-in (see below).
- 5.9-7.4 s: figures idle at rest; hero turns to face front.
- ~7.4 s: e1 s0 dialogue starts.

Dark cluster (night-00, CCORR 0.98-1.00, confirmed visually):
fig1 117@(60,70), fig2 369@(108,70), hero 0@(124,78), fig4
52@(99,94). Sets: fig1 base 118 side idle, fig2 base 370 walk,
hero base 1 front, fig4 base 52 idle; phase-locked (night-01 shows
119/370, i.e. phase +2).

Walk-in (t5_track_bright.py: frame diff vs night-06 + exact
all-icon match, full scores). The background (rest-point map 0,
viewport (92,284)) is STATIC; the 4 figures walk NORTH in fixed
lanes at ~60 px/s from below the screen to their rest positions,
arriving together (~night-10):
- hero x=76: (76,~182)->146->110->70->46; icons 7,6,8 (north/back
  set base 7), then at rest 4,9,5,0 (turn to face front).
- red girl x=148: (~206)->170->134->94->70; icons 115,114,116
  (north/back set base 115).
- friend x=100: (~194)->158->118->94; icons 54,56,55 (front set
  base 55).
- white helm x=172: (~214)->142->118; icons 368,367 (front set
  base 367), then 366/368 at rest.
Phase-locked across figures (e.g. n08: 6/114/54 = phase 1;
n09: 8/116/56/368 = phase 3; n10: 115/55/367 = phase 0/2).
Rest positions match the audit's e1 s0 template matches exactly:
(76,46)=0, (148,70)=114, (100,94)=54, (172,118)=367.
Bright background = bg-e1s0 (background-only 66% pixels exact,
mean abs diff 0.37 -- palette flicker only).

Note: the run2 10.8 s gap (step-113 -> step-114) was the run2
driver's slow polling, not the walk length; the direct measurement
here is ~7.4 s.

## Fix (src/main.cpp, section 7 only)
Replaced the static 11 s dark hold with the scripted sequence
(~7.5 s), reusing the existing fade pattern (section 4) and the
map renderers:
- `kNightCluster` (new table): fig1 base 118@(152,1050), fig2
  base 370@(200,1050), hero base 1@(216,1058), fig4 base
  52@(191,1074) -- map = screen + viewport (92,980); rendered via
  `forestBackdropB` (shared viewForest animator, bobbing), palette
  factor 0.5, hold 0.5 s.
- Fade out 1.3 s (factor 0.5->0), black hold 1.4 s, fade in 0.4 s
  (factor 0->1) to the rest-point map.
- Walk-in: `kNightWalkers` (base, mapX, restY, startY) -- hero
  {7,168,330,466}, red girl {115,240,354,489}, friend
  {55,192,378,512}, white helm {367,264,402,536}; each walks north
  at 60 px/s (mapY = max(restY, startY - 60*t)), icons resolved
  through the shared viewRest animator (phase-locked), rendered via
  `viewRest.renderCutscene` at viewport (92,284).
- At rest the hero turns: 4 -> 9 -> 5 -> 0, ~0.55 s each; the
  others keep bobbing their walk/rest sets. Then e1 s0 dialogue
  (section 8, unchanged) takes over with the hero at 0.
- Build: `make -j4 fd2x86` clean.

## Verification (port, after fix)
- Re-drove the port to s9b7 and captured the night walk every
  ~0.7 s (`t5_drive_port_night.sh`, 16 frames
  `port-night-*.png`, native crops `port-night-nat-*.png`).
  Log: `night walk (scripted, ~7.5 s)`, then e1 s0 dialogue.
- Brightness profile matches the original's shape: dark 33.7 ->
  fading 22.7 -> 5.5 -> black 0.0 -> bright 71.1 (original: 33.3
  -> 11.3 -> 1.9 -> 0.3 -> 0.0 -> 67.6; the port reaches black and
  bright at the same times; the mid-fade value differs only by
  capture timing).
- Dark cluster (port-00, CCORR): fig1 118@(60,70), fig2
  370@(108,70), hero 1@(124,78), fig4 52@(99,94), scores
  0.99-1.00. Positions exact; sets exact; phase-locked (all
  phase 0/2; the original was at phase 1 -- absolute phase depends
  on run timing, as in tasks 2-4).
- Walk-in (`t5_verify_port.py`, exact lane matching):
  - port-06: hero 6@(76,142), red 114@(148,165), friend entering
    at the bottom edge, helm off-screen.
  - port-07: hero 8@(76,101), red 116@(148,124), friend
    56@(100,147), helm 368@(172,171) -- all full-score, phase 3.
  - port-08: hero 7@(76,56), red 115@(148,79), friend
    55@(100,102), helm 367@(172,126) -- all full-score, phase 0/2.
  - port-09: all arrived at rest (76,46)/(148,70)/(100,94)/
    (172,118); hero 4 (turn step 1).
  - port-10: all at rest, hero 5 (turn step 3), others bobbing.
  - port-11+: dialogue, hero 0 (front), red 114; friend/helm
    behind the dialogue box (as in the original's night-13).
  - Walk positions vs the original at the same walk time: within
    1-4 px (e.g. hero y142 vs 146, y101 vs ~98, y56 vs ~57).
- Visual: side-by-side port-07 vs original night-09 (same lanes,
  same facing, same background) and port-00 vs night-00 (same
  cluster, same background) -- see `cmp-walk.png`, `cmp-dark.png`.
- Not re-run here: f6 / accept_f4 / accept_f7 (unchanged flows;
  the audit re-runs them from a fresh build, as in tasks 2-4).

## Known pre-existing difference (not a task-5 regression)
The port's rest-point rendering is ~4-5 mean-brightness units
brighter than the original's composited rest background (port
bright frames 71.7 vs original 67.0; dialogue 74.2 vs 70.1).
This comes from the T3 `restBackdrop` map rendering, which task 5
reuses unchanged; the audit accepted the rest point in T3.

## Not done in this task
- Forest C phase wobble (360<->361), stairs phase-3 camera
  timing, per-page freeze behaviour: follow-up tasks.
- The dark-phase figures may drift slightly east while fading
  (night-01 CCORR suggested +40/+16 px, but the fade makes the
  match unreliable); the port holds the cluster static during the
  ~1 s fade. Flagged as unconfirmed, not implemented.
- The hero's turn (4,9,5,0) is reproduced as timed facings from
  the 4 sampled frames; the underlying turn logic (if any) was not
  reverse-engineered.

## Files
- Fix: `src/main.cpp` (kNightCluster table, section 7 rewrite,
  kNightWalkers).
- Probes: `verification/opening-script/t5_nightwalk_orig.py`,
  `t5_track_night.py`, `t5_track_bright.py`,
  `t5-nightwalk/night-*.png` + `t5-nightwalk.jsonl`,
  `t5_drive_port_night.sh`, `t5_verify_port.py`,
  `t5-nightwalk/port-night-*.png` (+ native crops).
