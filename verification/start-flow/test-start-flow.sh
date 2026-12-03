#!/bin/bash
# START-flow live test (2026-12-03, walk added): title -> Return (START)
# -> opening walk (hero up 76 px, ~1.02 s, then idle until the ~7.8 s
# dialogue mark) -> opening dialogue (6 blocks, Return to advance) ->
# map 3 live window -> arrow keys move the cursor -> exit 0.
# Screenshots land in verification/start-flow/*.png; the program log
# is verification/start-flow/run.log. Run from the repo root.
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
  stdbuf -oL -eL ./build-final/fd2x86 --quit-after-ms 60000 >>"$RUNLOG" 2>&1 &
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
echo "[2] walk complete (hero at top, y=66, idling)"
grep -E "opening walk" "$RUNLOG"

echo "[3] idle until the ~7.8 s dialogue mark"
waitfor 20 "opening dialogue block 1/6" || { echo "FAIL: no dialogue block 1"; kill $GPID 2>/dev/null; exit 1; }
sleep 2
shot shot-03-dialogue-block1.png
echo "[3] dialogue block 1 showing (hero frozen at top, icon 8)"

echo "[4] advance through the dialogue with Return"
for i in $(seq 1 30); do
  if grep -q "entering map 3" "$RUNLOG" 2>/dev/null; then break; fi
  key "FD2 \(native port\) - title" Return
  sleep 0.8
  if [ "$i" = 8 ]; then shot shot-03b-dialogue-later.png; fi
done
waitfor 10 "entering map 3" || { echo "FAIL: did not reach map 3"; kill $GPID 2>/dev/null; exit 1; }
sleep 1.5
if ! DISPLAY=:99 xdotool search --onlyvisible --name "FD2 \(native port\) - map" >/dev/null 2>&1; then
  echo "FAIL: map window did not appear"; kill $GPID 2>/dev/null; exit 1
fi
shot shot-04-map3.png
echo "[4] entered map 3"

echo "[5] move the cursor in map 3"
key "FD2 \(native port\) - map" Down
sleep 0.5
key "FD2 \(native port\) - map" Down
sleep 0.5
key "FD2 \(native port\) - map" Right
sleep 1
shot shot-05-map3-moved.png
grep "map step" "$RUNLOG" | tail -n 4

echo "[6] wait for the program to exit on its own (--quit-after-ms)"
# NOTE: do NOT close the window with xdotool windowclose here: on
# this Xvfb, closing the window that way makes SDL die with an X
# BadWindow error (XInputExtension) and exit 1 -- pre-existing,
# reproduced on plain --map 3 too (2026-12-03), unrelated to the
# START flow. The clean exit is via --quit-after-ms.
for i in $(seq 1 70); do kill -0 $GPID 2>/dev/null || break; sleep 1; done
if kill -0 $GPID 2>/dev/null; then
  echo "FAIL: program did not exit in time"; kill $GPID 2>/dev/null; exit 1
fi
wait $GPID 2>/dev/null
echo "program exit code: $?"
grep -E "menu action|opening walk|opening dialogue complete|ok \(--map 3\)" "$RUNLOG"
echo "[7] measure the walk from the dumped frames (icon + y per step)"
python3 verification/start-flow/measure_walk.py verification/start-flow/walk-steps | tee -a "$RUNLOG"
test "${PIPESTATUS[0]}" -eq 0 || { echo "FAIL: walk measurement mismatch"; exit 1; }
echo "START-FLOW TEST DONE"
