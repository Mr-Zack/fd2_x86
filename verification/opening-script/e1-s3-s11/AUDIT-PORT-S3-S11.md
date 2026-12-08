# fd2-4 task 10: e1 s3–s11 — port-side audit (A lane)

- Task: fd2-4 task 10, audit only. No code changed, no process
  started, no original run, no contact with the audit chat.
- Method: read `src/main.cpp` (`runOpeningBattle`, `playOpeningDialogue`,
  `playDialogueSub`, `kOpeningPortraits`), `src/battle.cpp` /
  `src/battle.h` (battle state machine), `src/text.cpp` / `src/text.h`
  (`FdText`), `src/battle_art.inc` / `src/battle_confirm.inc`
  (battle art). Line numbers are from the current tree.
- Baseline (expected content, per the task brief + S1 records):
  s3 father/son reinforcements arrive (T3 enemy phase, father+son by
  the hut, 4 new soldiers north); s4 bandit reaction (2 blocks);
  s5–s8 boss cut-in (black bg, red sword-light, fullscreen boss
  portrait, Space to advance) + dialogue chain (s5 boss 11 blocks,
  s6 kingdom team 6 blocks, s7 son leaves 4 blocks, s8 boss lament
  1 block), then units reposition and the battle continues; s9
  post-battle dialogue 13 blocks (thanks, father asks the party to
  take his son, Haru introduces himself and joins, boarding);
  s10/s11 one short block each (ship/transit, never observed
  playing); boarding visual / cut to the town shop.

## Headline

**e1 s3–s11 is entirely absent from the port.** The battle is a
pure combat state machine with no story-event hook of any kind,
and after the battle the program prints the result and exits.
The only e1 s3–s11 material present in the port is the raw text:
`FdText` loads all 34 FDTXT entries including entry 1's 12 subs,
so the s3–s11 dialogue text is parsed and in memory — but no code
path ever plays it, and the dialogue player would abort on it
anyway (missing portrait mappings, see below).

## What exists (reusable by the fix tasks)

- `FdText::load` loads the whole `FDTXT.DAT` (34 entries,
  `src/text.cpp:121-146`); entry 1 has 12 subs s0–s11
  (`fdtext-dump.json`: s0 5 blocks, s1 2, s2 12, s3 12, s4 2,
  s5 11, s6 6, s7 4, s8 1, s9 13, s10 1, s11 1).
- `playDialogueSub(text, font, portraits, entry, sub, ...)` is
  generic over (entry, sub) (`src/main.cpp:727`); it is the player
  the fix would call for s3–s11.
- `DatoPortraits::portrait(entry)` loads any DATO entry by index
  (`src/dato.h:45`); the father/son/boss portraits exist in the
  data — only the (entry, header, speaker) → DATO mapping table
  lacks them (see § Portrait gap).
- `Battle::setUnits` can replace the whole unit table
  (`src/battle.h:254`), but there is no add/remove-unit API for
  mid-battle spawns.
- The battle renders map 0, units, HUD, menus, war report; the
  opening battle's 7-unit table, (0,312) cut-in camera and ~2 s
  HUD delay are implemented (`src/battle.cpp:653-677`,
  `src/main.cpp:2172-2186`).

## Per-scene status

