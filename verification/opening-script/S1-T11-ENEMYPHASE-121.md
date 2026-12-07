# S1-T11-ENEMYPHASE-121.md — Battle 121: T11 enemy-phase DEFEAT (fifth T11 wipe)

## Result

**T11 enemy-phase DEFEAT (1914.65 s, total ~1925 s, 459 files, 198 dialogue pages).**
Fifth T11 enemy-phase DEFEAT (111, 114, 119, 120, 121). Bot PID 62251, DOSBox PID 62257.

## What changed (run 121, coordinator)

Whiteblue's retreat candidates changed from
`[(9, 17), (9, 16), (8, 18), (8, 17), (9, 15)]` to
`[(8, 17), (8, 18), (9, 17), (9, 15)]` — **(9,16) removed entirely**,
(8,17) preferred (2 tiles straight south from (8,15)). Everything else
identical to battle 120 (p1 move retry, status-window fixes, p2 in-place
retry, retreat override, T10 guard_max=6, etc.).

## The retreat — the decisive test

The coordinator's question: does all-three-retreat save the party?
**Answer: NO (or at least, not on this evidence).**

- **Hero: retreated to (10,16) and STANDBY there** (1731.79 retreat-0enemies,
  1744.43 p2 open at (10,16), 1748.04 "hero standby at (10, 16)"). Confirmed.
- **Friend: retreated to (9,17) and STANDBY there** (1760.16 retreat-0enemies,
  1777.09 p2 open at (9,17), 1780.78 "friend standby at (9, 17)"). Confirmed.
- **Whiteblue: ring reached (8,17) on the 1st p1 retry, p2 opened at (8,17),
  but NO standby — the p2 top box read failed (0.475) and the action was
  cancelled.** Final position uncertain (post-action read shows (8,15)).

Whiteblue in detail (T11, 1790–1818 s):

```
[1790.12] status open for whiteblue
[1791.54] p1 cursor at (8, 14) (unit at (8, 15))          # still 1 tile off
[1791.54] retreat-0enemies: whiteblue to (8, 17)          # NEW target
[1801.67] TIMEOUT waiting for ring-(9, 16)                 # step computed
                                                           # toward (9,16)!
[1801.86] FAIL ring -> (9, 16): state=map cursor=None
[1806.20] move_ring: no cursor visible
[1806.20] p1 move broke for whiteblue; retrying move_ring (run 120)
[1807.86] Escape-cycling selected whiteblue at (8, 15) after 1 presses
[1811.16] p1 move retry 1/2 succeeded for whiteblue: ring at (8, 17) (run 120)
[1811.16] p1 ring at (8, 17) (wanted (8, 17))
[1813.77] p2 open for whiteblue at (8, 17) (walked from (8, 15))
[1813.77] p2 top box: kArt_p2_top_enabled_sel (0.475)
[1813.77] FAIL: p2 top box unreadable (0.475)              # < 0.5 threshold
[1818.06] units after whiteblue: ... 'whiteblue': (8, 15)  # read says (8,15)
```

Three observations:

1. **The p1 move retry WORKED for the first time.** In 120 all 3 attempts
   failed identically (TIMEOUT + cursor=None). In 121 the 1st retry reached
   (8,17). The retry fix is real; it just needed a reachable target.
   The initial attempt still failed — and tellingly it failed waiting for
   **ring-(9,16)**, even though the destination was (8,17): the step was
   computed from a mislocated cursor read (the p1 cursor read (8,14) while
   the unit sits at (8,15), so `move_ring` stepped toward the wrong tile).
   Re-selecting whiteblue at (8,15) fixed the cursor read, and the retry
   walked straight south to (8,17).

2. **The p2 top box failure is (probably) the same camera mislocation
   wearing a different mask.** The p2 top box is read at a screen position
   derived from `dest` (8,17) and `self.bot.cam`. A real p2 top box scores
   0.74–0.98; 0.475 means the template did not match where the code looked.
   If the camera is off by 1 tile in whiteblue's area, the top box is read
   at the wrong screen position and scores low. The code (rightly, per its
   design) treats a low score as "the menu is not really there", presses
   Escape, and returns None — the unit's turn is abandoned.

