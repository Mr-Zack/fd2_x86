#!/bin/bash
# START-flow live test (T3, 2026-12-03; T5 battle entry, 2026-12-03):
# title -> Return (START) -> opening walk (hero up the map-32 hall,
# 512 px in 128 ticks, ~7.03 s, camera 812 -> 476, then idle until
# the ~9 s dialogue mark) -> full opening dialogue chain (e33 41 +
# e32 40 [s10 skipped] + e1 19 blocks, 117 pages; Return to advance;
# portraits, typewriter 90 ms/glyph, hall->stairs walk, stairs->wild
# fade through black, night walk) -> "opening dialogue complete"
# (battle trigger) -> T5: hard cut to the first battle (map 00,
# 7 units, camera (0,312), cursor (7,14), HUD after ~5 s) in the
# same window -> exit 0 via --quit-after-ms. Map 3 is the CONTINUE
# destination now, not part of the START flow (use --map 3).
# Screenshots land in verification/start-flow/*.png; the program log
# is verification/start-flow/run.log. Run from the repo root.
# NOTE: uses build/fd2x86 (build-final/ is stale, pre-T3) and
# FD2X86_TYPE_MS=5 to fast-forward the dialogue; the real-time
# 90 ms typing rate is verified separately by t3_typecheck.py.
set -u
cd ~/workspace/fd2_x86
export DISPLAY=:99
DIR=verification/start-flow
RUNLOG=$DIR/run.log
mkdir -p "$DIR"
: > "$RUNLOG"
# Drop superseded shots from the pre-walk round (renumbered below).
rm -f "$DIR"/shot-02-dialogue-block1.png "$DIR"/shot-02b-dialogue-later.png \
      "$DIR"/shot-03-map3.png "$DIR"/shot-04-map3-moved.png \
      "$DIR"/shot-02-walk-start.png "$DIR"/shot-02b-walk-mid.png

key() { # key <window-name-substring> <key>
  # NOTE: no windowactivate --sync here: this Xvfb has no window
  # manager, so activation fails ("claims not to support
  # _NET_ACTIVE_WINDOW") and the chained key never lands. Plain
  # `key` sets the input focus itself and works (verified 2026-12-03).
  DISPLAY=:99 xdotool search --onlyvisible --name "$1" key "$2" 2>>"$RUNLOG" || true
}
shot() { # shot <file>
  DISPLAY=:99 import -window root "$DIR/$1" 2>>"$RUNLOG" || true
}
waitfor() { # waitfor <seconds> <grep-pattern>
  local n=0
  while [ $n -lt "$1" ]; do
    grep -q "$2" "$RUNLOG" 2>/dev/null && return 0
    sleep 1; n=$((n+1))
  done
  return 1
}

pkill -x fd2x86 2>/dev/null; sleep 1

echo "[1] launch title window"
rm -rf verification/start-flow/walk-steps
FD2X86_WALK_DUMP_DIR=verification/start-flow/walk-steps \
FD2X86_TYPE_MS=5 \
  stdbuf -oL -eL ./build/fd2x86 --quit-after-ms 300000 >>"$RUNLOG" 2>&1 &
 echo "launched pid $!" >>"$RUNLOG"
GPID=$!
if ! waitfor 10 "window 640x400 open"; then
  echo "FAIL: title window did not open (log:)"; tail -n 5 "$RUNLOG"; kill $GPID 2>/dev/null; exit 1
fi
sleep 1
if ! DISPLAY=:99 xdotool search --onlyvisible --name "FD2 \(native port\) - title" >/dev/null 2>&1; then
  echo "FAIL: title window did not appear"; kill $GPID 2>/dev/null; exit 1
fi
shot shot-01-title.png
echo "[1] title window OK"

echo "[2] Return on START -> opening walk"
key "FD2 \(native port\) - title" Return
# The first walk frame is only on screen ~55 ms (one DOS tick), so a
# shell-timed screenshot cannot catch the start pose reliably; the
# exact start/mid/top positions come from the dumped walk frames
# (FD2X86_WALK_DUMP_DIR), measured below. These screenshots only
# confirm the hero is visibly partway up / at the top.
sleep 0.4
shot shot-02-walk-early.png
echo "[2] walk early frame (~0.4 s in)"
waitfor 10 "opening walk complete" || { echo "FAIL: walk did not complete"; kill $GPID 2>/dev/null; exit 1; }
sleep 0.3
shot shot-02c-walk-top.png
echo "[2] walk complete (hero at top, y=22, idling)"
grep -E "opening walk" "$RUNLOG"