| Scene | Port status | Missing (what the original has, the port does not) | Evidence |
|---|---|---|---|
| s3 (12 blocks) — father/son reinforcements, T3 enemy phase | **Absent** | Trigger (T3 enemy phase after all 3 soldiers die in T2); dialogue (12 blocks, spk 3/1/0/4); father+son appearing as map units by the hut; 4 new soldiers spawning north at (6,10)/(6,11)/(7,11)/(8,11) | No s3 call: `playDialogueSub` call sites in `main.cpp` are entries 33/32/1-subs-0-2 only (1267, 1276, 1339, 1382, 1534, 1539, 1543). No spawn API (`battle.h` has `setUnits` only, :254; no addUnit). No turn hook (`battle.cpp:792-837` `advancePhase` only does `++turn_`, clears `acted`, resets camera/cursor). Units: exactly 7 in `kOpeningBattleUnits` (`battle.cpp:237-260`) — no father, no son, no extra soldiers. |
| s4 (2 blocks) — bandit reaction | **Absent** | Trigger + dialogue (2 blocks, spk 15/16, header 0xFFED) | Same as s3: no caller, no hook. Speakers 15/16 have no portrait mapping (see § Portrait gap). |
| s5 (11 blocks) — boss appears | **Absent** | Trigger (T4 hero attacks a north reinforcement soldier); black-bg red-sword-light effect; fullscreen boss portrait cut-in advanced by Space (not Return); dialogue 11 blocks (spk 97/0/4) | No effect/cut-in code: grep for cutin/portrait/sword/fullscreen/flash in `battle.cpp`/`battle.h` finds only the ~2 s HUD setup delay, the (0,312) camera, and HUD/menu portraits (hero + brown-haired, `battle_confirm.inc:533,998`). No fullscreen portrait rendering anywhere in the battle. No attack-target hook in combat resolution (no event/trigger/dialogue reference in all of `battle.cpp` outside the unit-table comment). |
| s6 (6 blocks) — kingdom team | **Absent** | Dialogue 6 blocks (spk 68/0/4); kingdom-team arrival on the map (if the original moves units here — see note) | No caller, no hook. Speaker 68 has no portrait mapping. |
| s7 (4 blocks) — son leaves, father rages | **Absent** | Dialogue 4 blocks (spk 1/3); son leaving the map (if the original removes him here) | No caller, no hook. Speakers 1/3 have no portrait mapping. |
| s8 (1 block) — boss lament / retreat | **Absent** | Dialogue 1 block (spk 97); boss retreat/removal (original: boss gone by T10) | No caller, no hook. Speaker 97 has no portrait mapping. No unit-removal API. |
| s9 (13 blocks) — post-battle: thanks, son joins, boarding | **Absent** | Whole post-battle flow: s9 dialogue 13 blocks (spk 4/3/0/9/1); Haru joining the party; father staying on the island; boarding line (b11) | `runOpeningBattle` ends on `result() != InProgress` by printing `battle result: VICTORY/DEFEAT` (`main.cpp:2247-2254`), shutting down audio and returning 0; `main()` then prints `ok (opening complete, battle done)` and exits (`main.cpp:2826-2834`). No victory screen, no post-battle dialogue call, no party-join, no scene change. `checkBattleEnd` is a pure unit-count test (`battle.cpp:678-695`): Victory = no enemies remain. The original replays s7/s8 then s9 on victory; the port has no such replay. |
| s10 (1 block) — ship/transit short line, spk 0 | **Absent** | The block itself (never observed playing in the original either — text only) | No caller. Speaker 0 / header 0xFFEE **is** mapped (DATO 0), so the text could play through the existing player once called — but nothing calls it and there is no boarding scene to attach it to. |
| s11 (1 block) — Haru exclamation, spk 1 | **Absent** | The block itself (never observed playing — text only) | No caller. Speaker 1 has no portrait mapping (player would abort, see § Portrait gap). |
| Boarding visual / cut to town shop | **Absent** | Boarding/ship scene (no original frame exists — s9 b11 is only a line; the 125th-battle run cut straight from s9 b12 to the town shop); town map, shop, post-battle map mode | The program exits after the battle (`main.cpp:2826-2834`). There is no town scene, no map after the battle, no shop. (LOAD/CONTINUE is also unwired: `main.cpp:2843` "still not wired".) |

## Portrait gap (blocks s3–s11 dialogue even if called)

`playDialogueSub` treats a missing portrait-table entry as a data
error and returns 1, aborting the dialogue (`src/main.cpp:768-779`:
"no portrait in the table ... return 1"). `kOpeningPortraits`
(`src/main.cpp:667-680`, 19 pairs) covers entry 1 only for
speakers 0, 4, 9, 30 and (header 0xFFED) 9/10/11 → DATO 96.

