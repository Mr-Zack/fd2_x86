# fd2-4 task 8: Per-block freeze — verification record

## Question
The original freezes the four figures' icons once a dialogue
block is displayed (only the cursor blinks); the port (tasks
2/3/4/6 mechanism) bobbed continuously within the page. Both
sides agree on the icon set and the phase lock; only the
within-page time behaviour differs.

## Freeze unit: the block, not the page
The original's s9b1 pages p089/p090 and s9b5 pages p094/p095
show IDENTICAL icons across the two pages of one block (hero 2,
fig1 119, fig2 368, all full-score matches). So the original
does NOT re-sample at page 2 of a 2-page block; the freeze unit
is the block. The port has no page concept inside a block
(DialogPlayer scrolls), so per-block freeze is the exact match.

## Fix (src/main.cpp, forestBackdropB)
- `forestBackdropB` gains `freezePerBlock` (default false) and a
  per-lambda icon cache keyed by the block index `bi` (passed by
  playDialogueSub). When true, icons resolve once at first
  display of a block and are reused for the whole block; a new
  block re-samples from the current animator phase, so the icon
  set and the phase lock are unchanged (tasks 2/3/4/6).
- The dialogue path (Forest B s4-s9, Forest C s3) passes
  `freezePerBlock=true`. The night-walk dark cluster passes the
  default false AND creates a fresh backdrop each frame, so it
  keeps bobbing (task 5). Hall/stairs/wild/rest backdrops do not
  use forestBackdropB and are untouched.
- Comments updated (Forest B "NOT frozen" and Forest C notes
  were task-2 wording).

## Verification (port, after fix)
Driver `t8_drive_port_freeze.py`: full opening to e32 s3-s9,
3 native frames ~1.2 s apart per block, 30 blocks (s3 2, s4 2,
s5 3, s6 6, s7 2, s8 8, s9 7), 90 frames `t8-freeze/port-pNNN-{a,b,c}.png`.

- **Within-page diff: 0 px on all 30 pages** (a-b and b-c).
  The 3 frames per page are pixel-identical — frozen, not just
  "nearly identical". (The original has a small cursor-blink
  diff; the port's "more" triangle does not blink, so 0 is the
  correct frozen value.)
- **Icons frozen and in-set, phase-locked, on all 30 pages**:
  s3 helm 361 (430/430), girl 900 (441/441); s4 hero 3/4/5,
  helm 369/370/371, girl 900; s5 hero 3/4/5, helm 369/370/371,
  girl 108/109/110; s6 hero 3/4/5, helm 361 (north set), girl
  117/118/119; s7/s8 hero 3/4/5, helm 366/367/368, girl
  117/118/119; s9 hero 0/1/2, helm 366/367/368, girl 117/118/119.
  Top-box pages (figures behind the box) still identify the
  same icons with lower scores, as in task 2. The icon varies
  between blocks (sampled phase differs per run), as the
  original does.
- **Night-walk regression check** (`t8_drive_port_night.py`):
  dark cluster hero 2 -> 0 -> 2 -> 1 over the first ~1.8 s,
  brightness 33.7 -> 25.0 -> 14.4 -> 4.3 -> 0 (fade-out to the
  black hold), matching task 5's ~33.3 dark mean. The cluster
  still bobs; the freeze did not leak into it.
- Visual: `t8-freeze/cmp-freeze-s8b3.png` (s8b3, three frames
  side by side, identical).
- Not re-run here: f6 / accept_f4 / accept_f7 (unchanged flows;
  the audit re-runs them from a fresh build, as in tasks 2-7).

## Not done in this task
- Hero turn reverse-engineering: follow-up task. No other
  scene touched.

## Files
- Fix: `src/main.cpp` (forestBackdropB + dialogue path).
- Probes: `verification/opening-script/t8_drive_port_freeze.py`,
  `t8_drive_port_night.py`, `t8-freeze/port-pNNN-{a,b,c}.png`
  + `port-pages.jsonl` + `port-run.log`, `t8-freeze/night-*.png`,
  `t8-freeze/cmp-freeze-s8b3.png`.