3. **Whiteblue's final position is UNCERTAIN.** The p2 opened at (8,17),
   which strongly suggests whiteblue walked to (8,17) (the walk happens
   before p2 opens). The post-action read says (8,15) — but that read is
   known to be mislocated in whiteblue's area (p1 cursor (8,14) vs unit
   (8,15); T9 retry (9,17) vs tracked (8,15)). Most likely whiteblue IS at
   (8,17) but did NOT standby (the action was cancelled). Either way the
   retreat is 2 confirmed standbys (hero, friend) + 1 uncertain (whiteblue).

## The enemy phase — the wave still wiped the party

- 1829.68 T11 waiting for enemy phase; 1835.75 ENEMY PHASE banner;
  **1914.65 DEFEAT: title screen** (~79 s). Fifth T11 wipe.
- 16 frames (119/120 had 15). Checked all 16:
  - 03: combat cut-in (HP 000 / HP 023) — same as 119/120.
  - 04: dark "敵方" text frame (119/120 had GAME OVER here).
  - 05: dark armoured leader cut-in.
  - 06, 07, 08, 10, 12, 14: red-eyed dark-figure cut-ins.
  - **09: DRAGON cut-in** (red dragon vs a blue-armoured character) —
    the wave includes a dragon.
  - 11, 13, 15: blue-armoured leader portraits.
  - 16: solid red flash.
  - **No fireball/explosion seen. No GAME OVER (fallen character) frame
    identified among the 16** (frames 01–02 are map frames; the DEFEAT
    was logged at 1914.65 s as the title screen).
- Who died first: still not determinable from the frames. The hero and
  friend were at (10,16)/(9,17) (the far south) and still died, so the
  wave reaches the south — or has ranged/magic attacks that do not need
  to walk there. **Retreat alone does not save the party.**

## Everything else (matches 111)

- Trajectory T1–T11 identical to 111 (no T2 divergence).
- T8 HP 0.921/0.347/0.733; friend used the chest herb (T8 pre-step).
- T9 HP 0.446/1.000/0.703.
- **T9 whiteblue status-window failure — 4th straight battle**
  (118, 119, 120, 121): 1441.23 FAIL, retry at (9,17), p2 at (9,16),
  whiteblue attacks. Systemic.
- T10 guard scenario identical to 111: hero retreats to (10,12) and
  standbys; whiteblue kills (7,15); friend kills (7,14); last soldier
  (8,16) dies in the T10 enemy phase; T11 opens with 0 soldiers.
  T10 HP misread (friend 0.050) as usual.
- T10 HP summary: hero=0.446, friend=0.050, whiteblue=0.871.
- p2 in-place retry: 0 triggers (118, 119, 120, 121 — four battles).
- Settle status-window Escape: did not trigger in 121 (the end-turn
  settle did not time out on status_full this time).
- Victory hook never triggered; s9 not played. S1 still 0 wins.

## Conclusions

1. **The p1 move retry fix works** — it just needed a target that is
   actually reachable. (8,17) is reachable; (9,16) is not (deterministic
   failure). The bypass (change the target) beat the retry (retry the
   same broken move).
2. **The camera/icon 1-tile mislocation in whiteblue's area is the
   single root behind three different failure modes:** the p1 move
   failing (step computed toward (9,16)), the T9 status-window failure
   (retry mislocates to (9,17)), and now the p2 top box failure (0.475
   — the top box is read at the wrong screen position). Fixing the
   camera/icon offset would fix all three at once; patching each
   symptom separately is whack-a-mole.
3. **Retreat alone does not save the party.** Hero (10,16) and friend
   (9,17) both standby'd in the far south and still died; whiteblue's
   ring reached (8,17). The wave reaches the south (or attacks at
   range). The next lever is NOT more retreat.
4. **Next levers (for the coordinator):**
   (a) HP entering the wave turn — the party enters T11 at ~100 total
   HP (hero ~19/42, whiteblue ~35/50, only friend full). Can the party
   enter T11 healthier (e.g. save the second herb, or take less damage
   in T9/T10)?
   (b) T12 counter-kill — if the party survives the wave turn, can it
   kill the wave in T12? Untested; nobody has survived the wave turn yet.
   (c) The wave's weakness — the wave includes a dragon (frame 09) and
   a leader; is there a priority target (kill the leader/dragon first)?
   (d) The camera/icon root fix — needed for whiteblue to act reliably
   at all (p1 move, T9 status, p2 top box all break on it).