Speakers needed by s3–s11, with (header, speaker) pairs from
`fdtext-dump.json` entry 1:

| Speaker | Scenes | (header, spk) needed | In table? |
|---|---|---|---|
| 3 — father 老爹 | s3, s7, s9 | (FFEE,3), (FFEF,3) | **No** |
| 1 — son 哈語 | s3, s7, s9, s11 | (FFEF,1) | **No** |
| 97 — boss 頭目 | s5, s8 | (FFEF,97) | **No** |
| 15, 16 — s4 bandits | s4 | (FFED,15), (FFED,16) | **No** |
| 68 — s6 kingdom team | s6 | (FFEF,68) | **No** |
| 0 — hero | s3, s5, s6, s9, s10 | (FFEE,0) | Yes → DATO 0 |
| 4 — friend | s3, s5, s6, s9 | (FFEE,4), (FFEF,4) | Yes → DATO 4 |
| 9 — white-blue | s9 | (FFEE,9) | Yes → DATO 9 |

So calling the existing player on s3 would fail at b0 (spk 3);
s5 would fail at b0 (spk 97); s9 would fail at b1 (spk 3).
The DATO indices for father/son/boss/68/15/16 are not determined
here — that is for the fix task (the original frames show the
portraits; the mapping must be measured, not guessed).

## Battle-side gaps (beyond dialogue)

- **No reinforcement/wave spawns.** The original spawns 4 soldiers
  north at s3, a second wave at T7, more at T9/T10/T11, and the boss
  leaves by T10. The port's unit table is fixed at load (7 units,
  `battle.cpp:237-260`); `advanceEnemies` moves existing enemies
  only; there is no spawn, wave, or removal path.
- **No mid-battle repositioning.** The original repositions all
  units after s5–s8 ("全体单位移位"). The port has no such step;
  `advancePhase` only resets camera/cursor.
- **Victory is count-only and ends the program.** The original's
  victory is followed by the s7/s8 replay + s9; the port's
  `checkBattleEnd` + `runOpeningBattle` exit path has no hook for
  any of it. A port "victory" today is also reachable by killing
  the 4 bandits with no story at all (placeholder stats), which
  the original never does (waves keep coming; victory requires
  the story's wave/trigger logic).
- **Boss is a normal unit.** The original's boss (icon 109) is
  unattackable / leaves on its own and is not the victory
  condition. The port treats the leader as a regular enemy unit
  (same stats shape as soldiers, `battle.cpp:258`); killing it
  counts toward Victory like any soldier. (Whether the port's
  boss can be attacked / should be unattackable is part of the
  s5–s8 fix scope, not decided here.)
- **No boss cut-in art.** Battle art is menu/HUD/menu-B only
  (`battle_art.inc`, `battle_confirm.inc`, `battle_banner.inc`,
  etc.); the only portraits are hero and brown-haired
  (`battle_confirm.inc:533,998`). The s5 fullscreen boss
  portrait has no art asset in the port.

## Notes / scope honesty

- s10/s11: no original play evidence exists (FDTXT text only);
  the audit lists them as absent from the port, but the fix
  cannot be acceptance-tested against original frames — only
  against the FDTXT text + the s9→town transition.
- Boarding visual: no original frame exists (the one observed
  run cut from s9 b12 straight to the town shop, `dlg-211`);
  "boarding" in the port would be a scene with no original
  visual reference — flag for fd2, not something to invent.
- The s6 "kingdom team arrival" and s7 "son leaves" map effects
  are described from S1 timing notes; whether the original moves
  or removes units at those points (vs dialogue-only) is a
  question for the B/C lanes' frame evidence, not settled here.
- Out of scope for this lane: original-side evidence for s3–s8
  triggers/timing (B lane) and s9–s11 frames (C lane).