echo "[3] idle until the ~9 s dialogue mark"
waitfor 20 "dialogue entry 33 sub 0 block 1/6" || { echo "FAIL: no dialogue block 1"; kill $GPID 2>/dev/null; exit 1; }
sleep 2
shot shot-03-dialogue-block1.png
echo "[3] dialogue block 1 showing (hero frozen at top, icon from idle)"

echo "[4] advance through the full opening dialogue chain"
# 100 blocks (e33 41 + e32 40 + e1 19; e32 s10 skipped, 117 pages
# incl. pause pages). Return advances; a pause page needs a second
# Return to resume. Some Returns land during the fade / night walk
# and are ignored, so allow generously. Poll for "opening dialogue
# complete".
for i in $(seq 1 300); do
  if grep -q "opening dialogue complete" "$RUNLOG" 2>/dev/null; then break; fi
  key "FD2 \(native port\) - title" Return
  sleep 0.6
  if [ "$i" = 8 ]; then shot shot-03b-dialogue-later.png; fi
done
waitfor 20 "opening dialogue complete" || { echo "FAIL: dialogue chain did not complete"; kill $GPID 2>/dev/null; exit 1; }
echo "[4] opening dialogue complete (battle trigger)"
grep -E "fade through black|night walk|opening dialogue complete" "$RUNLOG"

echo "[5] T5: hard cut to the first battle in the same window"
waitfor 20 "opening battle loaded" || { echo "FAIL: opening battle did not load"; kill $GPID 2>/dev/null; exit 1; }
echo "[5] opening battle loaded (map 0, 7 units, camera (0,312))"
# HUD appears ~5 s after the cut-in; wait 6 s and capture it.
sleep 6
shot shot-05-battle-hud.png
echo "[5] battle HUD frame captured (should show hero 042, A+05 D+00)"
grep -E "battle HUD shown" "$RUNLOG" || echo "NOTE: HUD-shown line not in log yet"

echo "[6] wait for the program to exit on its own (--quit-after-ms)"
# NOTE: do NOT close the window with xdotool windowclose here: on
# this Xvfb, closing the window that way makes SDL die with an X
# BadWindow error (XInputExtension) and exit 1 -- pre-existing,
# reproduced on plain --map 3 too (2026-12-03), unrelated to the
# START flow. The clean exit is via --quit-after-ms. The battle runs
# until the 300 s launch timer elapses, so allow up to 320 s after
# the dialogue for the exit. (2026-12-04, audit catch: the timer is
# NOT from program start. src/main.cpp runOpeningBattle captures
# battleStart at the cut-in (line ~1885) and exits when
# SDL_GetTicks() - battleStart >= quitAfterMs (line ~1932), i.e.
# 300 s AFTER the battle cut-in. Step [6] starts ~6 s after the
# cut-in, so it needs ~294 s; 240 s was always ~54 s short. The
# earlier 180 -> 240 s fix rested on the wrong "from program start"
# model and could never close the gap. 320 s covers it with margin.
# The loop breaks early once the program exits, so the larger cap
# costs nothing in the normal case.)
for i in $(seq 1 320); do kill -0 $GPID 2>/dev/null || break; sleep 1; done
if kill -0 $GPID 2>/dev/null; then
  echo "FAIL: program did not exit in time"; kill $GPID 2>/dev/null; exit 1
fi
wait $GPID 2>/dev/null
echo "program exit code: $?"
grep -E "menu action|opening walk|opening dialogue complete|opening battle loaded|battle HUD shown|ok \(opening complete" "$RUNLOG"
echo "[7] measure the walk from the dumped frames (icon + y per step)"
python3 verification/start-flow/measure_walk.py verification/start-flow/walk-steps | tee -a "$RUNLOG"
test "${PIPESTATUS[0]}" -eq 0 || { echo "FAIL: walk measurement mismatch"; exit 1; }
echo "START-FLOW TEST DONE"
