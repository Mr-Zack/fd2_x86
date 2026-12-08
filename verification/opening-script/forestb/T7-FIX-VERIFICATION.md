# fd2-4 task 7: Stairs phase-3 camera timing — verification record

## Question
The port's stairs walk had a phase 3 that pans the camera alone
to (68,92) with no box (~1 s, thrones briefly visible before the
s1 box). The original's captured walk frames only reached camera
204; whether the original has a no-box moment at camera 92 was
unverified. If it cuts directly to the box, the port shows the
thrones ~1 s early.

## Original measurement (t7_stairs_orig.py, dense capture)
Drove the original through the hall walk and e33 s0; on s0b5
(fingerprint [558,343,582,561]) pressed Return, then captured the
stairs walk densely (18 native frames, ~0.3 s apart) until the s1
box was up for 2 shots. Hero position exact-matched (icons 6/7/8)
at x=124; camera confirmed independently by the two guard
landmarks (lower guard 828 at map (120,378), upper guard 816/817
at map (288,498) — both give camera (68,356) in the first frame).

Hero trajectory (screen y at x=124):
- f00 t=85.03: 142 (walk start, camera 356) -> f01 126 -> f02 106
  -> f03 86 -> f04 66 -> f05 46 -> f06 26 -> f07 22
- f07-f15 (t=87.01-89.43, ~2.4 s): 22, constant, NO box
- f16 t=89.72: 94, TOP box up (first glyph); f17 t=90.03: 94, box up

Result — the original has NO phase-3 pan:
- The hero jumps from screen 22 (no box) to screen 94 WITH the
  box between two frames 0.29 s apart. A ~1 s gradual pan cannot
  fit in that gap; there is no no-box frame at screen 94.
- The original cuts directly from the walk (hero screen 22,
  camera 164) to the s1 dialogue (hero map (192,186), screen 94,
  camera 92, top box). The camera jump 164->92 is a hard cut,
  simultaneous with the box.
- The T3 coarse frames agree (stairs-00 y74 mid-walk, stairs-02..05
  y22, stairs-06..07 y94 + box); they just never caught the walk
  start or the cut.

Second finding from the same measurement — phase-1 start:
- The hero starts the walk at map (192,498), screen (124,142),
  camera (68,356) — the s0 position (opening walk ends at map 498),
  no teleport. The port had him at map (192,466), screen (124,110):
  32 px too far north, phase 1 22 ticks instead of 30.
- Phase 1 is 30 ticks (498->378, 120 px); phase 2 is 48 ticks
  (378->186, camera 356->164), confirmed by the ~2.4-2.7 s the
  hero spends at screen 22. Total walk 78 ticks (~4.3 s).

## Fix (src/main.cpp, playStairsWalk)
- kHeroStartMapY 466 -> 498; kPhase1Ticks 22 -> 30.
- Phase 3 removed entirely (kPhase3Ticks and its branch deleted);
  totalTicks = 30 + 48 = 78. After phase 2 the walk ends and the
  s1 dialogue renders at camera (68,92) with the hero at screen
  94 — the hard cut, matching the original.
- Header comment rewritten with the t7 measurement.

## Verification (port, after fix)
- Re-drove the port through the walk (t7_drive_port_stairs.sh,
  25 root shots -> native crops port-stairs-nat-*.png).
- Port log: "stairs walk: hard cut to camera (68,356), hero map
  (192,498) screen (124,142), then up to map (192,186) camera
  (68,164), cut to (68,92) + s1 box"; "stairs walk complete:
  78 ticks, 4273 ms". s1 block 1/13 (top, DATO 48) follows.
- Port hero trajectory: 134, 106, 78, 46, 22, 22, 22, 22, 22, 22,
  22, 94, 94, ... (first frame already ~0.3 s into the walk).
  Box: none through port-10, top box at port-11 (typing, 17
  glyphs), settled from port-12 (37 glyphs).
- Original vs port, same moments: walk start (orig y142 /
  port y134, same camera, same backdrop), walk end no-box
  (orig f15 / port-10, both hero y22, no box), s1 box
  (orig f16 / port-12, both top box + portrait, hero y94).
  Side-by-side in `cmp-stairs.png` (orig f16 caught the box
  mid-typing, port-12 settled — layout identical).
- Not re-run here: f6 / accept_f4 / accept_f7 (unchanged flows;
  the audit re-runs them from a fresh build, as in tasks 2-6).

## Not done in this task
- Per-page freeze behaviour, hero turn reverse-engineering:
  follow-up tasks. No other scene touched.

## Files
- Fix: `src/main.cpp` (playStairsWalk).
- Probes: `verification/opening-script/t7_stairs_orig.py`,
  `t7-stairs/stairs-dense-*.png` + `t7-stairs.jsonl`,
  `t7_drive_port_stairs.sh`, `t7-stairs/port-stairs-*.png`
  (+ native crops), `t7-stairs/cmp-stairs.png`.
